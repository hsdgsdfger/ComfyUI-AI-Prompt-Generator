"""多角色共享上下文、独立角色结构和互动空间检查。"""

from __future__ import annotations

import copy
from typing import Any


POSITION_X = {"far_left": 0, "left": 1, "center_left": 2, "center": 3, "center_right": 4, "right": 5, "far_right": 6}
ADJACENT_INTERACTIONS = {"holding_hands", "sharing_umbrella", "friendly_embrace", "high_five", "adjusting_collar", "passing_object"}


class MultiCharacterPlanner:
    def plan(self, characters: list[dict[str, Any]], relationships: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        if not characters:
            raise ValueError("至少需要一个角色")
        ids = [character["character_id"] for character in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("同一条目中的 character_id 不能重复")
        if len(characters) > len(POSITION_X) and any("relative_position" not in character for character in characters):
            raise ValueError("超过 7 个角色时必须显式提供不重叠的相对位置")
        default_positions = list(POSITION_X)
        if len(characters) == 2:
            default_positions = ["left", "right"]
        positions = [character.get("relative_position", default_positions[index] if len(characters) > 1 else "center") for index, character in enumerate(characters)]
        if len(characters) > 1 and len(positions) != len(set(positions)):
            raise ValueError("多角色相对位置不能全部重叠，需明确空间分布")
        for position in positions:
            if position not in POSITION_X:
                raise ValueError(f"未知相对位置：{position}")
        relationships = relationships or []
        for relationship in relationships:
            left, right = relationship.get("left_id"), relationship.get("right_id")
            if left not in ids or right not in ids or left == right:
                raise ValueError("互动关系引用了无效角色")
            if relationship.get("type") in ADJACENT_INTERACTIONS:
                left_position = positions[ids.index(left)]
                right_position = positions[ids.index(right)]
                if abs(POSITION_X[left_position] - POSITION_X[right_position]) > 4:
                    raise ValueError(f"{relationship['type']} 要求角色处于相邻空间位置")
            intensity = float(relationship.get("intensity", 0.5))
            if not 0 <= intensity <= 1:
                raise ValueError("互动强度必须在 0～1 之间")
        planned_characters = []
        for index, source in enumerate(characters):
            character = copy.deepcopy(source)
            planned_characters.append({
                "character_id": character["character_id"],
                "role_label": character.get("role_label", "main" if index == 0 else f"secondary_{index}"),
                "relative_position": positions[index],
                "body_orientation": character.get("body_orientation", "three_quarter_front"),
                "gaze_direction": character.get("gaze_direction", "viewer"),
                "adult_status": character.get("adult_status", "unspecified"),
                "identity_locked_features": copy.deepcopy(character.get("identity_locked_features", [])),
                "clothing": copy.deepcopy(character.get("clothing", [])),
                "pose": copy.deepcopy(character.get("pose", {})),
                "pose_signature": character.get("pose_signature", ""),
            })
        return {"shared_scene_context": {}, "characters": planned_characters, "interactions": copy.deepcopy(relationships)}

    def bounded_segments(self, character_id: str, identity: list[dict[str, Any]], clothing: list[dict[str, Any]], pose: dict[str, Any]) -> list[dict[str, Any]]:
        segments = []
        for feature in identity:
            segments.append({**copy.deepcopy(feature), "character_id": character_id, "source": "character_locked", "locked": True, "boundary": character_id})
        for entry in clothing:
            segments.append({**copy.deepcopy(entry), "character_id": character_id, "boundary": character_id, "category": "clothing"})
        if pose:
            segments.append({**copy.deepcopy(pose), "character_id": character_id, "boundary": character_id, "category": "pose"})
        return segments
