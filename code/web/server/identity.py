"""配置身份与载荷边界的唯一规范化入口（W2 集中整改 P0.1）。

生成器（fixtures/gen_synthetic.py）、仓储（server/repository.py）与会话
登记（sessions.json 核验）必须使用本模块的同一口径，禁止各自实现：

- compute_scope_id：scope = config_version + rules_config_version +
  window_config 内容身份的规范化哈希；window_config 先经白名单规范化
  （字段集合与类型固定），保证语义相同的内容身份必然相同；
- strict_int：拒绝 bool / 非 int / 越界（JSON 里 1.0 不是合法整数身份）；
- check_input_boundary：W2 仅接受 synthetic + replay + debug/candidate，
  formal_scoring_permitted 必须为 false，csi / level 必须为 null；
- check_window_bounds：frame_start = index × step_frames、
  frame_end = frame_start + window_frames − 1、timestamp = frame / fps；
- check_domain_sets：V_score ⊆ V ⊆ A、Critical ⊆ A；
  明细未知（detail_missing）时 V/V_score 允许为 null（未知），
  其余情况必须为列表（真实空集合用 [] 表达）。

所有违反以 ValueError 抛出（带原因），由调用方决定隔离或整体拒绝。
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

MAX_INDEX = 1_000_000
MAX_REVISION = 1_000_000
VALID_STATUSES = ("ok", "not_evaluable", "no_data", "fault")
VALID_RUN_MODES = ("replay",)  # W2 仅接受合成回放；live 数据不在 W2 范围
VALID_PURPOSES = ("debug", "candidate")

WINDOW_CONFIG_FIELDS = ("window_frames", "step_frames", "min_samples", "coverage_min", "fps")
CONFIG_IDENTITY_FIELDS = ("config_version", "rules_config_version", "window_config")


def strict_int(v: Any, name: str, *, minimum: int = 0, maximum: int = MAX_INDEX) -> int:
    """严格整数：拒绝 bool、float、str 与越界值。"""
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{name} 必须是严格整数")
    if v < minimum or v > maximum:
        raise ValueError(f"{name} 超出允许范围 {minimum}..{maximum}")
    return v


def canonical_window_config(cfg: Any) -> dict[str, Any]:
    """窗口配置白名单规范化：字段集合固定、整数严格、fps 为正有限数。"""
    if not isinstance(cfg, dict):
        raise ValueError("window_config 必须是对象")
    out: dict[str, Any] = {}
    for k in WINDOW_CONFIG_FIELDS:
        if k not in cfg:
            raise ValueError(f"window_config 缺少字段 {k}")
        v = cfg[k]
        if k == "fps":
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                raise ValueError("window_config.fps 必须是正有限数")
            out[k] = float(v)
        elif k == "coverage_min":
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not (0 < v <= 1):
                raise ValueError("window_config.coverage_min 必须在 (0,1] 区间")
            out[k] = float(v)
        else:
            out[k] = strict_int(v, f"window_config.{k}", minimum=1, maximum=100_000_000)
    return out


def compute_scope_id(config_version: Any, rules_version: Any, window_config: Any) -> str:
    """唯一规范化配置身份：三配置内容哈希（生成器/仓储/会话登记共用）。"""
    if not (isinstance(config_version, str) and config_version):
        raise ValueError("config_version 必须是非空字符串")
    if not (isinstance(rules_version, str) and rules_version):
        raise ValueError("rules_config_version 必须是非空字符串")
    cfg = canonical_window_config(window_config)
    blob = json.dumps(
        {"config_version": config_version, "rules_config_version": rules_version,
         "window_config": cfg},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return "sc-" + hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def check_input_boundary(payload: dict[str, Any]) -> None:
    """W2 输入边界（服务端强制，不依赖前端钳制）。

    仅接受 synthetic 合成回放数据；用途仅 debug/candidate；
    正式评分许可为 true 或非空 CSI/level 一律拒绝。
    """
    if payload.get("data_origin") != "synthetic":
        raise ValueError("W2 仅接受 synthetic 合成数据（拒绝 authorized 等来源）")
    if payload.get("run_mode") not in VALID_RUN_MODES:
        raise ValueError("W2 仅接受 replay 合成回放数据")
    if payload.get("purpose") not in VALID_PURPOSES:
        raise ValueError("purpose 必须是 debug/candidate 之一")
    if payload.get("formal_scoring_permitted") is not False:
        raise ValueError("formal_scoring_permitted 必须为 false（W2 未开通正式评分）")
    if payload.get("csi") is not None or payload.get("level") is not None:
        raise ValueError("csi / level 必须为 null（W2 不提供任何分值载荷）")
    if payload.get("status") not in VALID_STATUSES:
        raise ValueError("status 非法（仅 ok/not_evaluable/no_data/fault）")


def check_window_bounds(wid: Any, cfg: dict[str, Any]) -> None:
    """窗口身份与配置一致性：帧边界、时间基（frame/fps）。"""
    if not isinstance(wid, dict):
        raise ValueError("window_id 必须是对象")
    index = strict_int(wid.get("index"), "window_id.index")
    strict_int(wid.get("revision", 1), "window_id.revision", minimum=1, maximum=MAX_REVISION)
    canon = canonical_window_config(cfg)
    wf, step, fps = canon["window_frames"], canon["step_frames"], float(canon["fps"])
    fs = wid.get("frame_start")
    fe = wid.get("frame_end")
    if fs is not None:
        strict_int(fs, "window_id.frame_start")
        if fs != index * step:
            raise ValueError("frame_start 必须等于 index × step_frames")
    if fe is not None:
        strict_int(fe, "window_id.frame_end")
        if fs is not None and fe != fs + wf - 1:
            raise ValueError("frame_end 必须等于 frame_start + window_frames − 1")
    for key, frame in (("start_ts", fs), ("end_ts", fe), ("last_valid_ts", fe)):
        v = wid.get(key)
        if v is None or frame is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"window_id.{key} 必须是有限数")
        if abs(v - frame / fps) > 1e-4:
            raise ValueError(f"window_id.{key} 必须等于 frame_index / fps")


def check_domain_sets(payload: dict[str, Any]) -> None:
    """集合包含校验：V_score ⊆ V ⊆ A、Critical ⊆ A。

    detail_missing（历史明细未知）：V/V_score 允许为 null（未知占位），
    与真实空集合（[]）严格区分；其余窗口 V/V_score 必须为列表。
    """
    sets = payload.get("domain_sets")
    if not isinstance(sets, dict):
        raise ValueError("domain_sets 缺失或不是对象")
    detail_missing = bool(payload.get("detail_missing", False))
    out: dict[str, list[str]] = {}
    for key in ("A", "V", "V_score", "critical"):
        v = sets.get(key)
        if v is None:
            if key in ("V", "V_score") and detail_missing:
                continue  # 未知占位：合法
            raise ValueError(f"domain_sets.{key} 缺失（真实空集合必须用 [] 表达）")
        if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            raise ValueError(f"domain_sets.{key} 必须是字符串数组")
        if len(set(v)) != len(v):
            raise ValueError(f"domain_sets.{key} 含重复域")
        out[key] = list(v)
    A, V, VS = set(out["A"]), set(out.get("V", [])), set(out.get("V_score", []))
    for d in out.get("V_score", []):
        if d not in V:
            raise ValueError(f"V_score 含不在 V 中的域 {d}")
        if d not in A:
            raise ValueError(f"V_score 含不在 A 中的域 {d}")
    for d in out.get("V", []):
        if d not in A:
            raise ValueError(f"V 含不在 A 中的域 {d}")
    for d in out["critical"]:
        if d not in A:
            raise ValueError(f"critical 含不在 A 中的域 {d}")
