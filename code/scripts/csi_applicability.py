# -*- coding: utf-8 -*-
"""CSI M2 指标适用性模块（终审放行实施，rq2/csi-m2-m4-v1）。

职责（docs/CSIM2四轴与适用性规则表.md v3）：
- 输入区域四轴配置（+区域用途/主方向额外配置）与方向口径会签状态；
- 输出适用集合 A、关键集合、结构不适用（not_applicable，仅限真实结构
  不适用）、配置未就绪（config_not_ready）、非法配置（config_invalid）；
- **不**做归一化、不聚合、不改动态指标实现。

边界：
- not_applicable 仅限真实结构不适用（非 corridor 的 D6）；
- 缺主方向 / 方向未会签 / 阶段缺失 / 区域用途缺失一律记 config_not_ready，
  不得借 not_applicable 规避关键门控；
- 非法配置 → config_invalid（交 M4 优先级 A 判 fault）；
- D8 拓扑会签前 diagnostic_only，不入评分分母；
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
    缺失按 config_not_ready 语义处理，不算非法。"""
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
        elif not (isinstance(md.get("version"), str) and md["version"]):
            bad.append("main_directions.version: 非法（须为非空字符串）")
    return bad


def evaluate_applicability(zone_cfg, signoffs=None):
    """M2 适用性判定。

    zone_cfg：{"zone_type", "bottleneck", "activity_phase", "mode",
              "region_purpose", "main_directions"}
    signoffs：csi_rules.DEFAULT_SIGNOFFS 同构 dict。

    返回 {"applicable", "critical", "not_applicable", "config_not_ready",
          "config_invalid", "main_direction_effective"}：
    - applicable：适用评分域列表（D1–D7 子集；D8 恒不入）；
    - critical：关键域子集（D1 恒在；D3 瓶颈或 unconfirmed；D6 corridor）；
    - not_applicable：[{"domain", "reason": "structure"}]；
    - config_not_ready：[{"domain", "reason"}]（该域不可评分但未缺数据结构）；
    - config_invalid：[str]（非法配置项；非空时整体 fault，由 M4 判 A）；
    - main_direction_effective：实际应传入动态计算的主方向
      {"vector", "version"} 或 None（m2-08 联调断言项）。
    """
    z = dict(zone_cfg or {})
    so = cr.validate_signoffs(signoffs)

    config_invalid = _validate_zone_cfg(z)
    if config_invalid:
        return {"applicable": [], "critical": [], "not_applicable": [],
                "config_not_ready": [], "config_invalid": config_invalid,
                "diagnostic_only": [], "main_direction_effective": None}

    zone_type = z["zone_type"]
    bottleneck = z["bottleneck"]
    phase = z.get("activity_phase")
    purpose = z.get("region_purpose")
    md = z.get("main_directions")

    applicable, critical = [], []
    not_applicable, config_not_ready = [], []
    diagnostic_only = []   # 诊断口径（如通行区 entry 滞留；D8 恒不入）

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

    # D3 滞留：适用（entry 按区域用途判断）；瓶颈或属性未确认时关键
    d3_ok = True
    if phase == "entry":
        if purpose is None:
            _not_ready("D3", "region_purpose_unconfigured")
            d3_ok = False
        elif purpose == "circulation":
            # 通行性区域 entry 滞留按诊断口径：不入正式适用集合
            diagnostic_only.append({"domain": "D3",
                                    "reason": "entry_circulation_diagnostic"})
            d3_ok = False
    if d3_ok:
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

    # D7 停留：同 D3 的 entry 区域用途判断
    d7_ok = True
    if phase == "entry":
        if purpose is None:
            _not_ready("D7", "region_purpose_unconfigured")
            d7_ok = False
        elif purpose == "circulation":
            diagnostic_only.append({"domain": "D7",
                                    "reason": "entry_circulation_diagnostic"})
            d7_ok = False
    if d7_ok:
        applicable.append("D7")

    # D8 diagnostic_only：不入适用集合（拓扑会签前）
    md_eff = None
    if md is not None:
        md_eff = {"vector": list(md["vector"]), "version": md["version"]}
    return {"applicable": applicable, "critical": critical,
            "not_applicable": not_applicable,
            "config_not_ready": config_not_ready,
            "config_invalid": config_invalid,
            "diagnostic_only": diagnostic_only,
            "main_direction_effective": md_eff,
            "bottleneck_unconfirmed": bottleneck == "unconfirmed"}
