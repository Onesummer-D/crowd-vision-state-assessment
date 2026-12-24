"""W2 本地只读 HTTP 服务：参数校验、严格 JSON 解析与统一错误包（stdlib）。"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, NoReturn


class ApiError(Exception):
    """HTTP 层错误：code 为 HTTP 状态码，detail 不得含内部绝对路径。"""

    def __init__(self, code: int, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def fault_body(detail: str, at: float) -> dict[str, Any]:
    return {"status": "fault", "detail": detail, "at": at}


class _DupKey(Exception):
    pass


def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise _DupKey(k)
        out[k] = v
    return out


def _no_const(_: str) -> NoReturn:
    raise ValueError("non-finite constant")


def strict_loads(raw: bytes) -> dict[str, Any]:
    """严格 JSON 解析：拒绝非有限数（NaN/Inf）、重复键与非对象顶层。"""
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dup, parse_constant=_no_const)
    except (UnicodeDecodeError, json.JSONDecodeError, _DupKey, ValueError) as e:
        raise ApiError(500, f"数据文件解析失败: {type(e).__name__}") from e
    if not isinstance(obj, dict):
        raise ApiError(500, "数据文件顶层必须是 JSON 对象")
    return obj


def reject_non_finite(obj: Any, path: str = "$") -> None:
    """递归拒绝 NaN/Inf（严格 JSON 之外的手工构造值）。"""
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ApiError(500, f"数据含非有限数: {path}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            reject_non_finite(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            reject_non_finite(v, f"{path}[{i}]")


def canonical_hash(obj: dict[str, Any]) -> str:
    """内容指纹：用于同 revision 幂等 / 冲突判定。"""
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def require_str(params: dict[str, str], name: str, *, pattern: str | None = None) -> str:
    v = params.get(name, "")
    if not v:
        raise ApiError(400, f"缺少必填参数 {name}")
    if len(v) > 200:
        raise ApiError(400, f"参数 {name} 过长")
    if pattern and not re.fullmatch(pattern, v):
        raise ApiError(400, f"参数 {name} 不合法")
    return v


def optional_str(params: dict[str, str], name: str) -> str | None:
    v = params.get(name)
    if v is None or v == "":
        return None
    if len(v) > 200:
        raise ApiError(400, f"参数 {name} 过长")
    return v


def parse_index(params: dict[str, str]) -> int:
    raw = require_str(params, "index", pattern=r"-?\d+")
    i = int(raw)
    if i < 0 or i > 10_000_000:
        raise ApiError(400, "index 超出允许范围")
    return i


def parse_offset_limit(params: dict[str, str], default_limit: int = 100, max_limit: int = 500) -> tuple[int, int]:
    off_raw = params.get("offset", "0")
    lim_raw = params.get("limit", str(default_limit))
    if not off_raw.isdigit() or not lim_raw.isdigit():
        raise ApiError(400, "offset/limit 必须是非负整数")
    offset, limit = int(off_raw), int(lim_raw)
    if offset > 1_000_000:
        raise ApiError(400, "offset 超出允许范围")
    if limit < 1 or limit > max_limit:
        raise ApiError(400, f"limit 必须在 1..{max_limit} 之间")
    return offset, limit
