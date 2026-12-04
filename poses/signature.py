"""Pose Signature 与加权结构相似度；N/A 不计为相似命中。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..storage.json_io import atomic_write_json, read_json
from ..storage.paths import PLUGIN_ROOT

FEATURE_WEIGHTS = {
    "body_orientation": 1.0, "support": 1.2, "weight_distribution": 1.2,
    "torso": 1.0, "arm_action": 1.3, "leg_action": 1.3,
    "head_direction": 0.5, "gaze_direction": 0.5, "dynamic_level": 1.0,
    "camera_angle": 0.8,
}


class PoseSignature:
    @staticmethod
    def features(pose: dict[str, Any], shot: str = "full_body", camera_angle: str = "eye_level") -> dict[str, str]:
        features = {key: str(pose.get(key, "N/A")) for key in FEATURE_WEIGHTS if key != "camera_angle"}
        features["camera_angle"] = camera_angle
        if shot in {"upper_body", "close_up"}:
            for key in ("support", "weight_distribution", "leg_action"):
                features[key] = "N/A"
        return features

    @classmethod
    def encode(cls, pose: dict[str, Any], shot: str = "full_body", camera_angle: str = "eye_level") -> str:
        features = cls.features(pose, shot, camera_angle)
        return "|".join(f"{key}={features[key]}" for key in FEATURE_WEIGHTS)

    @staticmethod
    def similarity(left: dict[str, str], right: dict[str, str]) -> float:
        matched_weight = 0.0
        valid_weight = 0.0
        for key, weight in FEATURE_WEIGHTS.items():
            left_value = left.get(key, "N/A")
            right_value = right.get(key, "N/A")
            if left_value == "N/A" or right_value == "N/A" or not left_value or not right_value:
                continue
            valid_weight += weight
            if left_value == right_value:
                matched_weight += weight
        return matched_weight / valid_weight if valid_weight else 0.0

    @classmethod
    def from_signature(cls, signature: str) -> dict[str, str]:
        result = {}
        for part in signature.split("|"):
            key, separator, value = part.partition("=")
            if separator and key in FEATURE_WEIGHTS:
                result[key] = value
        return result


class PoseLibrary:
    def __init__(self, data_root: Path):
        self.data_root = Path(data_root)
        self.user_path = self.data_root / "vocabularies" / "poses.json"
        if not self.user_path.exists():
            atomic_write_json(self.user_path, read_json(PLUGIN_ROOT / "resources" / "poses" / "default.json"))
        self.payload = read_json(self.user_path)
        if self.payload.get("schema_version") != "1.0.0":
            raise ValueError("姿势库 Schema 版本不兼容")
        self.poses = self.payload["poses"]

    def get(self, pose_id: str) -> dict[str, Any] | None:
        return next((pose for pose in self.poses if pose["pose_id"] == pose_id), None)

    def manifest(self) -> dict[str, Any]:
        return {"library_version": self.payload["library_version"], "content_sha256": self.payload["content_sha256"], "pose_count": len(self.poses)}

    @staticmethod
    def mirrored(pose: dict[str, Any]) -> dict[str, Any]:
        result = {**pose, "pose_id": pose["pose_id"] + "_mirrored", "text_en": "mirrored " + pose["text_en"], "text_zh": "镜像" + pose["text_zh"]}
        for key in ("body_orientation", "support", "weight_distribution", "torso", "arm_action", "leg_action", "head_direction", "gaze_direction"):
            value = str(result[key])
            if "left" in value:
                value = value.replace("left", "right")
            elif "right" in value:
                value = value.replace("right", "left")
            result[key] = value
        return result
