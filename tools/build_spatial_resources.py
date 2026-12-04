"""构建场景库和 256 个完整姿势模板，并验证结构唯一性。"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED_SCENE_FIELDS = ("compatible_scenes", "incompatible_scenes", "compatible_weather", "incompatible_weather", "compatible_clothing", "compatible_actions", "required_context", "forbidden_context", "exception_conditions")

BASE_POSES = [
    ("standing_neutral", "standing tall", "自然站立", "both_feet", "balanced", "upright", "legs_hip_width", "standing"),
    ("standing_three_quarter", "standing in three-quarter pose", "四分之三侧身站立", "both_feet", "slightly_forward", "three_quarter_turn", "one_leg_relaxed", "standing"),
    ("contrapposto_left", "contrapposto with left hip settled", "左髋承重放松站姿", "left_leg", "left_leg", "gentle_s_curve", "right_knee_soft", "standing"),
    ("contrapposto_right", "contrapposto with right hip settled", "右髋承重放松站姿", "right_leg", "right_leg", "reverse_s_curve", "left_knee_soft", "standing"),
    ("walking_forward", "walking forward with natural stride", "自然向前行走", "alternating_feet", "forward_foot", "upright_moving", "opposite_leg_swing", "walking"),
    ("walking_away", "walking away with measured stride", "背向稳步行走", "alternating_feet", "rear_foot_push", "forward_lean_slight", "rear_leg_extended", "walking"),
    ("running_stride", "running with a full stride", "大步奔跑", "flight_phase", "ball_of_front_foot", "forward_drive", "rear_knee_lifted", "running"),
    ("jumping_split", "jumping with asymmetric leg split", "非对称分腿跳跃", "airborne", "centered_in_air", "extended", "front_leg_bent_back_leg_extended", "jumping"),
    ("seated_upright", "sitting upright on a chair", "椅上端正坐姿", "chair_and_feet", "sit_bones", "upright", "feet_flat_apart", "sitting"),
    ("seated_sideways", "sitting sideways with torso turned", "侧身转头坐姿", "chair_edge", "one_sit_bone", "turned", "legs_to_one_side", "sitting"),
    ("seated_cross_legged", "sitting cross-legged on the floor", "地面盘腿坐姿", "floor", "centered_low", "relaxed_upright", "ankles_crossed", "sitting"),
    ("seated_knees_up", "sitting with knees drawn up", "抱膝坐姿", "floor", "rearward_low", "slightly_curled", "knees_bent_close", "sitting"),
    ("seated_edge", "sitting on an edge with feet dangling", "坐在边缘垂腿", "edge", "forward_sit_bones", "upright_relaxed", "lower_legs_dangling", "sitting"),
    ("kneeling_tall", "kneeling tall with upright torso", "高跪直身姿势", "both_knees", "centered_over_knees", "elongated_upright", "shins_on_ground", "kneeling"),
    ("kneeling_one_knee", "kneeling on one knee", "单膝跪姿", "one_knee_one_foot", "low_forward", "slightly_forward", "front_knee_raised", "kneeling"),
    ("crouching_compact", "crouching compactly", "紧凑蹲伏", "balls_of_feet", "low_centered", "curled_forward", "knees_deeply_bent", "crouching"),
    ("squatting_open", "squatting with open knees", "开膝深蹲", "both_feet_flat", "low_between_feet", "upright_forward", "knees_open", "crouching"),
    ("forward_lunge", "holding a forward lunge", "前弓步", "split_feet", "front_foot", "upright_dynamic", "front_knee_bent_back_leg_long", "balancing"),
    ("leaning_wall", "leaning shoulders against a wall", "肩背倚墙", "wall_and_feet", "rearward_on_wall", "relaxed_diagonal", "one_ankle_crossed", "leaning"),
    ("leaning_table", "leaning hands on a table", "双手撑桌前倾", "hands_and_feet", "forward_on_hands", "inclined_forward", "feet_back_diagonal", "leaning"),
    ("bending_forward", "bending forward from the hips", "髋部前屈", "both_feet", "over_forefeet", "hinged_forward", "knees_soft", "leaning"),
    ("torso_twist", "twisting torso through the waist", "腰部扭转", "both_feet", "balanced_rotational", "spiraled_turn", "one_foot_pivoted", "dancing"),
    ("balancing_tree", "balancing in tree pose", "树式平衡", "one_leg", "standing_leg_center", "elongated_upright", "other_foot_at_inner_thigh", "balancing"),
    ("ballet_arabesque", "holding a ballet arabesque", "芭蕾阿拉贝斯克", "one_leg", "over_supporting_toes", "forward_reach", "back_leg_lifted", "dancing"),
    ("dance_step", "stepping into a turning dance", "旋转舞步", "ball_of_one_foot", "rotating_forward", "spiral_open", "free_leg_extended_side", "dancing"),
    ("spinning_motion", "spinning with centrifugal motion", "离心力旋转", "pivot_foot", "rotational_center", "open_turn", "free_leg_trailing", "dancing"),
    ("stretching_side", "stretching into a side bend", "侧弯拉伸", "both_feet", "opposite_leg_anchor", "lateral_arc", "feet_wide_planted", "balancing"),
    ("reclining_side", "reclining on one side", "侧身斜倚", "forearm_and_hip", "side_hip", "long_diagonal", "legs_stacked_bent", "reclining"),
    ("lying_back", "lying on back with relaxed spine", "仰卧放松", "back_on_surface", "distributed_on_back", "neutral_extended", "one_knee_raised", "reclining"),
    ("climbing_stairs", "climbing stairs with raised knee", "抬膝登阶", "front_step_foot", "upward_forward", "inclined_upward", "rear_leg_push_off", "stairs"),
    ("cycling_seated", "seated in a cycling position", "骑行坐姿", "saddle_and_pedals", "forward_on_saddle", "forward_lean", "opposite_pedal_positions", "cycling"),
    ("rowing_seated", "seated with a rowing pull", "划船拉桨坐姿", "boat_seat", "rearward_pull", "hinged_back", "knees_bent_forward", "rowing"),
    ("swimming_glide", "swimming with a streamlined glide", "流线型游泳", "water_buoyancy", "distributed_in_water", "horizontal_extended", "legs_kicking_alternately", "swimming"),
    ("floating_weightless", "floating weightlessly with relaxed limbs", "失重漂浮", "suspended", "centered_buoyant", "gentle_arc", "legs_relaxed_apart", "floating"),
]

UPPER_VARIANTS = [
    ("relaxed_arms", "with relaxed arms", "双臂放松", "arms_relaxed", "head_level", "gaze_camera", "looking_at_camera", "看向镜头"),
    ("hand_on_hip", "with one hand on hip", "单手叉腰", "one_hand_on_hip", "head_tilted_left", "gaze_distance", "looking_into_distance", "望向远处"),
    ("crossed_arms", "with arms loosely crossed", "双臂轻松交叉", "arms_loosely_crossed", "head_turned_right", "gaze_side", "looking_to_the_side", "侧向凝视"),
    ("reaching_forward", "with one arm reaching forward", "单臂向前伸", "one_arm_reaching", "head_level", "gaze_forward", "looking_forward", "直视前方"),
    ("hand_near_chin", "with one hand near chin", "单手靠近下巴", "hand_near_chin", "head_tilted_right", "gaze_thoughtful", "looking_thoughtful", "若有所思"),
    ("open_arms", "with arms open in a presenting gesture", "双臂展示手势", "arms_open_presenting", "head_raised", "gaze_upward", "looking_upward", "向上看"),
    ("holding_prop", "using both hands with a nearby prop", "双手使用邻近道具", "hands_using_prop", "head_lowered", "gaze_prop", "looking_at_prop", "看向道具"),
    ("over_shoulder", "with one arm bent and head over shoulder", "单臂弯曲回头", "one_arm_bent", "head_over_shoulder", "gaze_back", "looking_over_shoulder", "回头凝视"),
]


def split(value: str) -> list[str]:
    return [item.strip() for item in value.split(";") if item.strip()]


def build_scenes() -> list[dict]:
    scenes = []
    with (ROOT / "tools" / "scene_source.tsv").open("r", encoding="utf-8", newline="") as handle:
        for row in csv.reader(handle, delimiter="|"):
            if not row:
                continue
            if len(row) != 12:
                raise ValueError(f"场景源列数应为 12，实际 {len(row)}：{row}")
            scene_id, name, name_zh, theme, weather, bad_weather, clothing, actions, required, forbidden, exceptions, props = row
            scene = {
                "scene_id": scene_id, "name": name, "name_zh": name_zh, "theme": theme,
                "description": f"{name_zh}，{theme}主题场景。", "description_en": name,
                "compatible_scenes": [], "incompatible_scenes": [],
                "compatible_weather": split(weather), "incompatible_weather": split(bad_weather),
                "compatible_clothing": split(clothing), "compatible_actions": split(actions),
                "required_context": split(required), "forbidden_context": split(forbidden),
                "exception_conditions": split(exceptions), "prop_subcategories": split(props),
                "version": "1.0.0", "source_type": "builtin",
            }
            if any(field not in scene for field in REQUIRED_SCENE_FIELDS):
                raise ValueError(f"场景缺少兼容字段：{scene_id}")
            scenes.append(scene)
    ids = [scene["scene_id"] for scene in scenes]
    if len(scenes) < 50 or len(ids) != len(set(ids)):
        raise ValueError("场景数量不足或 ID 重复")
    return scenes


def build_poses() -> list[dict]:
    poses = []
    orientations = ["front", "three_quarter_left", "three_quarter_right", "profile_left", "profile_right", "back_three_quarter"]
    for base_index, base in enumerate(BASE_POSES):
        base_id, base_en, base_zh, support, weight, torso, legs, action_group = base
        for variant_index, variant in enumerate(UPPER_VARIANTS):
            variant_id, variant_en, variant_zh, arms, head, gaze_key, gaze_en, gaze_zh = variant
            dynamic = "high" if action_group in {"running", "jumping", "dancing"} else "medium" if action_group in {"walking", "stairs", "cycling", "rowing"} else "low"
            pose = {
                "pose_id": f"pose_{base_id}_{variant_id}", "base_pose_id": base_id,
                "text_en": f"{base_en} {variant_en}, {gaze_en}", "text_zh": f"{base_zh}，{variant_zh}，{gaze_zh}",
                "body_orientation": orientations[(base_index + variant_index) % len(orientations)],
                "support": support, "weight_distribution": weight, "torso": torso,
                "arm_action": arms, "leg_action": legs, "head_direction": head,
                "gaze_direction": gaze_key, "dynamic_level": dynamic,
                "scene_relation": "uses_nearby_prop" if variant_id == "holding_prop" else "environment_aware",
                "action_group": action_group, "compatible_scene_themes": [], "incompatible_scene_themes": [],
                "shot_compatibility": ["wide_shot", "full_body", "medium_shot", "upper_body", "close_up"],
                "version": "1.0.0", "source_type": "builtin",
            }
            poses.append(pose)
    ids = [pose["pose_id"] for pose in poses]
    if len(poses) < 200 or len(ids) != len(set(ids)):
        raise ValueError("姿势数量不足或 ID 重复")
    structural = {(pose["body_orientation"], pose["support"], pose["weight_distribution"], pose["torso"], pose["arm_action"], pose["leg_action"], pose["head_direction"], pose["gaze_direction"], pose["dynamic_level"]) for pose in poses}
    if len(structural) != len(poses):
        raise ValueError("存在完整姿势结构重复")
    return poses


def main() -> None:
    scenes = build_scenes()
    poses = build_poses()
    outputs = [(ROOT / "resources" / "scenes" / "default.json", {"schema_version": "1.0.0", "library_version": "1.0.0", "scenes": scenes}), (ROOT / "resources" / "poses" / "default.json", {"schema_version": "1.0.0", "library_version": "1.0.0", "poses": poses})]
    for path, payload in outputs:
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload["content_sha256"] = hashlib.sha256(canonical).hexdigest()
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = {"scene_count": len(scenes), "pose_count": len(poses), "unique_pose_structures": len(poses), "scene_themes": {theme: sum(scene["theme"] == theme for scene in scenes) for theme in sorted({scene["theme"] for scene in scenes})}, "passed": True}
    (ROOT / "resources" / "reports" / "spatial_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
