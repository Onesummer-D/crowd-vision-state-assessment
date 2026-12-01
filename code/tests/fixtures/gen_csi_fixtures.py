# -*- coding: utf-8 -*-
"""一次性生成 M2/M4 fixture（已由仓库内 JSON 取代，保留仅供追溯）。

PR #22 复审整改版：m2-06c 修正（region_purpose 缺失保留适用性并标记
config_not_ready）；M4 门控参数改 mech2_candidate_lines（按域+单位独立
配置）+ high_density_threshold；m4-12 去掉 use_hint（gate 入口直接产出
density_hint）；新增 m4-15（valid 但资格 false）与 m4-16（valid 但配置
未就绪）隔离反例。共 10 个 M2 + 16 个 M4 fixture。
"""
import json
from pathlib import Path

base = Path(__file__).resolve().parent
m2dir = base / "csi_m2_cases"
m4dir = base / "csi_m4_cases"
m2dir.mkdir(parents=True, exist_ok=True)
m4dir.mkdir(parents=True, exist_ok=True)


def w(d, name, obj):
    (d / f"{name}.json").write_text(
        json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


SIGNED = {"D2_exit_relabel": True, "D4_phase_speed_lower": True,
          "D5_phase_read": True}
OPEN_LIVE = {"zone_type": "open", "bottleneck": "false",
             "activity_phase": "live", "mode": "formal",
             "region_purpose": None, "main_directions": None}

# ---------------- M2 ----------------
w(m2dir, "m2-01", {"case_id": "m2-01", "zone": OPEN_LIVE,
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                 "critical": ["D1"],
                 "not_applicable": [{"domain": "D6", "reason": "structure"}],
                 "config_not_ready": []}})

w(m2dir, "m2-02", {"case_id": "m2-02",
    "zone": dict(OPEN_LIVE, zone_type="corridor"),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
                 "critical": ["D1", "D6"],
                 "not_applicable": [],
                 "config_not_ready": [
                     {"domain": "D6", "reason": "main_direction_unconfigured"}]}})

w(m2dir, "m2-03", {"case_id": "m2-03",
    "zone": dict(OPEN_LIVE, activity_phase="exit"),
    "signoffs": dict(SIGNED, D2_exit_relabel=False),
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                 "critical": ["D1"],
                 "not_applicable": [{"domain": "D6", "reason": "structure"}],
                 "config_not_ready": [
                     {"domain": "D2", "reason": "direction_pending_signoff"}]}})

w(m2dir, "m2-04", {"case_id": "m2-04",
    "zone": dict(OPEN_LIVE, activity_phase=None),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                 "critical": ["D1"],
                 "not_applicable": [{"domain": "D6", "reason": "structure"}],
                 "config_not_ready": [
                     {"domain": "D2", "reason": "phase_missing"},
                     {"domain": "D4", "reason": "phase_missing"},
                     {"domain": "D5", "reason": "phase_missing"}]}})

w(m2dir, "m2-05", {"case_id": "m2-05",
    "zone": dict(OPEN_LIVE, activity_phase="rushing"),
    "signoffs": SIGNED,
    "expected": {"config_invalid_contains": "activity_phase"}})

w(m2dir, "m2-06a", {"case_id": "m2-06a",
    "zone": dict(OPEN_LIVE, activity_phase="entry",
                 region_purpose="waiting"),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                 "diagnostic_only": []}})
w(m2dir, "m2-06b", {"case_id": "m2-06b",
    "zone": dict(OPEN_LIVE, activity_phase="entry",
                 region_purpose="circulation"),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D4", "D5"],
                 "diagnostic_only": [
                     {"domain": "D3", "reason": "entry_circulation_diagnostic"},
                     {"domain": "D7", "reason": "entry_circulation_diagnostic"}]}})
# PR #22 复审修正：region_purpose 缺失保留适用性并标记 config_not_ready
w(m2dir, "m2-06c", {"case_id": "m2-06c",
    "zone": dict(OPEN_LIVE, activity_phase="entry",
                 region_purpose=None),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                 "config_not_ready": [
                     {"domain": "D3", "reason": "region_purpose_unconfigured"},
                     {"domain": "D7", "reason": "region_purpose_unconfigured"}]}})

w(m2dir, "m2-07", {"case_id": "m2-07",
    "zone": dict(OPEN_LIVE, bottleneck="unconfirmed"),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                 "critical": ["D1", "D3"],
                 "bottleneck_unconfirmed": True}})

MD = {"vector": [1, 0], "version": "md-v1"}
w(m2dir, "m2-08", {"case_id": "m2-08",
    "zone": dict(OPEN_LIVE, zone_type="corridor",
                 main_directions=MD),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
                 "critical": ["D1", "D6"],
                 "main_direction_effective": {"vector": [1, 0],
                                              "version": "md-v1",
                                              "coordinate_frame": "ground"}}})

# ---------------- M4 ----------------
def st(status, reason=None, value=None, elig=False):
    return {"status": status, "reason": reason, "value": value,
            "scoring_eligible": elig}


def st_d3(status, reason=None, elig=False, n_stag=1.0, growth=0.1):
    """D3 状态：M4 不合成，value 恒 None，原始成分 N_stag/growth_per_s
    分列（PR #22 复审 P0.1）。"""
    s = {"status": status, "reason": reason, "value": None,
         "scoring_eligible": elig}
    if status == "valid":
        s["components"] = {"N_stag": n_stag, "growth_per_s": growth}
    return s


def all_valid(**vals):
    out = {}
    for d in ("D1", "D2", "D3", "D4", "D5", "D6", "D7"):
        if d == "D3":
            out[d] = st_d3("valid", elig=True)
        else:
            out[d] = st("valid", value=vals.get(d, 1.0), elig=True)
    return out


PARAMS = {"coverage_min": 0.8, "min_valid_domains": 4, "min_samples": 5,
          "mech2_candidate_lines": {}, "high_density_threshold": None}
# 合成候选测试显式标注（本轮裁定 §二：未会签异常方向仅允许明确标注的
# 合成候选测试，默认关闭）；m4-15/16 为手工追加 fixture，不在本脚本内
HIGH = dict(high_density_threshold=4.0, candidate_test_labeled=True)

app01 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"], "critical": ["D1"],
         "config_not_ready": []}
V6 = ["D1", "D2", "D3", "D4", "D5", "D7"]
w(m4dir, "m4-01", {"case_id": "m4-01", "applicability": app01,
    "indicator_states": all_valid(D1=0.5), "gating_params": PARAMS,
    "expected": {"output_state": "computable", "n_valid": 6,
                 "valid_set": V6}})

app02 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
         "critical": ["D1", "D3", "D6"], "config_not_ready": []}
s02 = all_valid()
s02["D5"] = st("missing", "insufficient_samples")
w(m4dir, "m4-02", {"case_id": "m4-02", "applicability": app02,
    "indicator_states": s02, "gating_params": PARAMS,
    "expected": {"output_state": "partial", "n_valid": 6,
                 "valid_set": ["D1", "D2", "D3", "D4", "D6", "D7"],
                 "missing": [{"domain": "D5",
                              "reason": "insufficient_samples"}]}})

s03 = all_valid(D1=0.0)
s03["D4"] = st("missing", "insufficient_samples")
s03["D5"] = st("missing", "insufficient_samples")
w(m4dir, "m4-03", {"case_id": "m4-03", "applicability": app01,
    "indicator_states": s03, "gating_params": PARAMS,
    "expected": {"output_state": "partial", "n_valid": 4, "d1_value": 0.0,
                 "valid_set": ["D1", "D2", "D3", "D7"]}})

s04 = all_valid()
s04["D1"] = st("missing", "low_window_coverage")
w(m4dir, "m4-04", {"case_id": "m4-04", "applicability": app01,
    "indicator_states": s04, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
                 "valid_set": ["D2", "D3", "D4", "D5", "D7"],
                 "missing": [{"domain": "D1",
                              "reason": "low_window_coverage"}]}})

s05 = all_valid()
s05["D1"] = st("missing", "calibration_blocked: 会话")
s05["D4"] = st("missing", "calibration_blocked: 会话")
w(m4dir, "m4-05", {"case_id": "m4-05", "applicability": app01,
    "indicator_states": s05, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable", "n_valid": 4,
                 "valid_set": ["D2", "D3", "D5", "D7"]}})

app06 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
         "critical": ["D1", "D6"],
         "config_not_ready": [
             {"domain": "D6", "reason": "main_direction_unconfigured"}]}
s06 = all_valid()
s06["D6"] = st("missing", None)
w(m4dir, "m4-06", {"case_id": "m4-06", "applicability": app06,
    "indicator_states": s06, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
                 "valid_set": V6,
                 "missing": [{"domain": "D6",
                              "reason": "main_direction_unconfigured"}]}})

w(m4dir, "m4-07", {"case_id": "m4-07",
    "applicability": {"applicable": [], "critical": [],
                      "config_invalid": ["activity_phase: 'rushing'"],
                      "config_not_ready": []},
    "indicator_states": all_valid(), "gating_params": PARAMS,
    "expected": {"output_state": "fault",
                 "fault_contains": "activity_phase"}})

w(m4dir, "m4-08", {"case_id": "m4-08",
    "applicability": {"applicable": [], "critical": [],
                      "config_not_ready": []},
    "indicator_states": all_valid(), "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
                 "reason": "empty_applicable_set"}})

s09 = all_valid()
s09["D1"] = st("degraded", "partial_exclusion_lower_bound", 0.0075)
w(m4dir, "m4-09", {"case_id": "m4-09", "applicability": app01,
    "indicator_states": s09, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
                 "valid_set": ["D2", "D3", "D4", "D5", "D7"],
                 "degraded": [{"domain": "D1",
                               "reason": "partial_exclusion_lower_bound"}]}})

s10 = all_valid()
for d in ("D4", "D5", "D7"):
    s10[d] = st("missing", "insufficient_samples")
w(m4dir, "m4-10", {"case_id": "m4-10", "applicability": app01,
    "indicator_states": s10, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable", "n_valid": 3,
                 "valid_set": ["D1", "D2", "D3"],
                 "reason": "insufficient_valid_domains"}})

s11 = all_valid(D1=5.0)
w(m4dir, "m4-11", {"case_id": "m4-11", "applicability": app01,
    "indicator_states": s11, "gating_params": HIGH,
    "expected": {"output_state": "computable", "mech3_fired": True,
                 "valid_set": V6, "csi_null": True}})

app12 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
         "critical": ["D1", "D3"], "config_not_ready": []}
s12 = all_valid(D1=5.0)
s12["D3"] = st_d3("missing", "tracks_insufficient")
# PR #22 复审：正式 gate 入口直接产出 density_hint（不再经 helper）
w(m4dir, "m4-12", {"case_id": "m4-12", "applicability": app12,
    "indicator_states": s12, "gating_params": HIGH,
    "expected": {"output_state": "unavailable", "mech3_fired": True,
                 "density_hint": 5.0, "valid_set":
                     ["D1", "D2", "D4", "D5", "D7"], "csi_null": True}})

s13 = all_valid()
s13["D1"] = st("degraded", "partial_exclusion_lower_bound", 5.0)
w(m4dir, "m4-13", {"case_id": "m4-13", "applicability": app01,
    "indicator_states": s13, "gating_params": HIGH,
    "expected": {"output_state": "unavailable", "mech3_fired": False,
                 "valid_set": ["D2", "D3", "D4", "D5", "D7"]}})

app14 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"], "critical": ["D1"],
         "config_not_ready": [
             {"domain": "D2", "reason": "direction_pending_signoff"}]}
s14 = all_valid()
s14["D2"] = st("missing", None)
w(m4dir, "m4-14", {"case_id": "m4-14", "applicability": app14,
    "indicator_states": s14, "gating_params": PARAMS,
    "expected": {"output_state": "partial", "n_valid": 5,
                 "valid_set": ["D1", "D3", "D4", "D5", "D7"],
                 "missing": [{"domain": "D2",
                              "reason": "direction_pending_signoff"}]}})

# ---- PR #22 复审新增隔离反例（仅改变资格/配置，其余不变）----
# m4-15：D1 valid 且值有限，但 scoring_eligible=false（低覆盖）→ 不入 V，
#         关键域不可评分 → unavailable（与原 missing 用例 m4-04 区分）
s15 = all_valid(D1=0.5)
s15["D1"] = st("valid", "low_window_coverage", 0.5, elig=False)
w(m4dir, "m4-15", {"case_id": "m4-15", "applicability": app01,
    "indicator_states": s15, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
                 "reason": "critical_domain_not_valid",
                 "valid_set": ["D2", "D3", "D4", "D5", "D7"],
                 "missing": [{"domain": "D1",
                              "reason": "low_window_coverage"}]}})

# m4-16：D2 valid 但必要配置未就绪（方向未会签）→ 不入 V，非关键 → partial
s16 = all_valid()
w(m4dir, "m4-16", {"case_id": "m4-16", "applicability": app14,
    "indicator_states": s16, "gating_params": PARAMS,
    "expected": {"output_state": "partial",
                 "valid_set": ["D1", "D3", "D4", "D5", "D7"],
                 "missing": [{"domain": "D2",
                              "reason": "direction_pending_signoff"}]}})

print("m2:", sorted(p.name for p in m2dir.glob("*.json")))
print("m4:", sorted(p.name for p in m4dir.glob("*.json")))
