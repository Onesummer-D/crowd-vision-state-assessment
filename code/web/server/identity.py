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
# 评分集合（A/V/V_score/critical）只允许 D1..D7：D8 恒为独立诊断域，
# 不得进入任何评分集合（结构化不适用，不参与任何聚合）。
SET_DIMS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")
# M4 原始质量门控词表（v0.3 签认）与最终资格词表
VALID_RAW_GATE_STATES = ("fault", "unavailable", "partial", "computable")
VALID_QUALIFICATIONS = ("candidate_met", "candidate_not_met", "not_evaluable")
# 域级状态词表：valid 有效 / degraded 降级可展示 / missing 缺失 /
# config_not_ready 配置未就绪（D2/D5 工程 pending）/ diagnostic_only（D8）
VALID_DIM_STATES = ("valid", "degraded", "missing", "config_not_ready", "diagnostic_only")
# 候选评分最少有效域门槛（v0.3 签认 min_valid_domains=4，低于此一律拒绝）
MIN_VALID_DOMAINS = 4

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
    if out["step_frames"] > out["window_frames"]:
        raise ValueError("window_config.step_frames 不得大于 window_frames")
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
    正式评分许可为 true 或非空 CSI/level 一律拒绝；
    time_basis 必须显式为 video_relative；generated_at 必须为合法 Unix 秒；
    csi / level 必须显式给出且为 null（删除字段不得绕过 null 检查）。
    """
    if payload.get("data_origin") != "synthetic":
        raise ValueError("W2 仅接受 synthetic 合成数据（拒绝 authorized 等来源）")
    if payload.get("run_mode") not in VALID_RUN_MODES:
        raise ValueError("W2 仅接受 replay 合成回放数据")
    if payload.get("purpose") not in VALID_PURPOSES:
        raise ValueError("purpose 必须是 debug/candidate 之一")
    if payload.get("formal_scoring_permitted") is not False:
        raise ValueError("formal_scoring_permitted 必须为 false（W2 未开通正式评分）")
    # csi / level 必须显式给出且为 null：删除字段后 .get() 返回 None 不得视为合法
    for key in ("csi", "level"):
        if key not in payload:
            raise ValueError(f"载荷缺少显式 {key} 字段（必须为 null，禁止删除绕过）")
        if payload[key] is not None:
            raise ValueError(f"{key} 必须为 null（W2 不提供任何分值载荷）")
    if payload.get("status") not in VALID_STATUSES:
        raise ValueError("status 非法（仅 ok/not_evaluable/no_data/fault）")
    if payload.get("time_basis") != "video_relative":
        raise ValueError("time_basis 必须显式为 video_relative（时间基不得缺失或非法）")
    gen = payload.get("generated_at")
    if isinstance(gen, bool) or not isinstance(gen, (int, float)) or not math.isfinite(gen):
        raise ValueError("generated_at 必须是合法 Unix 秒（有限数）")
    if gen <= 0 or gen > 4_102_444_800:  # 2100-01-01 之前
        raise ValueError("generated_at 超出合法 Unix 秒范围")


def check_window_bounds(wid: Any, cfg: dict[str, Any]) -> None:
    """窗口身份与配置一致性：帧边界、时间基（frame/fps）。"""
    if not isinstance(wid, dict):
        raise ValueError("window_id 必须是对象")
    index = strict_int(wid.get("index"), "window_id.index")
    # revision 必须显式给出正整数：不自动补 1（缺失修订身份一律拒绝）
    if "revision" not in wid or wid["revision"] is None:
        raise ValueError("window_id.revision 必须显式给出（不自动补 1）")
    strict_int(wid["revision"], "window_id.revision", minimum=1, maximum=MAX_REVISION)
    canon = canonical_window_config(cfg)
    wf, step, fps = canon["window_frames"], canon["step_frames"], float(canon["fps"])
    # 帧边界必须显式给出（删除 frame_start/frame_end 不得跳过边界校验）
    for key in ("frame_start", "frame_end", "start_ts", "end_ts"):
        if key not in wid or wid[key] is None:
            raise ValueError(f"window_id.{key} 必须显式给出（缺失不得绕过边界校验）")
    fs = wid["frame_start"]
    fe = wid["frame_end"]
    strict_int(fs, "window_id.frame_start")
    strict_int(fe, "window_id.frame_end")
    if fs != index * step:
        raise ValueError("frame_start 必须等于 index × step_frames")
    if fe != fs + wf - 1:
        raise ValueError("frame_end 必须等于 frame_start + window_frames − 1")
    for key, frame in (("start_ts", fs), ("end_ts", fe)):
        v = wid[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"window_id.{key} 必须是有限数")
        if abs(v - frame / fps) > 1e-4:
            raise ValueError(f"window_id.{key} 必须等于 frame_index / fps")
    # 末次观测身份：必须与“实际 last_valid_frame”对应，不得一律以窗口末帧替代；
    # last_valid_frame 与 last_valid_ts 必须成对出现（单侧缺失一律拒绝）。
    lvf = wid.get("last_valid_frame")
    lvt = wid.get("last_valid_ts")
    if (lvf is None) != (lvt is None):
        raise ValueError("last_valid_frame 与 last_valid_ts 必须同时给出或同时为 null")
    if lvf is not None:
        strict_int(lvf, "window_id.last_valid_frame")
        if lvf < fs:
            raise ValueError("last_valid_frame 不得小于 frame_start")
        if lvf > fe:
            raise ValueError("last_valid_frame 不得大于 frame_end")
        if isinstance(lvt, bool) or not isinstance(lvt, (int, float)) or not math.isfinite(lvt):
            raise ValueError("window_id.last_valid_ts 必须是有限数")
        if abs(lvt - lvf / fps) > 1e-4:
            raise ValueError("last_valid_ts 必须等于 last_valid_frame / fps")


def strict_detail_missing(payload: dict[str, Any]) -> bool:
    """detail_missing 必须是严格布尔：字符串 "false" 不得经 bool() 转换为 true。"""
    v = payload.get("detail_missing", False)
    if not isinstance(v, bool):
        raise ValueError("detail_missing 必须是严格布尔（字符串不得绕过集合校验）")
    return v


def check_domain_sets(payload: dict[str, Any]) -> None:
    """集合包含校验：V_score ⊆ V ⊆ A、Critical ⊆ A。

    detail_missing（历史明细未知）：V/V_score 允许为 null（未知占位），
    与真实空集合（[]）严格区分；其余窗口 V/V_score 必须为列表。
    评分集合只允许 D1..D7：D8 恒为独立诊断域，进入任何集合一律拒绝。
    """
    sets = payload.get("domain_sets")
    if not isinstance(sets, dict):
        raise ValueError("domain_sets 缺失或不是对象")
    detail_missing = strict_detail_missing(payload)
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
        for d in v:
            if d not in SET_DIMS:
                raise ValueError(
                    f"domain_sets.{key} 含非评分域 {d}（D8 恒为独立诊断域，禁止进入集合）")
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

    - 域身份：metrics/diagnostics 只允许 D1..D8，未知域（如 D9）一律拒绝；
    - 域状态词表：valid/degraded/missing/config_not_ready/diagnostic_only，
      非法状态一律拒绝；
    - 域级双资格：metrics 条目必须显式给出布尔 local_eligible /
      scoring_eligible（缺失或非布尔视为非法值）；
    - 集合↔明细语义一致性（detail_missing 时跳过集合级判定）：
      scoring_eligible=false 的域进入 V/V_score → 拒绝；
      D8 进入 A/V/V_score/critical → 拒绝；
      degraded 域获得评分资格（scoring_eligible=true）→ 拒绝；
      D2/D5（config_not_ready）与 D7（默认 pending/missing）产生候选分值
      （inmv 为数值）→ 拒绝；
    - 门控词表与最终资格：raw_gate_state ∈ fault/unavailable/partial/computable；
      final_qualification ∈ candidate_met/candidate_not_met/not_evaluable；
      unavailable/fault 门控与 candidate_met 矛盾 → 拒绝；
      candidate_met ⇒ |V_score| ≥ coverage.min_valid_domains（≥4）且 critical ⊆ V_score；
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
        state = m.get("state")
        if state not in VALID_DIM_STATES:
            raise ValueError(f"域 {dim} 状态非法：{state}（仅允许 {'/'.join(VALID_DIM_STATES)}）")

    # 域级双资格与候选分值语义（独立诊断域 D8 不参与资格判定，不强制双资格）
    metric_by_dim: dict[str, dict[str, Any]] = {}
    for m in metrics:
        dim = m.get("dim")
        metric_by_dim[dim] = m
        inmv = m.get("inmv")
        if inmv is not None and (
            isinstance(inmv, bool) or not isinstance(inmv, (int, float)) or not math.isfinite(inmv)
        ):
            raise ValueError(f"域 {dim} 的 inmv 必须是有限数或 null")
        # INMV 为 0–100 尺度候选分值：出现即必须在量程内（前端不做归一化，不静默钳制）
        if inmv is not None and not (0 <= inmv <= 100):
            raise ValueError(f"域 {dim} 的 inmv={inmv} 超出 0–100 候选分值量程，已拒绝")
        if dim == "D8":
            continue
        for key in ("local_eligible", "scoring_eligible"):
            if not isinstance(m.get(key), bool):
                raise ValueError(f"域 {dim} 缺少布尔型 {key}（域级双资格必须显式给出）")
        state = m.get("state")
        scoring = m.get("scoring_eligible")
        if state == "degraded" and scoring is True:
            raise ValueError(f"域 {dim} degraded（降级）：降级值可展示但无评分资格，scoring_eligible 必须为 false")
        # 缺失/未就绪域不得持有评分资格（伪装 valid 不得绕过 pending 限制）
        if state in ("missing", "config_not_ready") and scoring is True:
            raise ValueError(f"域 {dim} 状态 {state}：不得持有评分资格（scoring_eligible 必须为 false）")
        # D2/D5 工程 pending 与 D7 默认 pending：不得产生候选分值
        if state == "config_not_ready" and inmv is not None:
            raise ValueError(f"域 {dim} 配置未就绪（pending）：不得产生候选分值（inmv 必须为 null）")
        if dim == "D7" and state == "missing" and inmv is not None:
            raise ValueError("D7 默认 pending（在线统计接线未完成）：不得产生候选分值（inmv 必须为 null）")
        # D2/D5 接线未完成（M3 pending）：W2 载荷仅允许 config_not_ready，伪装 valid 一律拒绝
        if dim in ("D2", "D5") and state != "config_not_ready":
            raise ValueError(f"域 {dim} 工程 pending：W2 载荷 state 必须为 config_not_ready（拒绝伪装 {state}）")

    sets = payload.get("domain_sets", {})
    detail_missing = strict_detail_missing(payload)
    if isinstance(sets, dict) and not detail_missing:
        for key in ("A", "V", "V_score", "critical"):
            v = sets.get(key)
            if isinstance(v, list):
                for d in v:
                    if d not in SET_DIMS:
                        raise ValueError(
                            f"domain_sets.{key} 含非评分域 {d}"
                            "（D8 恒为独立诊断域，禁止进入 A/V/V_score/critical）")
        V = set(sets.get("V") or [])
        VS = set(sets.get("V_score") or [])
        critical = set(sets.get("critical") or [])
        # 集合↔明细语义一致性：scoring_eligible=false 的域不得进入 V/V_score
        for d in sorted(V | VS):
            entry = metric_by_dim.get(d)
            if entry is None:
                raise ValueError(f"集合含域 {d} 但 metrics 无对应条目（缺失必要明细身份）")
            if entry.get("scoring_eligible") is not True:
                raise ValueError(
                    f"scoring_eligible=false 的域 {d} 进入 V/V_score（非法资格结构，已拒绝）")
        # V_score 成员必须具备完整有效候选分值（0–100 数值）：
        # V 允许大于 V_score（归一化缺失的原始有效域保留在 V，不被错误删除）
        for d in sorted(VS):
            entry = metric_by_dim.get(d)
            if entry is None:
                raise ValueError(f"V_score 含域 {d} 但 metrics 无对应条目")
            v = entry.get("inmv")
            if not (isinstance(v, (int, float)) and not isinstance(v, bool)
                    and math.isfinite(v) and 0 <= v <= 100):
                raise ValueError(
                    f"V_score 成员 {d} 的 inmv={v} 不是完整有效候选分值（必须 0–100 数值），已拒绝")
    else:
        # detail_missing：V/V_score 为未知占位，最终资格是生产时刻保存值的
        # 如实回放，不做集合级门槛推导（不得由服务端推断历史资格）
        V, VS, critical = set(), set(), set()

    if final == "candidate_met" and not detail_missing:
        # 门控与最终资格矛盾：unavailable/fault 门控下不得宣称候选资格满足
        if raw_gate in ("fault", "unavailable"):
            raise ValueError(f"raw_gate={raw_gate} 与 candidate_met 矛盾（降级值可展示，无有效评分资格）")
        cov = payload.get("coverage")
        min_valid = cov.get("min_valid_domains") if isinstance(cov, dict) else None
        if not (isinstance(min_valid, int) and not isinstance(min_valid, bool)):
            raise ValueError("candidate_met 载荷必须给出严格整数 coverage.min_valid_domains 门槛")
        if min_valid < MIN_VALID_DOMAINS:
            raise ValueError(
                f"candidate_met 候选最少有效域门槛 {min_valid} 低于签认值 {MIN_VALID_DOMAINS}，已拒绝")
        if len(VS) < min_valid:
            raise ValueError(
                f"candidate_met 与门槛矛盾：|V_score|={len(VS)} < min_valid_domains={min_valid}")
        missing = critical - VS
        if missing:
            raise ValueError(f"candidate_met 但关键域不在 V_score：{sorted(missing)}")
    if not V and final == "candidate_met" and not detail_missing:
        raise ValueError("V 为空（无有效域）时 final_qualification 不得为 candidate_met")

    # 门控与最终资格的粗一致性（允许 raw_gate 缺失的旧式载荷，不给默认推断）
    if raw_gate in ("fault", "unavailable") and final == "candidate_met":
        raise ValueError(f"{raw_gate} 门控载荷不得宣称候选资格满足")

    # 窗口状态与候选资格矛盾：故障/无数据窗口不得宣称候选资格满足
    if status in ("fault", "no_data") and final == "candidate_met":
        raise ValueError(f"status={status} 与 candidate_met 矛盾（故障/无数据窗口无评分资格）")

    if status == "no_data":
        wid = payload.get("window_id", {})
        if isinstance(wid, dict) and (
            wid.get("last_valid_frame") is not None or wid.get("last_valid_ts") is not None
        ):
            raise ValueError("no_data 窗口无观测：last_valid_frame / last_valid_ts 必须为 null")
