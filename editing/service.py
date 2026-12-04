"""提示词编辑、锁定、乐观修订与局部重生成状态机。"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import uuid

from ..adapters.registry import AdapterRegistry
from ..content.policy import ContentPolicy
from ..core.basic_generator import BasicGenerator
from ..core.seeds import derive_seed
from ..history.memory import HistoryRepository
from ..poses.signature import PoseLibrary, PoseSignature
from ..scenes.context import SceneContext, SceneLibrary
from ..vocabulary.repository import VocabularyRepository


STATES = {"planned", "generating", "generated", "edited", "locked", "validation_failed", "failed", "cancelled", "archived"}
TRANSITIONS = {
    "planned": {"generating", "cancelled", "archived"},
    "generating": {"generated", "failed", "cancelled"},
    "generated": {"edited", "locked", "generating", "validation_failed", "archived"},
    "edited": {"edited", "locked", "generating", "validation_failed", "archived"},
    "locked": {"edited", "locked", "generating", "validation_failed", "archived"},
    "validation_failed": {"edited", "generating", "archived"},
    "failed": {"generating", "archived"},
    "cancelled": {"generating", "archived"},
    "archived": {"edited"},
}
CATEGORY_SUBCATEGORY = {
    "character": (("appearance_expression", None),),
    "clothing": (("clothing_accessories", None),),
    "style": (("style_quality", "style"),),
    "lighting": (("composition_lighting_weather", "lighting"),),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class EditingService:
    def __init__(self, data_root: Path, database):
        self.data_root = Path(data_root)
        self.database = database
        self.vocabulary = VocabularyRepository(self.data_root, database)
        self.adapters = AdapterRegistry(self.data_root)
        self.content = ContentPolicy(self.data_root)

    @staticmethod
    def context(item: dict) -> dict[str, str]:
        return {key: str(item.get(key, "")) for key in ("workflow_id", "node_id", "instance_uuid", "generation_id")}

    @staticmethod
    def _where(context: dict, item_id: str) -> tuple[str, tuple]:
        return "workflow_id=? AND node_id=? AND instance_uuid=? AND item_id=?", (context["workflow_id"], context["node_id"], context["instance_uuid"], item_id)

    def create(self, item: dict) -> dict:
        context = self.context(item)
        if not item.get("item_id") or not context["generation_id"]:
            raise ValueError("草稿缺少 item_id 或 generation_id")
        where, parameters = self._where(context, item["item_id"])
        existing = self.database.fetch_one(f"SELECT revision FROM drafts WHERE {where}", parameters)
        if existing:
            return self.load(context, item["item_id"])
        state = item.get("state", "generated")
        if state not in STATES:
            raise ValueError("未知条目状态")
        self.database.execute(
            "INSERT INTO drafts(workflow_id,node_id,instance_uuid,generation_id,item_id,revision,state,draft_json,locks_json,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (context["workflow_id"], context["node_id"], context["instance_uuid"], context["generation_id"], item["item_id"], int(item.get("revision", 1)), state, json.dumps(item, ensure_ascii=False), json.dumps(item.get("locks", []), ensure_ascii=False), utc_now()),
        )
        self.database.execute(
            "INSERT INTO item_transitions(transition_id,item_id,generation_id,from_state,to_state,actor_type,reason,revision,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (f"tr_{uuid.uuid4()}", item["item_id"], context["generation_id"], None, state, "rule_engine", "初始生成持久化", int(item.get("revision", 1)), utc_now()),
        )
        return item

    def load(self, context: dict, item_id: str) -> dict:
        where, parameters = self._where(context, item_id)
        row = self.database.fetch_one(f"SELECT * FROM drafts WHERE {where}", parameters)
        if not row:
            raise KeyError("目标草稿不存在或不属于当前工作流/节点实例")
        item = json.loads(row["draft_json"])
        if row["generation_id"] != context["generation_id"]:
            raise ValueError("generation_id 与持久化草稿不匹配")
        item["revision"] = int(row["revision"])
        item["state"] = row["state"]
        item["locks"] = json.loads(row["locks_json"])
        return item

    def list(self, context: dict) -> list[dict]:
        rows = self.database.fetch_all("SELECT item_id FROM drafts WHERE workflow_id=? AND node_id=? AND instance_uuid=? AND generation_id=? ORDER BY item_id", (context["workflow_id"], context["node_id"], context["instance_uuid"], context["generation_id"]))
        return [self.load(context, row["item_id"]) for row in rows]

    def _update(self, context: dict, item_id: str, expected_revision: int, actor: str, reason: str, mutation) -> dict:
        where, parameters = self._where(context, item_id)
        with self.database.transaction() as connection:
            row = connection.execute(f"SELECT * FROM drafts WHERE {where}", parameters).fetchone()
            if not row:
                raise KeyError("目标草稿不存在或不属于当前会话")
            if row["generation_id"] != context["generation_id"]:
                raise ValueError("generation_id 与持久化草稿不匹配")
            if int(row["revision"]) != int(expected_revision):
                raise ValueError(f"修订冲突：持久化版本为 {row['revision']}，请求基于 {expected_revision}；请重新加载后选择合并或覆盖")
            current = json.loads(row["draft_json"])
            current["revision"] = int(row["revision"])
            current["state"] = row["state"]
            current["locks"] = json.loads(row["locks_json"])
            updated = mutation(copy.deepcopy(current))
            if updated.get("state") not in STATES:
                raise ValueError("非法条目状态")
            if current["item_id"] != updated.get("item_id") or current["generation_id"] != updated.get("generation_id") or current["item_index"] != updated.get("item_index"):
                raise ValueError("item_id、generation_id 和 item_index 在编辑中必须保持稳定")
            new_state = updated["state"]
            if new_state != current["state"] and new_state not in TRANSITIONS.get(current["state"], set()):
                raise ValueError(f"不允许从 {current['state']} 转换到 {new_state}")
            revision = int(row["revision"]) + 1
            updated["revision"] = revision
            updated["updated_at"] = utc_now()
            cursor = connection.execute(
                "UPDATE drafts SET generation_id=?,revision=?,state=?,draft_json=?,locks_json=?,updated_at=? WHERE " + where + " AND revision=?",
                (context["generation_id"], revision, new_state, json.dumps(updated, ensure_ascii=False), json.dumps(updated.get("locks", []), ensure_ascii=False), utc_now(), *parameters, expected_revision),
            )
            if cursor.rowcount != 1:
                raise ValueError("草稿被其他会话同时修改，未覆盖")
            HistoryRepository(self.database).save(updated, connection)
            connection.execute(
                "INSERT INTO item_transitions(transition_id,item_id,generation_id,from_state,to_state,actor_type,reason,revision,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (f"tr_{uuid.uuid4()}", item_id, context["generation_id"], current["state"], new_state, actor, reason, revision, utc_now()),
            )
        return updated

    @staticmethod
    def _segments(item: dict) -> list[dict]:
        return list(item.get("positive_segments", [])) + list(item.get("negative_segments", []))

    def _locked_value(self, item: dict, scope: str, target: str):
        if scope == "item":
            return {key: value for key, value in item.items() if key not in {"revision", "state", "locks", "updated_at", "validation"}}
        if scope == "segment":
            return next((segment for segment in self._segments(item) if segment.get("id") == target), None)
        if scope == "category":
            return sorted((segment for segment in self._segments(item) if segment.get("category") == target), key=lambda segment: str(segment.get("id")))
        if scope == "character":
            return next((character for character in item.get("characters", []) if character.get("character_id") == target), None)
        raise ValueError("锁定范围必须为 item、character、category 或 segment")

    def add_lock(self, context: dict, item_id: str, expected_revision: int, scope: str, target_id: str = "item", source: str = "user") -> dict:
        def mutation(item):
            value = self._locked_value(item, scope, target_id)
            if value is None:
                raise KeyError("锁定目标不存在")
            lock_id = f"lock_{scope}_{target_id}"
            item["locks"] = [lock for lock in item.get("locks", []) if lock.get("lock_id") != lock_id]
            item["locks"].append({"lock_id": lock_id, "scope": scope, "target_id": target_id, "value_sha256": digest(value), "locked_at": utc_now(), "source": source})
            item["state"] = "locked"
            return item
        return self._update(context, item_id, expected_revision, "user", f"锁定 {scope}:{target_id}", mutation)

    def remove_lock(self, context: dict, item_id: str, expected_revision: int, lock_id: str) -> dict:
        def mutation(item):
            before = len(item.get("locks", []))
            item["locks"] = [lock for lock in item.get("locks", []) if lock.get("lock_id") != lock_id]
            if len(item["locks"]) == before:
                raise KeyError("锁定记录不存在")
            item["state"] = "locked" if item["locks"] else "edited"
            return item
        return self._update(context, item_id, expected_revision, "user", f"显式解锁 {lock_id}", mutation)

    def _assert_locks(self, current: dict, updated: dict, changing_categories: set[str] | None = None) -> None:
        for lock in current.get("locks", []):
            scope, target = lock["scope"], lock["target_id"]
            if scope == "item":
                raise ValueError("整条提示词已锁定，禁止随机、AI、压缩或局部重生成覆盖")
            if scope == "category" and changing_categories is not None and target not in changing_categories:
                continue
            before = self._locked_value(current, scope, target)
            after = self._locked_value(updated, scope, target)
            if digest(before) != digest(after):
                raise ValueError(f"锁定内容被修改：{scope}:{target}")

    def _adapt_validate(self, item: dict, stage: str) -> dict:
        model = item.get("target_model", "Anima")
        maximum = item.get("generation_settings", {}).get("content_level", item.get("content_level", "L0"))
        adapted = self.adapters.get(model).adapt(item.get("positive_segments", []), item.get("negative_segments", []))
        item.update({key: adapted[key] for key in ("positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh")})
        report = self.content.judge(item, maximum, stage)
        item.setdefault("validation", {})["passed"] = report["passed"]
        item["validation"].setdefault("content_checks", []).append(report)
        if not report["passed"]:
            item["state"] = "validation_failed"
            item["blocked"] = True
            item["positive_prompt_en"] = ""
            item["positive_prompt_zh"] = ""
        else:
            item["blocked"] = False
        return item

    def edit(self, context: dict, item_id: str, expected_revision: int, updated_item: dict, actor: str = "user") -> dict:
        def mutation(current):
            updated = copy.deepcopy(updated_item)
            updated["locks"] = copy.deepcopy(current.get("locks", []))
            self._assert_locks(current, updated)
            updated["state"] = "locked" if current.get("locks") else "edited"
            return self._adapt_validate(updated, "user_edit")
        return self._update(context, item_id, expected_revision, actor, "画布/字段手动编辑", mutation)

    def edit_text(self, context: dict, item_id: str, expected_revision: int, positive_text: str | None = None, negative_text: str | None = None) -> dict:
        def mutation(current):
            if any(lock["scope"] in {"item", "category", "segment"} for lock in current.get("locks", [])):
                raise ValueError("存在片段或类别锁定时请使用结构化编辑，避免整段文本覆盖锁定内容")
            updated = copy.deepcopy(current)
            if positive_text is not None:
                updated["positive_segments"] = [{"id": f"manual_positive_{uuid.uuid4()}", "text": positive_text, "zh": positive_text, "category": "custom", "slot": "manual_edit", "weight": 1.0, "source": "user_specified", "locked": False, "content_level": "L0"}]
            if negative_text is not None:
                updated["negative_segments"] = [{"id": f"manual_negative_{uuid.uuid4()}", "text": negative_text, "zh": negative_text, "category": "negative", "slot": "manual_edit", "weight": 1.0, "source": "user_specified", "locked": False, "content_level": "L0"}]
            updated["state"] = "edited"
            return self._adapt_validate(updated, "user_text_edit")
        return self._update(context, item_id, expected_revision, "user", "整段文本手动编辑", mutation)

    def regenerate_category(self, context: dict, item_id: str, expected_revision: int, category: str) -> dict:
        def mutation(current):
            if current["state"] == "archived":
                raise ValueError("已归档条目不参与局部重生成")
            self._assert_locks(current, current, {category})
            if any(lock["scope"] == "category" and lock["target_id"] == category for lock in current.get("locks", [])):
                raise ValueError(f"类别 {category} 已锁定")
            updated = copy.deepcopy(current)
            rng = random.Random(derive_seed(current["seed"], current["revision"], f"category:{category}"))
            preserved = [segment for segment in updated.get("positive_segments", []) if segment.get("category") != category or segment.get("locked")]
            replacement = []
            if category == "pose":
                library = PoseLibrary(self.data_root)
                pose = rng.choice(library.poses)
                signature = PoseSignature.encode(pose, "full_body", "eye_level")
                replacement = [{"id": pose["pose_id"], "text": pose["text_en"], "zh": pose["text_zh"], "category": "pose", "slot": "structured_pose", "weight": 1.0, "source": "random", "locked": False, "content_level": "L0", "signature": signature}]
                for character in updated.get("characters", []):
                    if not any(lock["scope"] == "character" and lock["target_id"] == character.get("character_id") for lock in current.get("locks", [])):
                        character["pose_signature"] = signature
            elif category == "scene":
                scene, check = SceneContext(SceneLibrary(self.data_root)).choose(rng, {})
                updated["scene"] = {"id": scene["scene_id"], "name": scene["name"], "name_zh": scene["name_zh"]}
                replacement = [{"id": scene["scene_id"], "text": scene["name"], "zh": scene["name_zh"], "category": "scene", "slot": "scene", "weight": 1.0, "source": "random", "locked": False, "content_level": "L0"}]
            elif category in CATEGORY_SUBCATEGORY:
                for vocabulary_category, subcategory in CATEGORY_SUBCATEGORY[category]:
                    entry = self.vocabulary.select(rng, category=vocabulary_category, subcategory=subcategory, max_level=updated.get("generation_settings", {}).get("content_level", "L0"))
                    if entry:
                        replacement.append({"id": entry["vocabulary_id"], "text": entry["en"], "zh": entry["zh"], "category": category, "slot": entry["subcategory"], "weight": 1.0, "source": "random", "locked": False, "content_level": entry["content_level"]})
            else:
                raise ValueError("该类别不支持独立局部重生成")
            updated["positive_segments"] = preserved + replacement
            updated["state"] = "locked" if current.get("locks") else "edited"
            return self._adapt_validate(updated, "category_regeneration")
        return self._update(context, item_id, expected_revision, "user", f"局部重生成类别 {category}", mutation)

    def regenerate_item(self, context: dict, item_id: str, expected_revision: int) -> dict:
        def mutation(current):
            if current["state"] == "archived":
                raise ValueError("已归档条目不参与单条重新生成")
            self._assert_locks(current, current)
            settings = copy.deepcopy(current.get("generation_settings", {}))
            settings.update({"batch_size": 1, "master_seed": derive_seed(current["master_seed"], current["revision"], "item_regeneration"), "seed_mode": "fixed", "character_ids": [character["character_id"] for character in current.get("characters", [])]})
            fresh, _ = BasicGenerator(self.data_root, self.database).generate(settings)
            updated = fresh[0]
            for key in ("item_id", "batch_id", "generation_id", "workflow_id", "node_id", "instance_uuid", "item_index", "master_seed"):
                updated[key] = current[key]
            updated["locks"] = copy.deepcopy(current.get("locks", []))
            # 先按类别/角色恢复锁定值，再逐条恢复锁定片段。
            for lock in current.get("locks", []):
                scope, target = lock["scope"], lock["target_id"]
                if scope == "category":
                    updated["positive_segments"] = [segment for segment in updated["positive_segments"] if segment.get("category") != target]
                    updated["positive_segments"].extend(copy.deepcopy(self._locked_value(current, scope, target)))
                elif scope == "character":
                    characters = [character for character in updated.get("characters", []) if character.get("character_id") != target]
                    characters.append(copy.deepcopy(self._locked_value(current, scope, target)))
                    updated["characters"] = characters
                elif scope == "segment":
                    locked_segment = copy.deepcopy(self._locked_value(current, scope, target))
                    updated["positive_segments"] = [segment for segment in updated["positive_segments"] if segment.get("slot") != locked_segment.get("slot")]
                    updated["positive_segments"].append(locked_segment)
            updated["state"] = "locked" if updated["locks"] else "edited"
            self._assert_locks(current, updated)
            return self._adapt_validate(updated, "item_regeneration")
        return self._update(context, item_id, expected_revision, "user", "单条重新生成，其他批次条目不变", mutation)

    def archive(self, context: dict, item_id: str, expected_revision: int) -> dict:
        def mutation(item):
            item["state"] = "archived"
            return item
        return self._update(context, item_id, expected_revision, "user", "显式归档", mutation)

    def latest_context(self, workflow_id: str, node_id: str, instance_uuid: str) -> dict:
        row = self.database.fetch_one("SELECT generation_id,MAX(updated_at) AS latest FROM drafts WHERE workflow_id=? AND node_id=? AND instance_uuid=? GROUP BY generation_id ORDER BY latest DESC LIMIT 1", (workflow_id, node_id, instance_uuid))
        if not row:
            raise KeyError("当前节点实例没有可恢复的持久化草稿")
        return {"workflow_id": workflow_id, "node_id": node_id, "instance_uuid": instance_uuid, "generation_id": row["generation_id"]}

    def restore_latest(self, workflow_id: str, node_id: str, instance_uuid: str) -> list[dict]:
        context = self.latest_context(workflow_id, node_id, instance_uuid)
        items = self.list(context)
        return sorted(items, key=lambda item: item["item_index"])

    def transitions(self, item_id: str) -> list[dict]:
        return self.database.fetch_all("SELECT * FROM item_transitions WHERE item_id=? ORDER BY created_at,revision", (item_id,))
