"""主 Seed 与条目派生 Seed，避免 Python 随机哈希不稳定。"""

from __future__ import annotations

import hashlib
import random


def derive_seed(master_seed: int, item_index: int, namespace: str = "prompt") -> int:
    payload = f"{int(master_seed)}:{int(item_index)}:{namespace}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") & 0x7FFFFFFFFFFFFFFF


def normalize_seed(seed_mode: str, master_seed: int) -> int:
    if seed_mode == "random":
        return random.SystemRandom().randint(0, 0x7FFFFFFFFFFFFFFF)
    return int(master_seed) & 0x7FFFFFFFFFFFFFFF
