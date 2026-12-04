"""从可审核 TSV 源数据构建默认词库并输出真实统计报告。"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from difflib import SequenceMatcher

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tools" / "vocabulary_source"
OUTPUT = ROOT / "resources" / "vocabularies"
REPORTS = ROOT / "resources" / "reports"
CATEGORIES = {
    "appearance_expression": ("appearance_expression", 150),
    "clothing_accessories": ("clothing_accessories", 200),
    "actions_interactions": ("actions_interactions", 120),
    "scenes_props": ("scenes_props", 150),
    "composition_lighting_weather": ("composition_lighting_weather", 120),
    "style_quality": ("style_quality", 60),
    "negative": ("negative", 80),
}


def normalize(text: str) -> str:
    text = text.casefold().replace("grey", "gray")
    return " ".join(re.findall(r"[a-z0-9]+", text))


def stem_tokens(text: str) -> frozenset[str]:
    result = []
    for token in normalize(text).split():
        if len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        result.append(token)
    return frozenset(result)


def stable_id(category: str, english: str) -> str:
    slug = normalize(english).replace(" ", "_")
    return f"voc_{category}_{slug}"


def validate_entry(entry: dict) -> list[str]:
    errors = []
    required = ("vocabulary_id", "en", "zh", "category", "subcategory", "content_level", "definition", "review_status", "source_type", "version")
    for field in required:
        if not entry.get(field):
            errors.append(f"缺少 {field}")
    if entry.get("content_level") not in {"L0", "L1", "L2", "L3"}:
        errors.append("内容等级无效")
    if entry.get("relative_weight") not in {0, 1, 3, 5}:
        errors.append("相对权重无效")
    if not isinstance(entry.get("aliases"), list) or not isinstance(entry.get("related_terms"), list):
        errors.append("关系字段必须为数组")
    return errors


def build() -> dict:
    entries = []
    invalid = []
    exact_duplicates = []
    seen_ids = {}
    seen_normalized = {}
    distribution = {}
    for source_name, (category, _) in CATEGORIES.items():
        path = SOURCE / f"{source_name}.tsv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            for line_number, row in enumerate(csv.reader(handle, delimiter="|"), 1):
                if not row or not row[0].strip():
                    continue
                if len(row) not in {3, 4}:
                    invalid.append({"source": path.name, "line": line_number, "errors": ["列数必须为 3 或 4"]})
                    continue
                english, chinese, subcategory = (cell.strip() for cell in row[:3])
                level = row[3].strip() if len(row) == 4 else "L0"
                entry = {
                    "vocabulary_id": stable_id(category, english),
                    "en": english,
                    "zh": chinese,
                    "category": category,
                    "parent_category": source_name,
                    "subcategory": subcategory,
                    "content_level": level,
                    "applicable_models": ["Anima", "Krea 2", "MOSS-Image"],
                    "compatible_scenes": [],
                    "incompatible_scenes": [],
                    "compatibility": {"allow": [], "mutual_exclusion": [], "conditional": []},
                    "definition": f"{chinese}；在提示词中用于{subcategory}的具体描述。",
                    "aliases": [],
                    "related_terms": [],
                    "relative_weight": 3,
                    "emphasis_weight": 1.0,
                    "enabled": True,
                    "blacklisted": False,
                    "whitelisted": False,
                    "review_status": "approved",
                    "review_notes": "内置源数据经 Schema、精确重复与近似重复检查。",
                    "source_type": "builtin",
                    "version": "1.0.0",
                    "created_at": "2026-12-04T00:00:00Z",
                    "updated_at": "2026-12-04T00:00:00Z",
                    "usage_count": 0,
                    "user_modified": False,
                }
                errors = validate_entry(entry)
                normalized = normalize(english)
                if entry["vocabulary_id"] in seen_ids or normalized in seen_normalized:
                    exact_duplicates.append({"en": english, "source": path.name, "line": line_number, "existing": seen_normalized.get(normalized)})
                    continue
                if errors:
                    invalid.append({"source": path.name, "line": line_number, "en": english, "errors": errors})
                    continue
                seen_ids[entry["vocabulary_id"]] = english
                seen_normalized[normalized] = entry["vocabulary_id"]
                entries.append(entry)
                distribution[category] = distribution.get(category, 0) + 1

    near_duplicates = []
    for index, left in enumerate(entries):
        left_tokens = stem_tokens(left["en"])
        for right in entries[index + 1:]:
            if left["category"] != right["category"]:
                continue
            ratio = SequenceMatcher(None, normalize(left["en"]), normalize(right["en"])).ratio()
            right_tokens = stem_tokens(right["en"])
            token_similarity = len(left_tokens & right_tokens) / max(1, len(left_tokens | right_tokens))
            if ratio >= 0.94 or token_similarity >= 0.9:
                near_duplicates.append({"left": left["vocabulary_id"], "right": right["vocabulary_id"], "text_ratio": round(ratio, 4), "token_similarity": round(token_similarity, 4), "resolution": "需人工语义复核；不自动删除"})

    count_failures = []
    for _, (category, minimum) in CATEGORIES.items():
        if distribution.get(category, 0) < minimum:
            count_failures.append({"category": category, "actual": distribution.get(category, 0), "minimum": minimum})
    total_valid = len(entries)
    report = {
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_files": sorted(path.name for path in SOURCE.glob("*.tsv")),
        "total_source_rows": total_valid + len(invalid) + len(exact_duplicates),
        "total_valid": total_valid,
        "exact_duplicate_count": len(exact_duplicates),
        "invalid_count": len(invalid),
        "near_duplicate_review_count": len(near_duplicates),
        "category_distribution": distribution,
        "category_minimum_failures": count_failures,
        "exact_duplicates": exact_duplicates,
        "invalid_entries": invalid,
        "passed": 800 <= total_valid <= 1200 and not count_failures and not invalid and not exact_duplicates,
        "near_duplicate_policy": "近似对仅进入人工复核，不将相关词、上下位词自动视为重复；见 vocabulary_manual_review.md。",
    }
    canonical = json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    vocabulary = {
        "schema_version": "1.0.0",
        "vocabulary_version": "1.0.0",
        "content_sha256": hashlib.sha256(canonical).hexdigest(),
        "entries": entries,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "default.json").write_text(json.dumps(vocabulary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (REPORTS / "vocabulary_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (REPORTS / "vocabulary_near_duplicates.json").write_text(json.dumps(near_duplicates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    build()
