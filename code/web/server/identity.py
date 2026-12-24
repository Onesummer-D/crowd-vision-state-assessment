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
KNOWN_DIMS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8")
# M4 原始质量门控词表（v0.3 签认）与最终资格词表
VALID_RAW_GATE_STATES = ("fault", "unavailable", "partial", "computable")
VALID_QUALIFICATIONS = ("candidate_met", "candidate_not_met", "not_evaluable")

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
    for key, frame in (("start_ts", fs), ("end_ts", fe)):
        v = wid.get(key)
        if v is None or frame is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"window_id.{key} 必须是有限数")
        if abs(v - frame / fps) > 1e-4:
            raise ValueError(f"window_id.{key} 必须等于 frame_index / fps")
    # 末次观测身份：必须与“实际 last_valid_frame”对应，不得一律以窗口末帧替代。
    lvf = wid.get("last_valid_frame")
    if lvf is not None:
        strict_int(lvf, "window_id.last_valid_frame")
        if fs is not None and lvf < fs:
            raise ValueError("last_valid_frame 不得小于 frame_start")
        if fe is not None and lvf > fe:
            raise ValueError("last_valid_frame 不得大于 frame_end")
    lvt = wid.get("last_valid_ts")
    if lvt is not None:
        if lvf is None:
            raise ValueError("last_valid_ts 存在时 last_valid_frame 必须显式给出")
        if isinstance(lvt, bool) or not isinstance(lvt, (int, float)) or not math.isfinite(lvt):
            raise ValueError("window_id.last_valid_ts 必须是有限数")
        if abs(lvt - lvf / fps) > 1e-4:
            raise ValueError("last_valid_ts 必须等于 last_valid_frame / fps")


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


def check_qualification(payload: dict[str, Any]) -> None:
    """仓储入口资格一致性校验（生成器自检不替代本校验）。

    - 域身份：metrics/diagnostics 与 A/V/V_score/critical 只允许 D1..D8，
      未知域（如 D9）一律拒绝；
    - 域级双资格：metrics 条目必须显式给出 local_eligible / scoring_eligible
      布尔（缺失或非布尔视为非法值）；
    - 门控词表：raw_gate_state ∈ fault/unavailable/partial/computable；
      final_qualification ∈ candidate_met/candidate_not_met/not_evaluable；
    - 资格一致性：candidate_met ⇒ critical ⊆ V_score 且 |V_score| ≥
      coverage.min_valid_domains（拒绝“三域 candidate_met”式矛盾）；
      fault 门控 ⇒ 最终资格不得为 candidate_met；V 为空 ⇒ 不得 candidate_met；
    - no_data：无观测，last_valid_frame / last_valid_ts 必须为 null（不补零、
      不以窗口末帧冒充末次观测）；
    - detail_missing（历史明细未知）：跳过 V↔明细一致性，仅校验域身份、
      词表与最终资格合法性（历史资格如实回放，不由服务端推断）。
    """
    status = payload.get("status")
    raw_gate = payload.get("raw_gate_state")
    if raw_gate is not None and raw_gate not in VALID_RAW_GATE_STATES:
        raise ValueError(f"raw_gate_state 非法：{raw_gate}（仅允许 fault/unavailable/partial/computable）")
    final = payload.get("final_qualification")
    if final is not None and final not in VALID_QUALIFICATIONS:
        raise ValueError(f"final_qualification 非法：{final}")

    metrics = payload.get("metrics")
    if not isinstance(metrics, list):
        raise ValueError("metrics 必须是数组")
    diags = payload.get("diagnostics", [])
    if not isinstance(diags, list):
        raise ValueError("diagnostics 必须是数组")
    seen_dims: set[str] = set()
    for m in metrics + diags:
        if not isinstance(m, dict):
            raise ValueError("metrics/diagnostics 条目必须是对象")
        dim = m.get("dim")
        if not (isinstance(dim, str) and dim):
            raise ValueError("域条目缺少 dim 身份")
        if dim not in KNOWN_DIMS:
            raise ValueError(f"未知指标域 {dim}（仅允许 D1..D8）")
        if dim in seen_dims:
            raise ValueError(f"域 {dim} 重复出现")
        seen_dims.add(dim)
    # 域级双资格（独立诊断域 D8 不参与资格判定，不强制）
    for m in metrics:
        dim = m.get("dim")
        for key in ("local_eligible", "scoring_eligible"):
            if not isinstance(m.get(key), bool):
                raise ValueError(f"域 {dim} 缺少布尔型 {key}（域级双资格必须显式给出）")

    sets = payload.get("domain_sets", {})
    detail_missing = bool(payload.get("detail_missing", False))
    if isinstance(sets, dict) and not detail_missing:
        for key in ("A", "V", "V_score", "critical"):
            v = sets.get(key)
            if isinstance(v, list):
                for d in v:
                    if d not in KNOWN_DIMS:
                        raise ValueError(f"domain_sets.{key} 含未知域 {d}")
        V = set(sets.get("V") or [])
        VS = set(sets.get("V_score") or [])
        critical = set(sets.get("critical") or [])
    else:
        # detail_missing：V/V_score 为未知占位，最终资格是生产时刻保存值的
        # 如实回放，不做集合级门槛推导（不得由服务端推断历史资格）
        V, VS, critical = set(), set(), set()

    if final == "candidate_met" and not detail_missing:
        if raw_gate == "fault":
            raise ValueError("raw_gate=fault 与 candidate_met 矛盾")
        cov = payload.get("coverage")
        min_valid = cov.get("min_valid_domains") if isinstance(cov, dict) else None
        if not (isinstance(min_valid, int) and not isinstance(min_valid, bool) and min_valid >= 1):
            raise ValueError("candidate_met 载荷必须给出合法 coverage.min_valid_domains 门槛")
        if len(VS) < min_valid:
            raise ValueError(
                f"candidate_met 与门槛矛盾：|V_score|={len(VS)} < min_valid_domains={min_valid}")
        missing = critical - VS
        if missing:
            raise ValueError(f"candidate_met 但关键域不在 V_score：{sorted(missing)}")
    if not V and final == "candidate_met" and not detail_missing:
        raise ValueError("V 为空（无有效域）时 final_qualification 不得为 candidate_met")

    # 门控与最终资格的粗一致性（允许 raw_gate 缺失的旧式载荷，不给默认推断）
    if raw_gate == "fault" and final == "candidate_met":
        raise ValueError("fault 门控载荷不得宣称候选资格满足")

    if status == "no_data":
        wid = payload.get("window_id", {})
        if isinstance(wid, dict) and (
            wid.get("last_valid_frame") is not None or wid.get("last_valid_ts") is not None
        ):
            raise ValueError("no_data 窗口无观测：last_valid_frame / last_valid_ts 必须为 null")
