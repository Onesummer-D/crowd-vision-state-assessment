# -*- coding: utf-8 -*-
"""CSI 独立规则配置（M2/M4 共用，终审裁定"独立规则配置"）。

所有阈值与词表集中在此，全部参数化；正式值未冻结，待 P1–P6 受控采集
与会签后更新。规则语义依据：
- docs/CSIM2四轴与适用性规则表.md（v3）
- docs/CSIM4质量门控规则表.md（v3）
- docs/CSIM2M4决策用例fixture规格.md（v1）
"""
import math

# ---- 四轴词表（M2 v3 §一）----------------------------------------------
ZONE_TYPES = ("open", "corridor")
BOTTLENECK_VALUES = ("true", "false", "unconfirmed")
ACTIVITY_PHASES = ("entry", "live", "exit")
MODES = ("debug", "formal")
REGION_PURPOSES = ("waiting", "circulation")

# ---- 评分域 ------------------------------------------------------------
SCORING_DOMAINS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")
DIAGNOSTIC_DOMAINS = ("D8",)   # 拓扑会签前 diagnostic_only，不入评分分母

# ---- 关键性（M4 v3 §五：D1 始终关键；D3 瓶颈或属性未确认时关键；
#      D6 单向 corridor 关键；其余一般）----------------------------------

# ---- 候选门控参数（全部未冻结）-----------------------------------------
DEFAULT_PARAMS = {
    "coverage_min": 0.8,          # 有效帧覆盖门槛
    "min_valid_domains": 4,       # 有效集合候选最少域数
    "min_samples": 5,             # 每指标最少有效样本数
    "extreme_low": None,          # 机制 2 候选极端下界（待实测）
    "extreme_high": None,         # 机制 2 候选极端上界（待实测）
    "high_density_threshold": None,  # 机制 3 候选高密度阈值（待实测）
}

# 方向口径会签状态（M2 v3 §三：未会签指标记 config 未就绪，不得评分）
DEFAULT_SIGNOFFS = {
    "D2_exit_relabel": False,        # exit 阶段通行量方向重标
    "D4_phase_speed_lower": False,   # corridor 分阶段速度下限
    "D5_phase_read": False,          # 分阶段方向判读口径
}


def validate_params(params):
    """门控参数结构校验：整数/浮点类型合法、阈值非负；非法 → ValueError
    （M4 v3 §四-7：禁止静默截断，非法即拒绝）。"""
    p = dict(DEFAULT_PARAMS)
    p.update(params or {})
    for k in ("coverage_min", "min_samples", "min_valid_domains"):
        v = p[k]
        if not isinstance(v, (int, float)) or isinstance(v, bool) \
                or not math.isfinite(v) or v < 0:
            raise ValueError(f"门控参数非法：{k}={v!r}（须为非负有限数）")
    for k in ("extreme_low", "extreme_high", "high_density_threshold"):
        v = p[k]
        if v is not None and (not isinstance(v, (int, float))
                              or isinstance(v, bool)
                              or not math.isfinite(v) or v < 0):
            raise ValueError(f"门控参数非法：{k}={v!r}（须为 None 或非负有限数）")
    return p


def validate_signoffs(signoffs):
    s = dict(DEFAULT_SIGNOFFS)
    s.update(signoffs or {})
    for k, v in s.items():
        if not isinstance(v, bool):
            raise ValueError(f"会签状态非法：{k}={v!r}（须为布尔）")
    return s
