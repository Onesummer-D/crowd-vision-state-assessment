# -*- coding: utf-8 -*-
"""RQ3 生产端轨迹输出契约合成自检 v1.3（PR #16 二轮复审 P0 整改）。

覆盖：
1. admit_track_row 行准入：-1 哨兵 / 0 保留值 / 退化框 / 同帧重复 / 正常行；
2. 契约格式校验器 v1.3 对**完全一致**合成产物的正向校验（含有效空场帧）；
3. 合法异常帧语义（P0）：missing/invalid 帧 count_curve 计数为空值、
   dets/tracks 无残留行 → 必须通过（旧版校验器 int("") 会误杀）；
4. 跨文件对账（P0）：dets/tracks 行属于 valid 帧且在范围内、逐帧行数
   与 count_curve 一致、三文件时间戳 == frame_id/fps、绑定列与 summary
   一致——每类注入缺陷都必须检出；
5. 双模式（P0）：正式模式缺必需文件硬失败；--legacy-compat 仅 WARN；
6. 生产端列布局与契约 §二 一致（tracks 必需列 + dets timestamp_s +
   count_curve track_det_count_ratio；无 quality_status）。

运行（仓库根目录，numpy + opencv-headless 环境）：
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

FPS = 30.00738186164609
BIND_NO_CAM = ["image_width", "image_height", "coordinate_system"]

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


# ---------- 合成产物构造（全一致世界）----------
HEADER_OK = ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
             "conf"] + BIND_NO_CAM


def _ts(fid: int) -> float:
    return fid / FPS


def build_world(spec):
    """spec: [(frame_id, status, n_dets, n_tracks)] → 全一致文件内容。

    轨迹 id 从 1 起按出现顺序分配；坐标/conf 全部有限合法。
    """
    det_rows, trk_rows, curve_rows, status_rows = [], [], [], []
    next_tid = 0
    for fid, st, nd, nt in spec:
        status_rows.append([fid, st])
        if st != "valid":
            # 失败帧：count_curve 计数与数量比为空值，dets/tracks 无行
            curve_rows.append([fid, _ts(fid), "", "", "", ""])
            continue
        for k in range(nd):
            det_rows.append([fid, 100.0 + 10 * k, 200.0, 180.0 + 10 * k,
                             400.0, 0.9, _ts(fid)])
        for k in range(nt):
            next_tid += 1
            trk_rows.append([fid, _ts(fid), next_tid, 100.0 + fid, 200.0,
                             180.0 + fid, 400.0, 0.85, 3840, 2160,
                             COORD_SYSTEM])
        nu = nd - nt
        curve_rows.append([fid, _ts(fid), nd, nt, nu,
                           round(nt / nd, 4) if nd else ""])
    n_dets, n_trk = len(det_rows), len(trk_rows)
    summary = {"fps": FPS, "n_frames": len(spec), "video": "synthetic.mp4",
               "fps_source": "video_metadata",
               "timestamp_basis": "frame_index_over_fps",
               "camera_binding": "unbound", "camera_id": None,
               "image_width": 3840, "image_height": 2160,
               "coordinate_system": COORD_SYSTEM,
               "detected_persons": n_dets, "tracked_persons": n_trk,
               "unassigned_dets": n_dets - n_trk}
    return {
        "tracks.csv": (list(HEADER_OK), trk_rows),
        "dets.csv": (["frame_id", "x1", "y1", "x2", "y2", "conf",
                      "timestamp_s"], det_rows),
        "count_curve.csv": (["frame_id", "timestamp_s", "n_dets", "n_tracked",
                             "n_unassigned", "track_det_count_ratio"],
                            curve_rows),
        "frame_status.csv": (["frame_id", "status"], status_rows),
        "run_summary.json": summary,
    }


SPEC_VALID = [(0, "valid", 2, 1), (1, "valid", 1, 1), (2, "valid", 0, 0)]
SPEC_ABNORMAL = [(0, "valid", 2, 1), (1, "missing", None, None),
                 (2, "invalid", None, None)]


def make_outdir(root: Path, spec=None, mutate=None) -> Path:
    files = build_world(spec or SPEC_VALID)
    if mutate:
        mutate(files)
    d = root / "e4a"
    d.mkdir(parents=True)
    for name, payload in files.items():
        if name.endswith(".json"):
            (d / name).write_text(json.dumps(payload, ensure_ascii=False),
                                  encoding="utf-8")
        else:
            with open(d / name, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerows([payload[0]] + payload[1])
    return root


def run_checker(outdir: Path, *extra):
    if "--legacy-compat" not in extra:
        extra = ("--model", "e4a", *extra)  # 正式模式：显式单模型，避免误报缺失
    r = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "rq3_track_contract_check.py"),
         str(outdir), *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


# ---------- 2/3. 正向：一致产物 + 有效空场 + 合法异常帧 ----------
def test_compliant_output_passes():
    d = make_outdir(Path(tempfile.mkdtemp()), SPEC_VALID)
    code, out = run_checker(d)
    assert code == 0, f"合规产物未通过:\n{out}"


def test_true_empty_scene_passes():
    """有效空场帧：计数显式 0、数量比为空、dets/tracks 无行 → 合法。"""
    d = make_outdir(Path(tempfile.mkdtemp()),
                    [(0, "valid", 0, 0), (1, "valid", 0, 0)])
    code, out = run_checker(d)
    assert code == 0, f"有效空场未通过:\n{out}"


def test_legal_abnormal_frames_passes():
    """P0：missing/invalid 帧 count_curve 计数空值、无残留行 → 必须通过。
    （旧版 int('') 直接误杀合法产物）"""
    d = make_outdir(Path(tempfile.mkdtemp()), SPEC_ABNORMAL)
    code, out = run_checker(d)
    assert code == 0, f"合法异常帧被误杀:\n{out}"


def test_binding_with_camera_id_passes():
    def _bind(files):
        hdr, rows = files["tracks.csv"]
        files["tracks.csv"] = (hdr[:8] + ["camera_id"] + hdr[8:],
                               [r[:8] + ["cam_x"] + r[8:] for r in rows])
        files["run_summary.json"].update({"camera_binding": "bound",
                                          "camera_id": "cam_x"})
    d = make_outdir(Path(tempfile.mkdtemp()), mutate=_bind)
    code, out = run_checker(d)
    assert code == 0, f"bound 绑定形态未通过:\n{out}"


# ---------- 4. 跨文件对账缺陷注入（全部必须检出）----------
def _expect_errors(name, mutate, needle="", spec=None):
    d = make_outdir(Path(tempfile.mkdtemp()), spec or SPEC_VALID, mutate)
    code, out = run_checker(d)
    assert code != 0, f"{name}: 违规产物竟通过"
    if needle:
        assert needle in out, f"{name}: 未检出期望错误 [{needle}]:\n{out}"


def test_dets_row_on_invalid_frame_rejected():
    def _m(files):
        files["dets.csv"][1].append([2, 1.0, 1.0, 5.0, 5.0, 0.9, _ts(2)])
    _expect_errors("失败帧 dets 残留", _m, needle="残留",
                   spec=SPEC_ABNORMAL)


def test_tracks_row_on_missing_frame_rejected():
    def _m(files):
        files["tracks.csv"][1].append(
            [1, _ts(1), 9, 10.0, 10.0, 50.0, 90.0, 0.8, 3840, 2160,
             COORD_SYSTEM])
    _expect_errors("失败帧 tracks 残留", _m, needle="残留",
                   spec=SPEC_ABNORMAL)


def test_out_of_range_frame_rejected():
    def _m(files):
        files["dets.csv"][1].append([3, 1.0, 1.0, 5.0, 5.0, 0.9, _ts(3)])
    _expect_errors("范围外帧", _m, needle="范围外")


def test_per_frame_row_count_mismatch_rejected():
    def _m(files):
        files["dets.csv"][1].append(
            [0, 300.0, 200.0, 380.0, 400.0, 0.7, _ts(0)])  # 帧0 多出 1 行
    _expect_errors("逐帧行数不符", _m, needle="行数")


def test_timestamp_not_frame_over_fps_rejected():
    def _m(files):
        rows = files["tracks.csv"][1]
        rows[0][1] = 0.5  # ts 篡改
    _expect_errors("时间戳 != frame_id/fps", _m, needle="frame_id/fps")


def test_curve_timestamp_rejected():
    def _m(files):
        files["count_curve.csv"][1][0][1] = 0.123
    _expect_errors("count_curve 时间戳", _m, needle="frame_id/fps")


def test_binding_vs_summary_mismatch_rejected():
    def _m(files):
        files["run_summary.json"]["image_width"] = 1920  # summary 与列不一致
    _expect_errors("绑定列与 summary 不一致", _m, needle="不一致")


def test_camera_id_while_unbound_rejected():
    def _m(files):
        hdr, rows = files["tracks.csv"]
        files["tracks.csv"] = (hdr[:8] + ["camera_id"] + hdr[8:],
                               [r[:8] + ["cam_x"] + r[8:] for r in rows])
    _expect_errors("unbound 出现 camera_id", _m, needle="unbound")


def test_physical_metrics_while_uncalibrated_rejected():
    def _m(files):
        files["run_summary.json"]["density"] = 1.23  # 未标定物理指标
    _expect_errors("未标定物理指标", _m, needle="物理指标")


# ---------- 5. 双模式：正式硬失败 / 兼容 WARN ----------
def test_missing_required_file_formal_fails():
    d = make_outdir(Path(tempfile.mkdtemp()))
    (d / "e4a" / "frame_status.csv").unlink()
    code, out = run_checker(d)
    assert code != 0 and "硬失败" in out, f"正式模式缺文件未硬失败:\n{out}"


def test_missing_file_legacy_compat_warns():
    d = make_outdir(Path(tempfile.mkdtemp()))
    (d / "e4a" / "frame_status.csv").unlink()
    code, out = run_checker(d, "--legacy-compat")
    assert code == 0, f"兼容模式缺文件应仅 WARN:\n{out}"
    assert "WARN" in out


def test_legacy_ts_column_rejected():
    def _m(files):
        hdr, rows = files["tracks.csv"]
        hdr[hdr.index("timestamp_s")] = "ts"
    _expect_errors("旧 ts 列名", _m, needle="ts")


def test_quality_status_column_rejected():
    def _m(files):
        hdr, rows = files["tracks.csv"]
        files["tracks.csv"] = (hdr + ["quality_status"],
                               [r + ["ok"] for r in rows])
    _expect_errors("quality_status 占位", _m, needle="quality_status")


def test_negative_and_zero_track_id_rejected():
    def _m0(files):
        files["tracks.csv"][1][0][2] = -1
    _expect_errors("-1 哨兵", _m0, needle="-1")

    def _m1(files):
        files["tracks.csv"][1][0][2] = 0
    _expect_errors("保留值 0", _m1, needle="0（契约保留值")


def test_illegal_frame_status_rejected():
    d = make_outdir(Path(tempfile.mkdtemp()),
                    [(0, "valid", 1, 1), (1, "corrupt", None, None)])
    code, out = run_checker(d)
    assert code != 0 and "corrupt" in out, f"非法 frame_status 未检出:\n{out}"


def test_curve_ratio_mismatch_rejected():
    def _m(files):
        rows = files["count_curve.csv"][1]
        rows[0][5] = "0.9"  # 记录 0.9 != 重算 0.5
    _expect_errors("数量比不一致", _m, needle="数量比")


# ---------- 6. 生产端列布局 ----------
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
    assert '"timestamp_s"' in src.split('wd = csv.writer(fd)')[1].split('wt = ')[0]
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
