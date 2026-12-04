"""Windows DPAPI 用户级密钥保护；明文仅存在于当前进程调用栈。"""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import os
import platform


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(data: bytes) -> tuple[DATA_BLOB, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer


def protect_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    if platform.system() != "Windows":
        raise RuntimeError("当前插件仅在 Windows 上提供 DPAPI 密钥保存；其他平台请使用环境变量")
    source, source_buffer = _blob(plaintext.encode("utf-8"))
    destination = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(destination)):
        raise ctypes.WinError()
    try:
        value = ctypes.string_at(destination.pbData, destination.cbData)
        return "dpapi:" + base64.b64encode(value).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(destination.pbData)


def unprotect_secret(encoded: str) -> str:
    if not encoded:
        return ""
    if not encoded.startswith("dpapi:"):
        raise ValueError("拒绝读取明文 API Key 配置，请重新保存为 DPAPI 密文")
    source, source_buffer = _blob(base64.b64decode(encoded[6:]))
    destination = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(destination)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(destination.pbData, destination.cbData).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(destination.pbData)


def environment_secret(provider_id: str) -> str:
    normalized = "".join(character if character.isalnum() else "_" for character in provider_id).upper()
    return os.environ.get(f"PROMPT_GENERATOR_{normalized}_API_KEY", "")
