# -*- coding: utf-8 -*-
"""RQ3 生产端轨迹输出契约格式校验器 + 合成自检（2026-11-27，契约 v1.0 §五）。

校验 docs/RQ2_RQ3轨迹数据接口契约.md §二/§三 对生产端输出的全部硬性要求：
- 必需列 frame_id, timestamp_s, track_id, x1, y1, x2, y2, conf；
- 禁止旧列名 ts / quality_status 出现在轨迹 CSV；
- track_id >= 1（-1 哨兵与保留值 0 禁止出现）；
- frame_id >= 0；timestamp_s 有限且 >= 0；
- x2 > x1 且 y2 > y1（退化框不得写入轨迹）；
- 同帧 track_id 唯一；
- 绑定列（如存在）整列一致；coordinate_system 只能取契约合法值
  image_px_top_left_y_down；
- frame_status.csv（如提供）：status ∈ valid/missing/invalid；
- 同一轨迹内 timestamp_s 按帧号单调（重复/倒序计警告，契约 §4.3）。

纯标准库实现（不导入生产端模块、不导入消费端模块），既用于生产端自检，
也供消费端独立复核生产端产物。用法：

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

CONTRACT_DOC = "docs/RQ2_RQ3轨迹数据接口契约.md"
COORD_LEGAL = {"image_px_top_left_y_down"}
STATUS_LEGAL = {"valid", "missing", "invalid"}
REQUIRED_COLS = ["frame_id", "timestamp_s", "track_id",
                 "x1", "y1", "x2", "y2", "conf"]
FORBIDDEN_COLS = ["ts", "quality_status"]     # 旧列名/占位列
BINDING_COLS = ["camera_id", "image_width", "image_height", "coordinate_system"]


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
    ts_by_track = defaultdict(list)   # tid -> [(frame_id, timestamp_s)]
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        for col in REQUIRED_COLS:
            if col not in fields:
                rep.error(f"{path.name}: 缺少必需列 {col}")
        for col in FORBIDDEN_COLS:
            if col in fields:
                rep.error(f"{path.name}: 禁止列 {col} 仍存在"
                          f"（契约 §五：ts→timestamp_s；quality_status 已删除）")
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
                if not (0.0 <= conf <= 1.0):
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
    # 时间戳逐轨单调性（契约 §4.3：重复/倒序计警告）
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
        rep.warn(f"summary 未提供: {path}")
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
        tp = sub / f"tracks_{m}.csv"
        if not tp.exists():
            continue
        found = True
        check_tracks_csv(tp, rep)
        check_summary_json(sub / f"summary_{m}.json", rep)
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
