# -*- coding: utf-8 -*-
"""手算用例校验器：运行 zone_metrics.py 对合成用例，与 expected.json 逐位比对。

支持 v0.2 语义（2026-11-25 三个边界缺陷修复）：
- 用例目录可含 frame_status.csv（每帧 valid/missing/invalid），缺失帧占用为 None；
  missing/invalid 帧上的轨迹观测被整体剔除，不参与事件/停留
- 区域汇总除 enter/exit 外，max/mean/peak_density 在校验时区分
  "数值 0（真实零值）"与 "None（不可评估）"，二者绝不相等
- 轨迹汇总为驻留段级，精确校验段起止帧 seg_start_frame/seg_end_frame
- 全窗口无有效帧（frames_valid=0）时，max/mean/peak_density 必须为空值

用法(在 code/ 目录下):
    .venv/Scripts/python tests/run_hand_cases.py
全部通过打印 ALL PASS；任一不符列出差异并退出码 1。
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics  # noqa: E402

BASE = Path(__file__).resolve().parent / "hand_cases"
FPS = 10.0


def _cmp_num(got, exp, label, errs):
    """数值/空值比对：None 只等于 None，数值 0 不等于 None（真实零值 vs 不可评估）。"""
    if exp is None:
        if got is not None:
            errs.append(f"{label}: 期望空值(不可评估) 实际{got}")
    elif got is None:
        errs.append(f"{label}: 期望{exp} 实际空值(不可评估)")
    elif abs(got - exp) > 1e-9:
        errs.append(f"{label}: 期望{exp} 实际{got}")


def run_case(case_dir):
    tracks = zone_metrics.load_tracks(case_dir / "tracks.csv")
    zones = zone_metrics.load_zones(case_dir / "zones.json")
    status_path = case_dir / "frame_status.csv"
    frame_status = zone_metrics.load_frame_status(status_path if status_path.exists() else None)
    frame_rows, track_rows, summary_rows, zone_names = zone_metrics.compute(
        tracks, zones, FPS, frame_status=frame_status)
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))

    errs = []
    # 1) 逐帧占用（missing/invalid 帧及不可评估结果为 None）
    exp_occ = exp["zone_frame_occupancy"]
    got_occ = {z: [] for z in zone_names}
    for row in frame_rows:
        for j, z in enumerate(zone_names):
            got_occ[z].append(row[1 + j])
    for z in zone_names:
        if got_occ[z] != exp_occ[z]:
            errs.append(f"帧占用 {z}: 期望{exp_occ[z]} 实际{got_occ[z]}")
    exp_frames = list(range(len(frame_rows)))
    if [r[0] for r in frame_rows] != exp_frames:
        errs.append(f"帧号不连续: {[r[0] for r in frame_rows]}")

    # 2) 区域汇总（只校验 expected 中给出的键；区分 0 与 None）
    exp_sum = exp["zone_summary"]
    for name, ent, exi, mx, mean, dens, area, nv, nm, niv in summary_rows:
        e = exp_sum[name]
        got = {"enter": ent, "exit": exi, "max": mx, "mean": mean, "peak_density": dens,
               "frames_valid": nv, "frames_missing": nm, "frames_invalid": niv}
        for k_, v in got.items():
            if k_ in e:
                _cmp_num(v, e[k_], f"区域汇总 {name}.{k_}", errs)

    # 3) 轨迹驻留段汇总（顺序无关，含段起止帧精确校验）
    exp_tracks = sorted((d["track_id"], d["zone"], d["frames_in_zone"], d["dwell_s"],
                         d["entered"], d["exited"], d["seg_start_frame"], d["seg_end_frame"])
                        for d in exp["zone_track_summary"])
    got_tracks = sorted((int(r[0]), r[1], int(r[2]), float(r[3]), int(r[4]), int(r[5]),
                         int(r[6]), int(r[7])) for r in track_rows)
    if got_tracks != exp_tracks:
        errs.append(f"轨迹汇总不一致:\n  期望{exp_tracks}\n  实际{got_tracks}")
    return errs


def main():
    failures = 0
    for case in sorted(BASE.iterdir()):
        if not case.is_dir():
            continue
        errs = run_case(case)
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] {case.name}")
        for e in errs:
            print("   ", e)
        failures += bool(errs)
    print("ALL PASS" if not failures else f"{failures} case(s) FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
