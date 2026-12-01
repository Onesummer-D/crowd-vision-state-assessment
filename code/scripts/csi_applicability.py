# -*- coding: utf-8 -*-
"""CSI M2 指标适用性模块（PR #22 复审 P0.2 整改版，rq2/csi-m2-m4-v1）。

职责（docs/CSIM2四轴与适用性规则表.md v3 + PR #22 复审 P0.2）：
- 输入区域四轴配置（+区域用途/主方向额外配置）与方向口径会签状态；
- 输出适用集合 A、关键集合、结构不适用（not_applicable，仅限真实结构
  不适用）、配置未就绪（config_not_ready）、非法配置（config_invalid）、
  D8 诊断口径声明及系统模式/规则配置版本/方向会签状态；
- **不**做归一化、不聚合、不改动态指标实现。

PR #22 复审整改要点（P0.2）：
- entry 阶段 region_purpose 缺失：D3/D7 **保留适用性**并标记
  config_not_ready（region_purpose_unconfigured），不再移出适用集合；
- 配置缺失一律保留适用性 + config_not_ready，不借剔除缩小 A；
- 瓶颈 true/unconfirmed 时 D3 保持适用且关键：**瓶颈诊断优先于通行
  区域（circulation）entry 诊断口径**（仅 bottleneck=false 的通行区
  entry 滞留按诊断口径剔除）；
- D8 显式输出 diagnostic_only + topology_pending_signoff；
- 输出 system_mode / rules_config_version / direction_signoffs；
  mode=formal 仅为输入模式声明，**不**等同于正式评分许可
  （formal_scoring_permitted 恒 False，方向口径与 D8 拓扑会签前不评分）；
- 主方向零向量 / 非有限范数 / 空白版本 / 非法坐标 → config_invalid
  （单主方向按地面坐标口径；双向通道保持待验证范围，不在本轮）。

边界：
- not_applicable 仅限真实结构不适用（非 corridor 的 D6）；
- 非法配置 → config_invalid（交 M4 优先级 A 判 fault）；
- bottleneck 未确认不解除 D3 关键性；
- 主方向属额外配置（非第五轴），随版本管理。

用法（仓库根目录）：
    python code/tests/test_csi_m2_applicability.py
"""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_rules as cr               # noqa: E402

# 阶段敏感的方向类指标（阶段缺失 → config_not_ready，方向未就绪）
_PHASE_DEPENDENT = ("D2", "D4", "D5")


def _validate_zone_cfg(z):
    """四轴 + 额外配置词表校验（非法 → config_invalid 列表）。

    activity_phase / region_purpose / main_directions 允许 None（缺失），
    缺失按 config_not_ready 语义处理，不算非法。主方向按地面坐标口径：
    二维有限向量且**范数 > 0**（拒绝零向量），版本为非空字符串。"""
    bad = []
    if z.get("zone_type") not in cr.ZONE_TYPES:
        bad.append(f"zone_type: {z.get('zone_type')!r}")
    if z.get("bottleneck") not in cr.BOTTLENECK_VALUES:
        bad.append(f"bottleneck: {z.get('bottleneck')!r}")
    ph = z.get("activity_phase")
    if ph is not None and ph not in cr.ACTIVITY_PHASES:
        bad.append(f"activity_phase: {ph!r}")
    if z.get("mode") not in cr.MODES:
        bad.append(f"mode: {z.get('mode')!r}")
    rp = z.get("region_purpose")
    if rp is not None and rp not in cr.REGION_PURPOSES:
        bad.append(f"region_purpose: {rp!r}")
    md = z.get("main_directions")
    if md is not None:
        vec = md.get("vector") if isinstance(md, dict) else None
        ok = isinstance(vec, (list, tuple)) and len(vec) == 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) for v in vec)
        if not ok:
            bad.append("main_directions.vector: 非法（须为二维有限向量）")
        else:
            norm = math.hypot(vec[0], vec[1])
            if not math.isfinite(norm) or norm <= 0:
                bad.append("main_directions.vector: 非法（零向量/非有限范数）")
        if not (isinstance(md.get("version"), str) and md["version"]):
            bad.append("main_directions.version: 非法（须为非空字符串）")
    return bad


def _base_result(config_invalid):
    return {"applicable": [], "critical": [], "not_applicable": [],
            "config_not_ready": [], "config_invalid": config_invalid,
            "diagnostic_only": [],
            "d8": {"domain": "D8", "status": "diagnostic_only",
                   "reason": "topology_pending_signoff"},
            "topology_pending_signoff": True,
            "main_direction_effective": None}


def evaluate_applicability(zone_cfg, signoffs=None):
    """M2 适用性判定。

    zone_cfg：{"zone_type", "bottleneck", "activity_phase", "mode",
              "region_purpose", "main_directions"}
    signoffs：csi_rules.DEFAULT_SIGNOFFS 同构 dict。

    返回 {"applicable", "critical", "not_applicable", "config_not_ready",
          "config_invalid", "diagnostic_only", "d8",
          "topology_pending_signoff", "main_direction_effective",
          "system_mode", "rules_config_version", "direction_signoffs",
          "formal_scoring_permitted", "bottleneck_unconfirmed"}：
    - applicable：适用评分域列表（D1–D7 子集；D8 恒不入）；配置缺失的域
      **保留在适用集合**并同步登记 config_not_ready（不剔除缩小 A）；
    - critical：关键域子集（D1 恒在；D3 瓶颈 true/unconfirmed 时关键；
      D6 corridor 关键）；关键集合 ⊆ 适用集合；
    - not_applicable：[{"domain", "reason": "structure"}]（仅限真实结构
      不适用）；
    - config_not_ready：[{"domain", "reason"}]；
    - config_invalid：[str]（非空时整体 fault，由 M4 判 A）；
    - diagnostic_only：通行区 entry 滞留等诊断口径剔除项（瓶颈诊断
      优先：bottleneck true/unconfirmed 时 D3 不剔入此处）；
    - d8 / topology_pending_signoff：D8 拓扑会签前 diagnostic_only；
    - main_direction_effective：实际应传入动态计算的主方向
      {"vector", "version"} 或 None（m2-08 联调断言项）；
    - system_mode / rules_config_version / direction_signoffs：输出
      系统模式、规则配置版本与方向会签状态；formal_scoring_permitted
      恒 False——mode=formal 不直接等同正式评分许可。
    """
    z = dict(zone_cfg or {})
    so = cr.validate_signoffs(signoffs)

    config_invalid = _validate_zone_cfg(z)
    base = _base_result(config_invalid)
    base.update({
        "system_mode": z.get("mode"),
        "rules_config_version": cr.RULES_CONFIG_VERSION,
        "direction_signoffs": so,
        "formal_scoring_permitted": False,
        "bottleneck_unconfirmed": z.get("bottleneck") == "unconfirmed",
    })
    if config_invalid:
        return base

    zone_type = z["zone_type"]
    bottleneck = z["bottleneck"]
    phase = z.get("activity_phase")
    purpose = z.get("region_purpose")
    md = z.get("main_directions")

    # 主方向仅在 corridor 生效（本轮裁定 §三）：open 区域携带主方向属
    # 配置错误，显式拒绝（不得静默忽略，也不得借此操纵 D6 适用性）
    if zone_type == "open" and md is not None:
        base["config_invalid"] = [
            "main_directions: 仅 corridor 生效（open 区域不得配置主方向）"]
        return base

    applicable, critical = [], []
    not_applicable, config_not_ready = [], []
    diagnostic_only = []   # 诊断口径（通行区 entry 滞留；D8 单独声明）

    def _not_ready(domain, reason):
        config_not_ready.append({"domain": domain, "reason": reason})

    # D1 密度：始终适用、始终关键
    applicable.append("D1")
    critical.append("D1")

    # D2 流量：适用；exit 重标未会签 → 未就绪；阶段缺失 → 未就绪
    applicable.append("D2")
    if phase is None:
        _not_ready("D2", "phase_missing")
    elif phase == "exit" and not so["D2_exit_relabel"]:
        _not_ready("D2", "direction_pending_signoff")

    # D3 滞留：适用（配置缺失保留适用性并标记未就绪）；瓶颈
    # true/unconfirmed 时关键且**优先于通行区 entry 诊断口径**
    if phase == "entry" and purpose is None:
        _not_ready("D3", "region_purpose_unconfigured")
    if phase == "entry" and purpose == "circulation" \
            and bottleneck == "false":
        # 仅非瓶颈通行区：entry 滞留按诊断口径，不入正式适用集合
        diagnostic_only.append({"domain": "D3",
                                "reason": "entry_circulation_diagnostic"})
    else:
        applicable.append("D3")
    if bottleneck in ("true", "unconfirmed"):
        critical.append("D3")

    # D4 速度：适用；corridor 分阶段下限未会签 → 未就绪；阶段缺失 → 未就绪
    applicable.append("D4")
    if phase is None:
        _not_ready("D4", "phase_missing")
    elif zone_type == "corridor" and not so["D4_phase_speed_lower"]:
        _not_ready("D4", "direction_pending_signoff")

    # D5 方向集中度：适用；阶段缺失或未会签 → 未就绪
    applicable.append("D5")
    if phase is None:
        _not_ready("D5", "phase_missing")
    elif not so["D5_phase_read"]:
        _not_ready("D5", "direction_pending_signoff")

    # D6 逆向比例：非 corridor 结构不适用；corridor 缺主方向 → 未就绪；
    # 单向 corridor 场景关键
    if zone_type == "corridor":
        applicable.append("D6")
        critical.append("D6")
        if md is None:
            _not_ready("D6", "main_direction_unconfigured")
    else:
        not_applicable.append({"domain": "D6", "reason": "structure"})

    # D7 停留：同 D3 的 entry 区域用途判断（配置缺失保留适用性）
    if phase == "entry" and purpose is None:
        _not_ready("D7", "region_purpose_unconfigured")
    if phase == "entry" and purpose == "circulation" \
            and bottleneck == "false":
        diagnostic_only.append({"domain": "D7",
                                "reason": "entry_circulation_diagnostic"})
    else:
        applicable.append("D7")

    md_eff = None
    if md is not None:
        # 地面坐标口径明确标注（单主方向边界，双向为候选）
        md_eff = {"vector": list(md["vector"]), "version": md["version"],
                  "coordinate_frame": "ground"}
    base.update({"applicable": applicable, "critical": critical,
                 "not_applicable": not_applicable,
                 "config_not_ready": config_not_ready,
                 "diagnostic_only": diagnostic_only,
                 "main_direction_effective": md_eff})
    return base
