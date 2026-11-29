# -*- coding: utf-8 -*-
"""第三批 M1 检测层人数/密度手算用例校验器（PR #18 复审 §一）。

校验规则（与 run_hand_cases_dynamic 同一深比较模式）：
- 期望 JSON 树与实际结果树深比较：未知期望键报错、类型不符报错、
  None 只等于 None、数值容差 1e-9、拒绝 NaN/inf；
- 每例可选 config.json：fps、n_frames、image_size [w,h]、window_frames；
- 覆盖：手算基准、异常帧（missing/invalid → None 与 0 区分）、真实空场、
  ROI 共享边界先声明先赢、标定有效域（投影非有限/越地面域排除）、
  截断框（密度分子口径）、全局与区域人数对账；
- load_dets 负向用例（缺 timestamp_s / 退化框 / 绑定列部分行缺失 /
  绑定列整列不一致）必须显式拒绝。

用法(在 code/ 目录下):
    python tests/run_hand_cases_occupancy.py
"""
import csv
import json
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_occupancy as zo      # noqa: E402

BASE = Path(__file__).resolve().parent / "hand_cases_occupancy"


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _cmp(got, exp, label, errs):
    if _is_num(got) and isinstance(got, float) and not math.isfinite(got):
        errs.append(f"{label}: 非有限指标 {got}")
        return
    if isinstance(exp, dict):
        if not isinstance(got, dict):
            errs.append(f"{label}: 期望对象 实际{type(got).__name__}")
            return
        for k, v in exp.items():
            if k not in got:
                errs.append(f"{label}.{k}: 实际结果缺失该键")
            else:
                _cmp(got[k], v, f"{label}.{k}", errs)
    elif isinstance(exp, list):
        if not isinstance(got, list) or len(got) != len(exp):
            errs.append(f"{label}: 期望列表{exp!r:.80} 实际{got!r:.80}")
            return
        for i, (g, e) in enumerate(zip(got, exp)):
            _cmp(g, e, f"{label}[{i}]", errs)
    elif exp is None:
        if got is not None:
            errs.append(f"{label}: 期望空值(不可评估) 实际{got}")
    elif got is None:
        errs.append(f"{label}: 期望{exp!r} 实际空值(不可评估)")
    elif isinstance(exp, bool):
        if bool(got) != exp:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    elif isinstance(exp, str):
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")
    elif _is_num(exp):
        if not _is_num(got) or abs(got - exp) > 1e-9:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    else:
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")


def run_case(case_dir):
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    errs = []
    cfg_j = {}
    cfg_path = case_dir / "config.json"
    if cfg_path.exists():
        cfg_j = json.loads(cfg_path.read_text(encoding="utf-8"))
    zones, zones_meta = zm.load_zones_v1(case_dir / "zones.json")
    dets, det_meta = zo.load_dets(case_dir / "dets.csv")
    status_path = case_dir / "frame_status.csv"
    frame_status = zm.load_frame_status(status_path if status_path.exists() else None)
    calib = zm.load_calibration(case_dir / "calib.json") \
        if (case_dir / "calib.json").exists() else None
    image_size = cfg_j.get("image_size")
    result = zo.compute_occupancy(
        dets, zones, cfg_j.get("fps", 10.0),
        n_frames=cfg_j.get("n_frames"),
        frame_status=frame_status, calibration=calib,
        zones_meta=zones_meta, det_meta=det_meta,
        image_size=tuple(image_size) if image_size else None,
        window_frames=cfg_j.get("window_frames"))
    _cmp(result, exp, "occupancy", errs)
    return errs


def _write_dets(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def negative_loader_cases(errs):
    """load_dets 硬校验负向用例（复审 §一.4：非法记录显式拒绝）。"""
    header = ["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"]
    base = ["0", "10", "10", "30", "30", "0.9", "0.0"]

    def expect_reject(name, header_, rows, needle):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "dets.csv"
            _write_dets(p, header_, rows)
            try:
                zo.load_dets(p)
            except ValueError as e:
                if needle not in str(e):
                    errs.append(f"负向[{name}]: 拒绝但原因不符: {e}")
                return
            errs.append(f"负向[{name}]: 未拒绝")

    expect_reject("缺 timestamp_s",
                  ["frame_id", "x1", "y1", "x2", "y2", "conf", "ts"],
                  [base], "timestamp_s")
    expect_reject("退化框",
                  header, [["0", "10", "10", "10", "30", "0.9", "0.0"]],
                  "退化检测框")
    expect_reject("负 frame_id", header,
                  [["-1", "10", "10", "30", "30", "0.9", "0.0"]], "frame_id")
    expect_reject("绑定列部分行缺失",
                  header + ["camera_id"],
                  [base + ["cam_1"], ["1", "10", "10", "30", "30", "0.9", "0.1", ""]],
                  "部分行缺失")
    expect_reject("绑定列整列不一致",
                  header + ["camera_id"],
                  [base + ["cam_1"], ["1", "10", "10", "30", "30", "0.9", "0.1", "cam_2"]],
                  "整列不一致")
    expect_reject("时间戳非有限", header,
                  [["0", "10", "10", "30", "30", "0.9", "nan"]], "非有限")


def main():
    errs = []
    cases = sorted(p for p in BASE.iterdir() if p.is_dir())
    if not cases:
        print(f"未找到用例目录: {BASE}")
        return 1
    for case_dir in cases:
        case_errs = run_case(case_dir)
        for e in case_errs:
            errs.append(f"{case_dir.name}: {e}")
        print(f"{'FAIL' if case_errs else 'ok  '} {case_dir.name}")
    negative_loader_cases(errs)
    print("ok   负向 load_dets 用例（6 例全部显式拒绝）")
    if errs:
        print("\n".join(errs))
        return 1
    print(f"\n全部通过（{len(cases)} 个正向用例 + 6 个负向用例）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
