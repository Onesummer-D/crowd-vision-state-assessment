# -*- coding: utf-8 -*-
"""RQ3 生产端轨迹输出契约合成自检（统筹复审：PR #11 格式测试有效部分迁移，
契约 v1.2，扁平消费端布局）。

覆盖：
1. admit_track_row 行准入：-1 哨兵 / 0 保留值 / 退化框 / 同帧重复 / 正常行；
2. 契约格式校验器对合规合成产物的正向校验（0 ERROR）；
3. 契约格式校验器对违规产物（旧 ts 列名、-1 行、绑定列不一致、非法坐标系、
   非法 frame_status、count_curve 数量比不一致）全部检出（>0 ERROR）；
4. 生产端列布局与契约 §二 一致（tracks 必需列 + dets timestamp_s +
   count_curve track_det_count_ratio；无 quality_status）。

运行（仓库根目录，aug-tests 环境：numpy + opencv-headless）：
    python code/tests/test_rq3_track_contract_format.py
"""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from rq3_video_eval import (  # noqa: E402
    COORD_SYSTEM, TS_DIGITS, admit_track_row,
)

PASS = []
FAIL = []


def check(name, fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        FAIL.append(f"{name}: {type(e).__name__}: {e}")
        print(f"[FAIL] {name}: {e}")
    else:
        PASS.append(name)
        print(f"[PASS] {name}")


# ---------- 1. 行准入 ----------
def test_admit_track_row():
    seen = set()
    assert admit_track_row(-1, 0, 10, 10, 20, 20, seen) == "unassigned_id"
    assert admit_track_row(0, 0, 10, 10, 20, 20, seen) == "reserved_id"
    assert admit_track_row(1, 0, 20, 10, 10, 20, seen) == "degenerate_box"  # x2<x1
    assert admit_track_row(1, 0, 10, 20, 20, 10, seen) == "degenerate_box"  # y2<y1
    assert admit_track_row(1, 0, float("nan"), 10, 20, 20, seen) == "degenerate_box"
    assert admit_track_row(1, 0, 10, 10, 20, 20, seen) == "ok"
    seen.add((1, 0))
    assert admit_track_row(1, 0, 11, 10, 21, 20, seen) == "duplicate_track_frame"
    assert admit_track_row(1, 1, 11, 10, 21, 20, seen) == "ok"
    assert admit_track_row(2, 1, 30, 10, 40, 20, seen) == "ok"  # 同帧不同 id 放行


# ---------- 合成产物构造 ----------
BIND_NO_CAM = ["image_width", "image_height", "coordinate_system"]


def make_outdir(root: Path, tracks_header, tracks_rows, frame_status=None,
                summary_extra=None) -> Path:
    (root / "e4a").mkdir(parents=True, exist_ok=True)
    with open(root / "e4a" / "tracks.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(tracks_header)
        w.writerows(tracks_rows)
    with open(root / "e4a" / "dets.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"])
        w.writerow([0, 100.0, 200.0, 150.0, 300.0, 0.9, 0.0])
    with open(root / "e4a" / "count_curve.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "timestamp_s", "n_dets", "n_tracked",
                    "n_unassigned", "track_det_count_ratio"])
        w.writerow([0, 0.0, 2, 1, 1, 0.5])
    summary = {"fps": 30.00738186164609, "n_frames": 3, "video": "synthetic.mp4",
               "fps_source": "video_metadata"}
    if summary_extra:
        summary.update(summary_extra)
    (root / "e4a" / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    if frame_status is not None:
        with open(root / "frame_status.csv", "w", newline="",
                  encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame_id", "status"])
            w.writerows(frame_status)
    return root


def run_checker(outdir: Path):
    r = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "rq3_track_contract_check.py"),
         str(outdir)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


HEADER_OK = ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
             "conf"] + BIND_NO_CAM
ROWS_OK = [
    [0, 0.0, 1, 100.0, 200.0, 150.0, 300.0, 0.9, 3840, 2160, COORD_SYSTEM],
    [1, 0.033325, 1, 102.0, 200.0, 152.0, 300.0, 0.91, 3840, 2160, COORD_SYSTEM],
    [1, 0.033325, 2, 500.0, 200.0, 560.0, 300.0, 0.7, 3840, 2160, COORD_SYSTEM],
    [2, 0.06665, 1, 104.0, 200.0, 154.0, 300.0, 0.88, 3840, 2160, COORD_SYSTEM],
]


def test_compliant_output_passes():
    d = make_outdir(Path(tempfile.mkdtemp()), HEADER_OK, ROWS_OK,
                    frame_status=[(0, "valid"), (1, "valid"), (2, "valid")])
    code, out = run_checker(d)
    assert code == 0, f"合规产物未通过:\n{out}"


def test_binding_with_camera_id_passes():
    header = ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
              "conf", "camera_id"] + BIND_NO_CAM
    rows = [r[:8] + ["cam_x"] + r[8:] for r in ROWS_OK]
    d = make_outdir(Path(tempfile.mkdtemp()), header, rows)
    code, out = run_checker(d)
    assert code == 0, f"含 camera_id 绑定形态未通过:\n{out}"


def _expect_errors(name, header, rows, frame_status=None, needle=""):
    d = make_outdir(Path(tempfile.mkdtemp()), header, rows, frame_status)
    code, out = run_checker(d)
    assert code != 0, f"{name}: 违规产物竟通过"
    if needle:
        assert needle in out, f"{name}: 未检出期望错误 [{needle}]:\n{out}"


def test_legacy_ts_column_rejected():
    header = ["frame_id", "ts", "track_id", "x1", "y1", "x2", "y2", "conf"] \
        + BIND_NO_CAM
    _expect_errors("旧 ts 列名", header, ROWS_OK, needle="ts")


def test_quality_status_column_rejected():
    header = HEADER_OK + ["quality_status"]
    rows = [r + ["ok"] for r in ROWS_OK]
    _expect_errors("quality_status 占位", header, rows, needle="quality_status")


def test_negative_and_zero_track_id_rejected():
    rows = [list(r) for r in ROWS_OK]
    rows[0][2] = -1
    _expect_errors("-1 哨兵", HEADER_OK, rows, needle="-1")
    rows = [list(r) for r in ROWS_OK]
    rows[0][2] = 0
    _expect_errors("保留值 0", HEADER_OK, rows, needle="0（契约保留值")


def test_binding_inconsistency_rejected():
    rows = [list(r) for r in ROWS_OK]
    rows[2][8] = 1920  # image_width 中途变化
    _expect_errors("绑定列不一致", HEADER_OK, rows, needle="image_width")


def test_illegal_coordinate_system_rejected():
    rows = [list(r) for r in ROWS_OK]
    for r in rows:
        r[10] = "pixel_xy"
    _expect_errors("非法坐标系", HEADER_OK, rows,
                   needle="coordinate_system")


def test_illegal_frame_status_rejected():
    d = make_outdir(Path(tempfile.mkdtemp()), HEADER_OK, ROWS_OK,
                    frame_status=[(0, "valid"), (1, "corrupt"), (2, "valid")])
    code, out = run_checker(d)
    assert code != 0 and "corrupt" in out, f"非法 frame_status 未检出:\n{out}"


def test_degenerate_box_rejected():
    rows = [list(r) for r in ROWS_OK]
    rows[0][3] = 200.0   # x1 == x2 边界
    rows[0][5] = 200.0
    _expect_errors("退化框", HEADER_OK, rows, needle="退化框")


def test_curve_ratio_mismatch_rejected():
    d = make_outdir(Path(tempfile.mkdtemp()), HEADER_OK, ROWS_OK)

    def _bad_ratio(path: Path):
        rows = list(csv.reader(open(path / "e4a" / "count_curve.csv",
                                    encoding="utf-8")))
        rows[1][5] = "0.9"  # 记录 0.9 != 重算 0.5
        with open(path / "e4a" / "count_curve.csv", "w", newline="",
                  encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
    _bad_ratio(d)
    code, out = run_checker(d)
    assert code != 0 and "数量比" in out, f"数量比不一致未检出:\n{out}"


def test_production_header_layout():
    """生产端列布局与契约 §二 一致：tracks 必需列顺序 + dets timestamp_s +
    count_curve track_det_count_ratio；轨迹层无 quality_status。"""
    from rq3_video_eval import CURVE_HEADER
    assert COORD_SYSTEM == "image_px_top_left_y_down"
    assert TS_DIGITS >= 6
    assert CURVE_HEADER[-1] == "track_det_count_ratio"
    import inspect
    import rq3_video_eval as m
    src = inspect.getsource(m)
    assert 'wt.writerow(["frame_id", "timestamp_s", "track_id",' in src
    assert 'wd.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf",\n                     "timestamp_s"])' in src \
        or '"timestamp_s"' in src.split('wd = csv.writer(fd)')[1].split('wt = ')[0]
    body = src.split('wt = csv.writer(ft)')[1].split('cap.release()')[0]
    assert "quality_status" not in body


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for t in tests:
        check(t.__name__, t)
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
