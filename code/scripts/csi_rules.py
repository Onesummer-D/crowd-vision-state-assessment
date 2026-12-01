# -*- coding: utf-8 -*-
"""CSI 独立规则配置（M2/M4 共用，终审裁定"独立规则配置"）。

所有阈值与词表集中在此，全部参数化；正式值未冻结，待 P1–P6 受控采集
与会签后更新。规则语义依据：
- docs/CSIM2四轴与适用性规则表.md（v3）
- docs/CSIM4质量门控规则表.md（v3）
- docs/CSIM2M4决策用例fixture规格.md（v1）

PR #22 复审整改（P0.1/P0.2）：
- 机制 2 候选阈值按**指标域及单位**独立配置（mech2_candidate_lines），
  禁止用一个原始数值阈值跨密度、滞留与逆向比例；
- coverage_min ∈ (0,1]；min_samples / min_valid_domains 为合法正整数
  （拒绝布尔、非整数、NaN 与非法范围）；未知配置项显式拒绝；
- 候选阈值默认关闭（None / 空表），不提前冻结正式值。

PR #22 本轮裁定整改（§二/§三）：
- 指标原始值范围：D1/D2/D4/D7 非负有限；D5/D6 ∈ [0,1]；D3 N_stag
  非负整数、growth_per_s 有限（允许负）——范围校验在 M4 _norm_states；
- mech2 候选线 unit 必须与 DOMAIN_UNITS[域] 一致（不得仅非空串），
  D3 尚无会签合成标量 → 显式拒绝 D3 候选线；
- 候选阈值（mech2 线/高密度阈值）仅在显式标注的合成候选测试开启：
  params 须含 candidate_test_labeled=true，否则拒绝；默认关闭；
- normalize_window_config：共享规范化窗口/门控配置入口，同一实际
  参数驱动 dynamic、adapter 与 gate（joint_consume 默认经此入口）。
"""
import math

# ---- 规则配置版本（随配置变更留痕，进入 M2 输出与联合消费 meta）---------
RULES_CONFIG_VERSION = "csi-rules-v3.1"

# ---- 四轴词表（M2 v3 §一）----------------------------------------------
ZONE_TYPES = ("open", "corridor")
BOTTLENECK_VALUES = ("true", "false", "unconfirmed")
ACTIVITY_PHASES = ("entry", "live", "exit")
MODES = ("debug", "formal")
REGION_PURPOSES = ("waiting", "circulation")

# ---- 评分域 ------------------------------------------------------------
SCORING_DOMAINS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")
DIAGNOSTIC_DOMAINS = ("D8",)   # 拓扑会签前 diagnostic_only，不入评分分母

# ---- 指标域单位（机制 2 候选阈值按域+单位独立配置）----------------------
DOMAIN_UNITS = {
    "D1": "人/m²",
    "D2": "人/s（confirmed 合计）",
    "D3": "N_stag(人) 与 growth_per_s(人/s) 成分（M4 不合成）",
    "D4": "m/s",
    "D5": "[0,1]",
    "D6": "[0,1]",
    "D7": "s",
}

# ---- 候选门控参数（全部未冻结）-----------------------------------------
DEFAULT_PARAMS = {
    "coverage_min": 0.8,              # 有效帧覆盖门槛 ∈ (0,1]
    "min_valid_domains": 4,           # 有效集合候选最少域数（正整数）
    "min_samples": 5,                 # 每指标最少有效样本数（正整数）
    # 机制 2 候选极端线：{域: {"low": None|数, "high": None|数,
    #                         "unit": 单位串}}；默认空表 = 关闭
    "mech2_candidate_lines": {},
    # 机制 3 候选高密度阈值（人/m²，D1 单位固定）；None = 关闭
    "high_density_threshold": None,
    # 合成候选测试显式标注（本轮裁定：未会签异常方向仅允许明确标注的
    # 合成候选测试，默认关闭）：设置任何候选阈值时必须为 true
    "candidate_test_labeled": False,
}

_PARAM_KEYS = set(DEFAULT_PARAMS)


# ---- 方向口径会签状态（M2 v3 §三：未会签指标记 config 未就绪，不得评分）
DEFAULT_SIGNOFFS = {
    "D2_exit_relabel": False,        # exit 阶段通行量方向重标
    "D4_phase_speed_lower": False,   # corridor 分阶段速度下限
    "D5_phase_read": False,          # 分阶段方向判读口径
}


def _strict_positive_int(name, v):
    """合法正整数：拒绝布尔、非整数、NaN/inf 与 <1（禁止静默截断）。"""
    if isinstance(v, bool):
        raise ValueError(f"门控参数非法：{name}={v!r}（须为正整数）")
    if isinstance(v, int):
        n = v
    elif isinstance(v, float):
        if not (math.isfinite(v) and v.is_integer()):
            raise ValueError(
                f"门控参数非法：{name}={v!r}（须为正整数，禁止静默截断）")
        n = int(v)
    else:
        raise ValueError(f"门控参数非法：{name}={v!r}（须为正整数）")
    if n < 1:
        raise ValueError(f"门控参数非法：{name}={v!r}（须 ≥ 1）")
    return n


def _nonneg_finite(name, v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(v) or v < 0:
        raise ValueError(f"门控参数非法：{name}={v!r}（须为非负有限数）")
    return v


def validate_params(params):
    """门控参数结构校验（非法 → ValueError，由 M4 适配为优先级 A fault）。

    - 未知配置项显式拒绝（不静默忽略）；
    - coverage_min ∈ (0,1]；min_samples / min_valid_domains 合法正整数；
    - 机制 2 候选线按域+单位独立配置，仅接受评分域，low < high，
      unit 必须与 DOMAIN_UNITS[域] 一致；D3 尚无会签合成标量，拒绝
      D3 候选线（不虚构标量阈值）；
    - 机制 3 候选阈值 None 或正有限数（人/m²）；
    - 设置任何候选阈值（机制 2 线非空或机制 3 阈值非 None）时
      candidate_test_labeled 必须为 true（合成候选测试显式标注）。
    """
    p = dict(DEFAULT_PARAMS)
    p.update(params or {})
    unknown = set(p) - _PARAM_KEYS
    if unknown:
        raise ValueError(f"门控参数含未知配置项：{sorted(unknown)}")
    labeled = p["candidate_test_labeled"]
    if not isinstance(labeled, bool):
        raise ValueError(
            f"门控参数非法：candidate_test_labeled={labeled!r}（须为布尔）")
    cov = p["coverage_min"]
    if isinstance(cov, bool) or not isinstance(cov, (int, float)) \
            or not math.isfinite(cov) or not (0.0 < cov <= 1.0):
        raise ValueError(f"门控参数非法：coverage_min={cov!r}（须在 (0,1]）")
    p["coverage_min"] = float(cov)
    p["min_samples"] = _strict_positive_int("min_samples", p["min_samples"])
    p["min_valid_domains"] = _strict_positive_int(
        "min_valid_domains", p["min_valid_domains"])
    lines = p["mech2_candidate_lines"]
    if lines is None:
        lines = {}
    if not isinstance(lines, dict):
        raise ValueError("门控参数非法：mech2_candidate_lines 须为字典或 None")
    norm_lines = {}
    for d, line in lines.items():
        if d not in SCORING_DOMAINS:
            raise ValueError(
                f"门控参数非法：mech2_candidate_lines 含未知域 {d!r}")
        if d == "D3":
            raise ValueError(
                "门控参数非法：D3 尚无会签合成标量，不接受 D3 候选阈值"
                "（禁止虚构 D3 标量）")
        if not isinstance(line, dict):
            raise ValueError(f"门控参数非法：mech2_candidate_lines[{d!r}]")
        low, high = line.get("low"), line.get("high")
        if low is not None:
            low = _nonneg_finite(f"mech2_candidate_lines[{d}].low", low)
        if high is not None:
            high = _nonneg_finite(f"mech2_candidate_lines[{d}].high", high)
        if low is not None and high is not None and low >= high:
            raise ValueError(
                f"门控参数非法：mech2_candidate_lines[{d}] 须 low < high")
        unit = line.get("unit")
        if unit != DOMAIN_UNITS[d]:
            raise ValueError(
                f"门控参数非法：mech2_candidate_lines[{d}].unit 必须与该域"
                f"原始字段单位一致（{DOMAIN_UNITS[d]!r}），实际 {unit!r}")
        norm_lines[d] = {"low": low, "high": high, "unit": unit}
    p["mech2_candidate_lines"] = norm_lines
    hdt = p["high_density_threshold"]
    if hdt is not None:
        if isinstance(hdt, bool) or not isinstance(hdt, (int, float)) \
                or not math.isfinite(hdt) or hdt <= 0:
            raise ValueError(
                f"门控参数非法：high_density_threshold={hdt!r}"
                "（须为 None 或正有限数，人/m²）")
    if (norm_lines or hdt is not None) and not labeled:
        raise ValueError(
            "门控参数非法：设置候选阈值（机制 2 线/机制 3 阈值）时"
            "candidate_test_labeled 必须为 true（合成候选测试显式标注，"
            "默认关闭）")
    return p


def normalize_window_config(params=None):
    """共享规范化窗口/门控配置入口（本轮裁定 §三）：同一实际参数驱动
    dynamic、adapter 与 gate。返回 {"coverage_min", "min_samples",
    "window_frames", "step_frames"}；全部经显式校验，非法即拒绝
    （禁止静默截断）。"""
    p = dict(params or {})
    unknown = set(p) - {"coverage_min", "min_samples",
                        "window_frames", "step_frames"}
    if unknown:
        raise ValueError(f"窗口配置含未知配置项：{sorted(unknown)}")
    gp = validate_params({"coverage_min": p.get("coverage_min", 0.8),
                          "min_samples": p.get("min_samples",
                                                DEFAULT_PARAMS["min_samples"]),
                          "min_valid_domains": DEFAULT_PARAMS[
                              "min_valid_domains"],
                          "mech2_candidate_lines": None,
                          "high_density_threshold": None,
                          "candidate_test_labeled": False})
    wf = p.get("window_frames", 300)
    sf = p.get("step_frames", 300)
    return {"coverage_min": gp["coverage_min"],
            "min_samples": gp["min_samples"],
            "window_frames": _strict_positive_int("window_frames", wf),
            "step_frames": _strict_positive_int("step_frames", sf)}


def validate_signoffs(signoffs):
    s = dict(DEFAULT_SIGNOFFS)
    s.update(signoffs or {})
    for k, v in s.items():
        if not isinstance(v, bool):
            raise ValueError(f"会签状态非法：{k}={v!r}（须为布尔）")
    return s
