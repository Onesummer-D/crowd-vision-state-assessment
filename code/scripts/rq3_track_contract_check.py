# -*- coding: utf-8 -*-
"""RQ3 生产端轨迹输出契约格式校验器 v1.2（统筹复审：迁移 PR #11 校验器有效部分）。

校验 docs/RQ2_RQ3轨迹数据接口契约.md v1.2 对生产端输出的硬性要求
（独立实现：不导入生产端/消费端模块，供双方复核）：

tracks CSV（模型目录内 tracks.csv）：
- 必需列 frame_id, timestamp_s, track_id, x1, y1, x2, y2, conf；
- 禁止旧列名 ts / quality_status；
- track_id >= 1（-1 哨兵与保留值 0 禁止出现）；frame_id >= 0；
- timestamp_s 有限且 >= 0；x2 > x1 且 y2 > y1；同帧 track_id 唯一；
- 绑定列（如存在）整列一致；coordinate_system 仅 image_px_top_left_y_down；
  image_width/image_height 正整数；camera_id 列可选（unbound 样本省略）；
- 同一轨迹内 timestamp_s 按帧号单调（重复/倒序计警告，契约 §4.3）。

dets CSV（dets.csv）：列必须为 frame_id,x1,y1,x2,y2,conf,timestamp_s
（旧 ts 名拒绝，须经 legacy_ts_adapter）；坐标/conf/时间戳有限，conf∈[0,1]。

count_curve CSV（count_curve.csv）：表头
frame_id,timestamp_s,n_dets,n_tracked,n_unassigned,track_det_count_ratio；
计数非负整数；n_tracked+n_unassigned==n_dets；数量比记录与重算一致
（quantity_ratio 语义，契约 §4.6/复审一.9）。

frame_status.csv（如提供）：status ∈ valid/missing/invalid。
run_summary.json（模型目录内）：fps/n_frames/video 必需；fps 全精度
（整数计警告）。

用法：
    python code/scripts/rq3_track_contract_check.py <outdir> [--model e4a]

退出码 0 = 全部通过；非 0 = 存在 ERROR。WARNING 不影响退出码。
"""
import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

COORD_LEGAL = {"image_px_top_left_y_down"}
STATUS_LEGAL = {"valid", "missing", "invalid"}
REQUIRED_COLS = ["frame_id", "timestamp_s", "track_id",
                 "x1", "y1", "x2", "y2", "conf"]
FORBIDDEN_COLS = ["ts", "quality_status"]
BINDING_COLS = ["camera_id", "image_width", "image_height", "coordinate_system"]
DETS_HEADER = ["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"]
CURVE_HEADER = ["frame_id", "timestamp_s", "n_dets", "n_tracked",
                "n_unassigned", "track_det_count_ratio"]


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def check_tracks_csv(path: Path, rep: Report) -> None:
    if not path.exists():
        rep.error(f"轨迹 CSV 不存在: {path}")
        return
    n_rows = 0
    per_frame_ids = defaultdict(set)
    ts_by_track = defaultdict(list)
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        for col in REQUIRED_COLS:
            if col not in fields:
                rep.error(f"{path.name}: 缺少必需列 {col}")
        for col in FORBIDDEN_COLS:
            if col in fields:
                rep.error(f"{path.name}: 禁止列 {col} 仍存在"
                          f"（契约：ts→timestamp_s；quality_status 已删除）")
        binding = {k: None for k in BINDING_COLS if k in fields}
        for i, r in enumerate(reader):
            n_rows += 1
            loc = f"{path.name} 第{i + 1}行"
            try:
                fi = int(r["frame_id"])
            except (TypeError, ValueError):
                rep.error(f"{loc}: frame_id 非整数: {r.get('frame_id')!r}")
                continue
            if fi < 0:
                rep.error(f"{loc}: 负 frame_id {fi}")
            try:
                tid = int(r["track_id"])
            except (TypeError, ValueError):
                rep.error(f"{loc}: track_id 非整数: {r.get('track_id')!r}")
                continue
            if tid < 0:
                rep.error(f"{loc}: 非法 track_id {tid}（-1 哨兵禁止写入轨迹）")
            elif tid == 0:
                rep.error(f"{loc}: 非法 track_id 0（契约保留值，轨迹层仅 >=1）")
            try:
                ts = float(r["timestamp_s"])
            except (TypeError, ValueError):
                rep.error(f"{loc}: timestamp_s 非数值: {r.get('timestamp_s')!r}")
                ts = None
            if ts is not None:
                if not math.isfinite(ts) or ts < 0:
                    rep.error(f"{loc}: timestamp_s 非有限或负值: {ts}")
                else:
                    ts_by_track[tid].append((fi, ts))
            try:
                x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
            except (TypeError, ValueError):
                rep.error(f"{loc}: 坐标非数值")
                continue
            if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
                rep.error(f"{loc}: 坐标含非有限值")
            elif x2 <= x1 or y2 <= y1:
                rep.error(f"{loc}: 退化框 x2={x2}<=x1={x1} 或 y2={y2}<=y1={y1}")
            try:
                conf = float(r["conf"])
                if not math.isfinite(conf) or not (0.0 <= conf <= 1.0):
                    rep.error(f"{loc}: conf 越界 [0,1]: {conf}")
            except (TypeError, ValueError):
                rep.error(f"{loc}: conf 非数值: {r.get('conf')!r}")
            if tid >= 1 and fi >= 0:
                if tid in per_frame_ids[fi]:
                    rep.error(f"{loc}: 同帧 track_id={tid} 重复")
                per_frame_ids[fi].add(tid)
            for k, v0 in binding.items():
                v = r.get(k)
                if v in (None, ""):
                    if v0 is not None:
                        rep.error(f"{loc}: 绑定列 {k} 中途缺失（首行={v0!r}）")
                elif v0 is None:
                    binding[k] = v
                elif v != v0:
                    rep.error(f"{loc}: 绑定列 {k} 整列不一致: {v0!r} vs {v!r}")
        if "coordinate_system" in binding and binding["coordinate_system"] \
                and binding["coordinate_system"] not in COORD_LEGAL:
            rep.error(f"{path.name}: coordinate_system 非法值 "
                      f"{binding['coordinate_system']!r}（合法值 {COORD_LEGAL}）")
        for k in ("image_width", "image_height"):
            if k in binding and binding[k]:
                try:
                    if int(binding[k]) <= 0:
                        rep.error(f"{path.name}: {k} 非正整数: {binding[k]!r}")
                except ValueError:
                    rep.error(f"{path.name}: {k} 非整数: {binding[k]!r}")
    for tid, seq in sorted(ts_by_track.items()):
        seq.sort()
        for (f0, t0), (f1, t1) in zip(seq, seq[1:]):
            if t1 < t0:
                rep.warn(f"{path.name}: track {tid} 时间戳倒序 "
                         f"帧 {f0}→{f1}（{t0}>{t1}）")
            elif t1 == t0:
                rep.warn(f"{path.name}: track {tid} 时间戳重复 "
                         f"帧 {f0}/{f1}（{t0}）")
    print(f"[tracks] {path.name}: {n_rows} 行校验完成")


def check_dets_csv(path: Path, rep: Report) -> None:
    if not path.exists():
        rep.warn(f"dets CSV 未提供: {path}（检出层对照证据，建议提供）")
        return
    n = 0
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != DETS_HEADER:
            rep.error(f"{path.name}: 表头必须为 {DETS_HEADER}（旧 ts 名须经 "
                      "legacy_ts_adapter 转换）")
            return
        for i, r in enumerate(reader):
            n += 1
            loc = f"{path.name} 第{i + 1}行"
            try:
                vals = [float(r[k]) for k in ("x1", "y1", "x2", "y2", "conf",
                                              "timestamp_s")]
            except (TypeError, ValueError):
                rep.error(f"{loc}: 含非数值字段")
                continue
            if not all(math.isfinite(v) for v in vals):
                rep.error(f"{loc}: 含非有限值")
            if not (0.0 <= vals[4] <= 1.0):
                rep.error(f"{loc}: conf 越界 [0,1]: {vals[4]}")
            if vals[5] < 0:
                rep.error(f"{loc}: timestamp_s 负值: {vals[5]}")
    print(f"[dets] {path.name}: {n} 行校验完成")


def check_count_curve_csv(path: Path, rep: Report) -> None:
    if not path.exists():
        rep.warn(f"count_curve CSV 未提供: {path}")
        return
    n = 0
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != CURVE_HEADER:
            rep.error(f"{path.name}: 表头必须为 {CURVE_HEADER}")
            return
        for i, r in enumerate(reader):
            n += 1
            loc = f"{path.name} 第{i + 1}行"
            try:
                ts = float(r["timestamp_s"])
                if not math.isfinite(ts) or ts < 0:
                    rep.error(f"{loc}: timestamp_s 非法: {ts}")
                nd, nt, nu = int(r["n_dets"]), int(r["n_tracked"]), \
                    int(r["n_unassigned"])
            except (TypeError, ValueError):
                rep.error(f"{loc}: 计数/时间戳非数值")
                continue
            if min(nd, nt, nu) < 0 or nt > nd or nt + nu != nd:
                rep.error(f"{loc}: 计数关系破裂 nt={nt} nu={nu} nd={nd}")
            if nd > 0:
                try:
                    ratio = float(r["track_det_count_ratio"])
                    if abs(ratio - round(nt / nd, 4)) > 1e-9:
                        rep.error(f"{loc}: 数量比记录 {ratio} != 重算 "
                                  f"{round(nt / nd, 4)}")
                except (TypeError, ValueError):
                    rep.error(f"{loc}: 数量比非数值: "
                              f"{r.get('track_det_count_ratio')!r}")
    print(f"[count_curve] {path.name}: {n} 行校验完成")


def check_frame_status_csv(path: Path, rep: Report) -> None:
    if not path.exists():
        rep.warn(f"frame_status.csv 未提供: {path}（契约 §三.1 可选，"
                 "视频有缺失/推理失败帧时必选）")
        return
    n = 0
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if set(reader.fieldnames or []) != {"frame_id", "status"}:
            rep.error(f"{path.name}: 列必须为 frame_id,status")
        for i, r in enumerate(reader):
            n += 1
            try:
                fi = int(r["frame_id"])
                if fi < 0:
                    rep.error(f"{path.name} 第{i + 1}行: 负 frame_id {fi}")
            except (TypeError, ValueError):
                rep.error(f"{path.name} 第{i + 1}行: frame_id 非整数")
            s = (r.get("status") or "").strip()
            if s not in STATUS_LEGAL:
                rep.error(f"{path.name} 第{i + 1}行: 非法 status {s!r}"
                          f"（合法值 {sorted(STATUS_LEGAL)}）")
    print(f"[frame_status] {path.name}: {n} 行校验完成")


def check_summary_json(path: Path, rep: Report) -> None:
    if not path.exists():
        rep.warn(f"run_summary.json 未提供: {path}")
        return
    d = json.loads(path.read_text(encoding="utf-8"))
    for key in ("fps", "n_frames", "video"):
        if key not in d:
            rep.error(f"{path.name}: 缺少必需字段 {key}（契约 §三.2）")
    fps = d.get("fps")
    if isinstance(fps, (int, float)) and (not math.isfinite(fps) or fps <= 0):
        rep.error(f"{path.name}: fps 非正有限值: {fps}")
    if isinstance(fps, int):
        rep.warn(f"{path.name}: fps 为整数 {fps}，契约要求视频实际帧率全精度"
                 "（如 30.00738186164609），禁止取整")
    if "fps_source" not in d:
        rep.warn(f"{path.name}: 未声明 fps_source（video_metadata/"
                 "explicit_override，复审一.3）")
    print(f"[summary] {path.name}: 字段校验完成")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir", help="rq3_video_eval 输出目录")
    ap.add_argument("--model", default=None,
                    help="只校验指定模型子目录（如 e4a）；默认全部 b0/e0/e4a")
    args = ap.parse_args(argv)
    outdir = Path(args.outdir)
    rep = Report()
    models = [args.model] if args.model else ["b0", "e0", "e4a"]
    found = False
    for m in models:
        sub = outdir / m
        tp = sub / "tracks.csv"
        if not tp.exists():
            continue
        found = True
        check_tracks_csv(tp, rep)
        check_dets_csv(sub / "dets.csv", rep)
        check_count_curve_csv(sub / "count_curve.csv", rep)
        check_summary_json(sub / "run_summary.json", rep)
    if not found:
        rep.error(f"{outdir} 下未找到任何 tracks CSV（模型 {models}）")
    check_frame_status_csv(outdir / "frame_status.csv", rep)
    for w in rep.warnings:
        print(f"[WARN] {w}")
    if rep.errors:
        for e in rep.errors:
            print(f"[ERROR] {e}")
        print(f"\n契约校验失败：{len(rep.errors)} ERROR / {len(rep.warnings)} WARN")
        return 1
    print(f"\n契约校验通过：0 ERROR / {len(rep.warnings)} WARN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
