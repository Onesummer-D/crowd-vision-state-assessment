# W2 七端点请求/响应证据（合成数据 synthetic/debug）

## 1. GET /health
```json
{"status": "ok", "data_dir_ok": true, "sessions": 2, "zones": 4, "windows": 43, "corrupted_files": 0, "conflicted_windows": 1, "superseded_files": 2, "active": 0, "ttl_sec": 300.0, "max_count": 64, "max_bytes": 33554432, "uptime_s": 4.014}
```

## 2. GET /sessions（含 scope 配置身份）
```json
{"status": "ok", "sessions": [{"session_id": "S1", "label": "合成会话 S1（W2 服务联调）", "recorded_at": "2026-12-18T10:00:00+08:00", "note": "两区域 × 12 窗口：真实零值/四态/degraded/明细未知/revision 更新/冲突对（synthetic/debug）", "time_basis": "video_relative", "run_mode": "replay", "scopes": [{"scope_id": "sc-e18ddb0f68574ed1", "config_version": "csi-candidate-0.1", "window_config": {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": 30.0}}, {"scope_id": "sc-76206603ad7b7de0", "config_version": "csi-candidate-0.2", "window_config": {"window_frames": 240, "step_frames": 240, "min_samples": 160, "coverage_min": 0.8, "fps": 30.0}}]}, {"session_id": "S2", "label": "合成会话 S2（走廊 + 开放区）", "recorded_at": "2026-12-18T11:00:00+08:00", "note": "corridor 区域含 D6；8 窗口（synthetic/debug）", "time_basis": "video_relative", "run_mode": "replay", "scopes": [{"scope_id": "sc-e18ddb0f68574ed1", "config_version": "csi-candidate-0.1", "window_config": {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": 30.0}}]}]}

```

## 3. GET /zones?session_id=S1&scope=sc-e18ddb0f68574ed1
```json
{"status": "ok", "identity": {"session_id": "S1", "scope": "sc-e18ddb0f68574ed1"}, "zones": ["A", "B"]}
```

## 4. GET /result/latest?session_id=S1&zone_id=A&scope=sc-e18ddb0f68574ed1（ok 窗口，截断展示）
```json
{"schema_version": "0.3", "contract_version": "1.2", "config_version": "csi-candidate-0.1", "rules_config_version": "csi-rules-v3.1", "window_config": {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": 30.0}, "scope_id": "sc-e18ddb0f68574ed1", "candidate": true, "data_origin": "synthetic", "run_mode": "replay", "purpose": "candidate", "formal_scoring_permitted": false, "status": "ok", "zone_id": "A", "session_id": "S1", "window_id": {"index": 11, "revision": 1, "frame_start": 3300, "frame_end": 3599, "start_ts": 110.0, "end_ts": 119.966667, "last_valid_frame": 3599, "last_valid_ts": 119.966667}, "time_basis": "video_relative", "generated_at": 1766000166, "csi": null, "csi_null_reason": "formal_scoring_pending_signoff", "level": null, "human_review": {"evidence_checked": false, "recommended": false, "note": "无可靠异常证据：不得因候选分数自行产生人工核查提示"}, "device_fault": null, "counts": {"headcount": 9, "area_m2": 120.0, "frames_valid": 291, "frames_total": 300, "peak_density": 0.075}, "metrics": [{"dim": "D1", "name": "peak_density", "source": "dets", "raw": {"peak_per_m2": 1.85, "mean_per_m2": 1.42, "unit": "person/m2"}, "inmv": 91.666667, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true, "normalization": {"L": 0.2, "U": 2.0, "saturated": false, "basis": "candidate_P10_P90"}}, {"dim": "D3", "name": "stagnation", "source": "tracks", "raw": {"N_stag": 7, "growth_per_s": 0.0132, "unit": "person|person/s"}, "inmv": 34.0, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true, "components": [{"component": "N_stag", "raw": 7, "bounds": [0, 20], "component_score": 0.35, "scale": "0-1"}, {"component": "growth_per_s", "raw": 0.0132, "bounds": [0, 0.04], "component_score": 0.33, "scale": "0-1", "growth_basis": "ok"}]}, "…"], "diagnostics": [{"dim": "D8", "name": "trend", "state": "diagnostic_only", "raw": {"slope_per_min": 0.4, "unit": "person/min"}, "note": "D8 恒诊断域，不入 A/V/V_score，不参与任何聚合"}], "domain_sets": {"A": ["D1", "D2", "D3", "D4", "D5", "D7"], "V": ["D1", "D3", "D4"], "V_score": ["D1", "D3", "D4"]}, "coverage": {"valid_over_applicable": "3/6", "scoring_over_valid": "3/3", "min_valid_domains": 4}, "raw_gate_state": "partial", "final_qualification": "candidate_met", "quality": {"usable": true, "valid_frame_coverage": 0.97, "det_coverage": "N/A", "track_obs_to_det_ratio": 0.802, "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall", "calibration": {"valid": true, "source": "synthetic", "version": "syn-calib-0.1", "reason": null}}}

```

## 5. GET /result/window?...index=5（degraded，示例 C 同型）
```json
{"status": "not_evaluable", "final_qualification": "candidate_not_met", "not_evaluable_reason": {"layer": "eligibility", "detail": "candidate_min_valid_domains_not_met: |V_score|=3 < min_valid_domains=4; critical D1 degraded (local_eligible only)"}, "counts": {"headcount": 11, "area_m2": 120.0, "frames_valid": 264, "frames_total": 300, "peak_density": 1.85}, "quality": {"usable": true, "valid_frame_coverage": 0.88, "det_coverage": "N/A", "track_obs_to_det_ratio": 0.79, "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall", "calibration": {"valid": true, "source": "synthetic", "version": "syn-calib-0.1", "reason": "partial_exclusion_degraded"}, "degraded_dims": ["D1"]}}

```

## 6. GET /series?...metric=headcount（首请求发快照 token，截断展示）
```json
{"status": "ok", "identity": {"session_id": "S1", "zone_id": "A", "scope": "sc-e18ddb0f68574ed1", "metric": "headcount", "from": null, "to": null}, "snapshot": "0179052b22b7469b3053501e955f23b6", "metric_origin": "synthetic_extension", "total": 12, "offset": 0, "limit": 100, "points": [{"index": 11, "revision": 1, "start_ts": 110.0, "end_ts": 119.966667, "generated_at": 1766000166, "status": "ok", "value": 9, "headcount": 9, "peak_density": 0.075}, {"index": 10, "revision": 1, "start_ts": 100.0, "end_ts": 109.966667, "generated_at": 1766000151, "status": "ok", "value": 8, "headcount": 8, "peak_density": 0.0667}, {"index": 9, "revision": 1, "start_ts": 90.0, "end_ts": 99.966667, "generated_at": 1766000136, "status": "ok", "value": 12, "headcount": 12, "peak_density": 0.1}, "… 共12点"]}

```

## 7. GET /quality/latest?session_id=S2&zone_id=A&scope=sc-e18ddb0f68574ed1
```json
{"status": "ok", "identity": {"session_id": "S2", "zone_id": "A", "scope": "sc-e18ddb0f68574ed1"}, "quality": {"usable": true, "valid_frame_coverage": 0.97, "det_coverage": "N/A", "track_obs_to_det_ratio": 0.802, "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall", "calibration": {"valid": true, "source": "synthetic", "version": "syn-calib-0.1", "reason": null}}, "window_id": {"index": 7, "revision": 1, "frame_start": 2100, "frame_end": 2399, "start_ts": 70.0, "end_ts": 79.966667, "last_valid_frame": 2399, "last_valid_ts": 79.966667}}

```

## 错误合同示例
缺参 400：
```json
{"status": "fault", "detail": "缺少必填参数 session_id", "at": 1797612616.741045}
```
冲突窗口 500（S1/B index=10 同 revision 异内容）：
```json
{"status": "fault", "detail": "窗口结果冲突：同 revision 不同内容", "at": 1797612616.8510618} [HTTP 500]
```
