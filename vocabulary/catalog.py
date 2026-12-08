"""MIT 开源素材目录检索、随机抽词与角色模板导入（完全离线）。"""

from __future__ import annotations

import json
from pathlib import Path
import random
import re
import threading
from typing import Any

from ..storage.paths import PLUGIN_ROOT

CATALOG_CATEGORIES = (
    ("artist", "画师"),
    ("character", "角色"),
    ("raven", "渡鸦图鉴"),
    ("background", "背景场景"),
    ("clothing", "服装套装"),
    ("pose", "姿势库"),
    ("qianteng", "千藤衣柜"),
    ("composition_style", "构图风格"),
    ("attire", "服饰词表"),
)
_CATEGORY_LABELS = dict(CATALOG_CATEGORIES)


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")
    return cleaned[:48] or "item"


class CatalogRepository:
    """线程安全的只读素材目录缓存，支持跨 6 万+ 离线词条分页检索与随机抽取。"""

    _lock = threading.RLock()
    _cache: dict[str, Any] = {}

    def __init__(self, catalog_root: Path | None = None):
        self.catalog_root = Path(catalog_root or (PLUGIN_ROOT / "resources" / "catalog"))

    def _read_json(self, filename: str, default: Any):
        path = self.catalog_root / filename
        if not path.exists():
            return default
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _load(self) -> dict[str, Any]:
        key = str(self.catalog_root.resolve())
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached

            items: list[dict[str, Any]] = []
            by_category: dict[str, list[dict[str, Any]]] = {cat: [] for cat, _ in CATALOG_CATEGORIES}
            by_id: dict[str, dict[str, Any]] = {}

            def push(item: dict[str, Any]) -> None:
                search_parts = (
                    item.get("name", ""),
                    item.get("name_zh", ""),
                    item.get("tags", ""),
                    item.get("tags_zh", ""),
                    item.get("subcategory", ""),
                    item.get("note", ""),
                )
                item["_search"] = " ".join(str(part) for part in search_parts if part).casefold()
                items.append(item)
                by_category[item["category"]].append(item)
                by_id[item["id"]] = item

            # 1. 画师（按热度降序）
            artists = self._read_json("artists.json", [])
            artists_sorted = sorted(artists, key=lambda x: int(x.get("post_count", 0)), reverse=True)
            for row in artists_sorted:
                name = str(row.get("name", "")).strip()
                if not name:
                    continue
                push({
                    "id": f"cat_artist:{row.get('id') or _slug(name)}",
                    "category": "artist",
                    "name": name,
                    "name_zh": "",
                    "tags": name,
                    "tags_zh": "",
                    "subcategory": "artist",
                    "post_count": int(row.get("post_count", 0)),
                    "note": "",
                })

            # 2. 角色（结合 character_official.json 触发词与外貌标签，按热度降序）
            official = self._read_json("character_official.json", {})
            chars = self._read_json("characters_lite.json", [])
            chars_sorted = sorted(chars, key=lambda x: int(x.get("post_count", 0)), reverse=True)
            for idx, row in enumerate(chars_sorted):
                name = str(row.get("name", "")).strip()
                work = str(row.get("copyright", "")).strip()
                if not name:
                    continue
                off_key = f"{name}||{work}"
                off = official.get(off_key) or official.get(f"{name}||") or {}
                trigger = str(off.get("trigger") or (f"{name}, {work}" if work else name)).strip()
                off_tags = [str(t).strip() for t in off.get("tags", []) if str(t).strip()]
                merged_tags = ", ".join(dict.fromkeys([trigger, *off_tags])) if off_tags else trigger
                push({
                    "id": f"cat_char:{idx}:{_slug(name)}",
                    "category": "character",
                    "name": name,
                    "name_zh": work,
                    "tags": merged_tags,
                    "tags_zh": work,
                    "subcategory": work or str(row.get("gender", "")),
                    "post_count": int(row.get("post_count", 0)),
                    "note": " / ".join(filter(None, [row.get("gender"), row.get("hair"), row.get("eye")])),
                    "extra": {
                        "copyright": work,
                        "gender": row.get("gender", ""),
                        "hair": row.get("hair", ""),
                        "eye": row.get("eye", ""),
                        "trigger": trigger,
                        "official_tags": off_tags,
                    },
                })

            # 3. 通用结构化包（背景、服装、姿势、构图风格、千藤、渡鸦）
            pack_specs = (
                ("background", "backgrounds.json"),
                ("clothing", "clothing.json"),
                ("pose", "poses.json"),
                ("composition_style", "composition_style.json"),
                ("qianteng", "qianteng.json"),
                ("raven", "raven.json"),
            )
            for category, filename in pack_specs:
                for idx, row in enumerate(self._read_json(filename, [])):
                    raw_id = str(row.get("id") or f"{category}_{idx}")
                    tags = str(row.get("tags", "")).strip().rstrip(",")
                    if not tags:
                        continue
                    cats = row.get("categories") or []
                    sub = ", ".join(str(c) for c in cats[:3]) if isinstance(cats, list) else str(cats)
                    push({
                        "id": f"cat_{category}:{raw_id}",
                        "category": category,
                        "name": str(row.get("name") or tags[:60]).strip(),
                        "name_zh": str(row.get("name_zh") or "").strip(),
                        "tags": tags,
                        "tags_zh": str(row.get("tags_zh") or "").strip(),
                        "subcategory": sub,
                        "post_count": 0,
                        "note": str(row.get("note") or "").strip(),
                    })

            # 4. 服饰词表
            attire = self._read_json("danbooru_attire.json", {})
            if isinstance(attire, dict):
                for group_name, entries in attire.items():
                    if not isinstance(entries, list):
                        continue
                    for idx, term in enumerate(entries):
                        text = str(term).strip()
                        if not text:
                            continue
                        push({
                            "id": f"cat_attire:{group_name}:{idx}",
                            "category": "attire",
                            "name": text,
                            "name_zh": "",
                            "tags": text,
                            "tags_zh": "",
                            "subcategory": str(group_name),
                            "post_count": 0,
                            "note": "",
                        })

            bundle = {"items": items, "by_category": by_category, "by_id": by_id}
            self._cache[key] = bundle
            return bundle

    @staticmethod
    def _public(item: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in item.items() if k != "_search"}

    def meta(self) -> dict[str, Any]:
        data = self._load()
        categories = [
            {"id": cat_id, "label": label, "count": len(data["by_category"].get(cat_id, []))}
            for cat_id, label in CATALOG_CATEGORIES
        ]
        return {"total": len(data["items"]), "categories": categories}

    def query(self, category: str = "", q: str = "", limit: int = 60, offset: int = 0) -> dict[str, Any]:
        data = self._load()
        pool = data["by_category"].get(category, data["items"]) if category else data["items"]
        term = str(q or "").strip().casefold()
        if term:
            tokens = [tok for tok in term.split() if tok]
            pool = [item for item in pool if all(tok in item["_search"] for tok in tokens)]
        safe_limit = min(200, max(1, int(limit)))
        safe_offset = max(0, int(offset))
        return {
            "total": len(pool),
            "limit": safe_limit,
            "offset": safe_offset,
            "category": category,
            "category_label": _CATEGORY_LABELS.get(category, "全部素材"),
            "items": [self._public(item) for item in pool[safe_offset:safe_offset + safe_limit]],
        }

    def random_item(self, category: str = "", q: str = "", rng: random.Random | None = None) -> dict[str, Any] | None:
        data = self._load()
        pool = data["by_category"].get(category, data["items"]) if category else data["items"]
        term = str(q or "").strip().casefold()
        if term:
            tokens = [tok for tok in term.split() if tok]
            pool = [item for item in pool if all(tok in item["_search"] for tok in tokens)]
        if not pool:
            return None
        picker = rng or random
        return self._public(picker.choice(pool))

    def get(self, item_id: str) -> dict[str, Any] | None:
        item = self._load()["by_id"].get(item_id)
        return self._public(item) if item else None

    def build_character_template(self, item_id: str) -> dict[str, Any]:
        item = self.get(item_id)
        if not item or item.get("category") != "character":
            raise KeyError("指定的素材角色条目不存在")
        extra = item.get("extra") or {}
        name = item["name"]
        work = extra.get("copyright") or item.get("name_zh") or ""
        trigger = extra.get("trigger") or (f"{name}, {work}" if work else name)
        locked: list[dict[str, Any]] = [
            {"slot": "trigger", "text": trigger, "zh": f"{name}（{work}）" if work else name, "category": "character"}
        ]
        used_slots = {"trigger"}
        for tag in extra.get("official_tags", []):
            low = tag.casefold()
            if low in {"1girl", "1boy", "solo"}:
                continue
            if "hair" in low or "twintails" in low or "ponytail" in low:
                slot = "hair"
            elif "eye" in low:
                slot = "eyes"
            else:
                slot = f"feature_{len(locked)}"
            if slot in used_slots and slot in {"hair", "eyes"}:
                slot = f"{slot}_{len(locked)}"
            used_slots.add(slot)
            locked.append({"slot": slot, "text": tag, "zh": tag, "category": "character"})
            if len(locked) >= 8:
                break

        work_slug = f"_{_slug(work)[:16]}" if work else ""
        char_id = f"char_cat_{_slug(name)[:32]}{work_slug}"
        return {
            "character_id": char_id,
            "name": f"{name} ({work})" if work else name,
            "aliases": [name],
            "description": f"从 MIT 角色库导入（{work or '通用'}，热度 {item.get('post_count', 0)}）。",
            "identity_description": trigger,
            "adult_status": "unspecified",
            "age": None,
            "appearance": {k: v for k, v in (("hair", extra.get("hair")), ("eyes", extra.get("eye"))) if v},
            "signature_clothing": [],
            "accessories": [],
            "distinguishing_features": [],
            "identity_locked_features": locked,
            "variable_features": ["clothing", "pose", "expression", "scene", "style"],
            "lora": {"name": "", "suggested_weight": 1.0, "inline_enabled": False},
            "positive_terms": [],
            "negative_terms": [],
            "exclusive_vocabulary_ids": [],
            "exclusions": [],
            "relationships": [],
            "version": "1.0.0",
        }
