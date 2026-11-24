# -*- coding: utf-8 -*-
"""手算用例校验器：运行 zone_metrics.py 对合成用例，与 expected.json 逐位比对。

支持 v0.1 语义（2026-11-24 整改）：
- 用例目录可含 frame_status.csv（每帧 valid/missing/invalid），缺失帧占用为 None
- 区域汇总除 enter/exit/max/mean/peak_density 外，可校验 frames_valid/frames_missing/frames_invalid
- 轨迹汇总为驻留段级（含段起止帧）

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


def run_case(case_dir):
    tracks = zone_metrics.load_tracks(case_dir / "tracks.csv")
    zones = zone_metrics.load_zones(case_dir / "zones.json")
    status_path = case_dir / "frame_status.csv"
    frame_status = zone_metrics.load_frame_status(status_path if status_path.exists() else None)
    frame_rows, track_rows, summary_rows, zone_names = zone_metrics.compute(
        tracks, zones, FPS, frame_status=frame_status)
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))

    errs = []
    # 1) 逐帧占用（missing/invalid 帧为 None）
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

    # 2) 区域汇总（只校验 expected 中给出的键）
    exp_sum = exp["zone_summary"]
    for name, ent, exi, mx, mean, dens, area, nv, nm, niv in summary_rows:
        e = exp_sum[name]
        got = {"enter": ent, "exit": exi, "max": mx, "mean": mean, "peak_density": dens,
               "frames_valid": nv, "frames_missing": nm, "frames_invalid": niv}
        for k_, v in got.items():
            if k_ in e and abs(v - e[k_]) > 1e-9:
                errs.append(f"区域汇总 {name}.{k_}: 期望{e[k_]} 实际{v}")

    # 3) 轨迹驻留段汇总（顺序无关）
    exp_tracks = sorted((d["track_id"], d["zone"], d["frames_in_zone"], d["dwell_s"],
                         d["entered"], d["exited"]) for d in exp["zone_track_summary"])
    got_tracks = sorted((int(r[0]), r[1], int(r[2]), float(r[3]), int(r[4]), int(r[5]))
                        for r in track_rows)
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
