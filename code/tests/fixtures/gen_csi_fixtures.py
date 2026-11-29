# -*- coding: utf-8 -*-
"""一次性生成 M2/M4 fixture（已由仓库内 JSON 取代，保留仅供追溯）。"""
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
w(m2dir, "m2-06c", {"case_id": "m2-06c",
    "zone": dict(OPEN_LIVE, activity_phase="entry",
                 region_purpose=None),
    "signoffs": SIGNED,
    "expected": {"applicable": ["D1", "D2", "D4", "D5"],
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
                                              "version": "md-v1"}}})

# ---------------- M4 ----------------
def st(status, reason=None, value=None, elig=False):
    return {"status": status, "reason": reason, "value": value,
            "scoring_eligible": elig}


def all_valid(**vals):
    return {d: st("valid", value=vals.get(d, 1.0), elig=True)
            for d in ("D1", "D2", "D3", "D4", "D5", "D6", "D7")}


PARAMS = {"coverage_min": 0.8, "min_valid_domains": 4, "min_samples": 5,
          "extreme_low": None, "extreme_high": None,
          "high_density_threshold": None}
HIGH = dict(PARAMS, high_density_threshold=4.0)

app01 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"], "critical": ["D1"],
         "config_not_ready": []}
w(m4dir, "m4-01", {"case_id": "m4-01", "applicability": app01,
    "indicator_states": all_valid(D1=0.5), "gating_params": PARAMS,
    "expected": {"output_state": "computable", "n_valid": 6}})

app02 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
         "critical": ["D1", "D3", "D6"], "config_not_ready": []}
s02 = all_valid()
s02["D5"] = st("missing", "insufficient_samples")
w(m4dir, "m4-02", {"case_id": "m4-02", "applicability": app02,
    "indicator_states": s02, "gating_params": PARAMS,
    "expected": {"output_state": "partial", "n_valid": 6,
                 "missing": [{"domain": "D5",
                              "reason": "insufficient_samples"}]}})

s03 = all_valid(D1=0.0)
s03["D4"] = st("missing", "insufficient_samples")
s03["D5"] = st("missing", "insufficient_samples")
w(m4dir, "m4-03", {"case_id": "m4-03", "applicability": app01,
    "indicator_states": s03, "gating_params": PARAMS,
    "expected": {"output_state": "partial", "n_valid": 4, "d1_value": 0.0}})

s04 = all_valid()
s04["D1"] = st("missing", "low_window_coverage")
w(m4dir, "m4-04", {"case_id": "m4-04", "applicability": app01,
    "indicator_states": s04, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
                 "missing": [{"domain": "D1",
                              "reason": "low_window_coverage"}]}})

s05 = all_valid()
s05["D1"] = st("missing", "calibration_blocked: 会话")
s05["D4"] = st("missing", "calibration_blocked: 会话")
w(m4dir, "m4-05", {"case_id": "m4-05", "applicability": app01,
    "indicator_states": s05, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable", "n_valid": 4}})

app06 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
         "critical": ["D1", "D6"],
         "config_not_ready": [
             {"domain": "D6", "reason": "main_direction_unconfigured"}]}
s06 = all_valid()
s06["D6"] = st("missing", None)
w(m4dir, "m4-06", {"case_id": "m4-06", "applicability": app06,
    "indicator_states": s06, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable",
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
                 "degraded": [{"domain": "D1",
                               "reason": "partial_exclusion_lower_bound"}]}})

s10 = all_valid()
for d in ("D4", "D5", "D7"):
    s10[d] = st("missing", "insufficient_samples")
w(m4dir, "m4-10", {"case_id": "m4-10", "applicability": app01,
    "indicator_states": s10, "gating_params": PARAMS,
    "expected": {"output_state": "unavailable", "n_valid": 3,
                 "reason": "insufficient_valid_domains"}})

s11 = all_valid(D1=5.0)
w(m4dir, "m4-11", {"case_id": "m4-11", "applicability": app01,
    "indicator_states": s11, "gating_params": HIGH,
    "expected": {"output_state": "computable",
                 "mech3_fired": True, "csi_null": True}})

app12 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
         "critical": ["D1", "D3"], "config_not_ready": []}
s12 = all_valid(D1=5.0)
s12["D3"] = st("missing", "tracks_insufficient")
w(m4dir, "m4-12", {"case_id": "m4-12", "applicability": app12,
    "indicator_states": s12, "gating_params": HIGH, "use_hint": True,
    "expected": {"output_state": "unavailable", "mech3_fired": True,
                 "density_hint": 5.0, "csi_null": True}})

s13 = all_valid()
s13["D1"] = st("degraded", "partial_exclusion_lower_bound", 5.0)
w(m4dir, "m4-13", {"case_id": "m4-13", "applicability": app01,
    "indicator_states": s13, "gating_params": HIGH,
    "expected": {"output_state": "unavailable", "mech3_fired": False}})

app14 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"], "critical": ["D1"],
         "config_not_ready": [
             {"domain": "D2", "reason": "direction_pending_signoff"}]}
s14 = all_valid()
s14["D2"] = st("missing", None)
w(m4dir, "m4-14", {"case_id": "m4-14", "applicability": app14,
    "indicator_states": s14, "gating_params": PARAMS,
    "expected": {"output_state": "partial", "n_valid": 5,
                 "missing": [{"domain": "D2",
                              "reason": "direction_pending_signoff"}]}})

print("m2:", sorted(p.name for p in m2dir.glob("*.json")))
print("m4:", sorted(p.name for p in m4dir.glob("*.json")))
