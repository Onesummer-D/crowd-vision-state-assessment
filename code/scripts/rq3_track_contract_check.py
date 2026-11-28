# -*- coding: utf-8 -*-
"""RQ3 生产端轨迹输出契约格式校验器 v1.3（PR #16 二轮复审 P0 整改）。

校验 docs/RQ2_RQ3轨迹数据接口契约.md v1.2 对生产端输出的硬性要求
（独立实现：不导入生产端/消费端模块，供双方交叉复核；与生产端
validate_model_dir 共享契约语义，实现相互独立）。

与 v1.2 校验器差异（本轮整改）：
- **异常帧语义（P0）**：count_curve 中 missing/invalid 帧的计数与数量比
  为空值是**合法**的（契约 §三.1/§4.4：失败帧禁止当作有效空场）；
  仅对 valid 帧要求非空整数。失败帧允许时间戳为空（生产端语义）。
- **跨文件对账（P0）**：dets/tracks 每一行必须属于 frame_status 声明为
  valid 且在 summary n_frames 范围内的帧；逐帧行数必须与 count_curve
  一致；固定帧率时间基下三文件时间戳必须与 frame_id/fps 一致；
  绑定列必须与 summary（camera_id/camera_binding/image_width/
  image_height/coordinate_system）一致，不只查列内一致；
  未标定时不得出现物理指标。
- **运行完整性（P0）**：frame_status/count_curve 帧 ID 必须完整覆盖
  0..n_frames-1（正式模式）；生产端合并帧状态时禁止对缺记录模型
  默认 valid（由生产端自检 + 本校验器对产物的完整性校验共同保证）。
- **双模式**：默认正式 v1.2 模式，缺少任一必需文件硬失败；
  --legacy-compat 保留历史 WARN 行为（历史目录兼容核查用）。

用法：
    python code/scripts/rq3_track_contract_check.py <outdir> [--model e4a]
        [--legacy-compat]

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
# 未标定样本禁止出现的物理指标键（出现且非 null 即拒绝：禁止虚构标定产物）
PHYSICAL_KEYS = ("density", "physical_density", "area_m2", "speed_mps",
                 "velocity_mps", "physical_speed", "physical_area")


class Report:
    def __init__(self, legacy_compat=False):
        self.errors = []
        self.warnings = []
        self.legacy_compat = legacy_compat

    def missing_file(self, kind: str, path: Path, required: bool):
        """缺文件：正式模式必需文件硬失败；兼容模式或非必需文件 WARN。"""
        msg = f"{kind} 未提供: {path}"
        if required and not self.legacy_compat:
            self.error(msg + "（正式 v1.2 交付必需，硬失败；历史目录请加 "
                             "--legacy-compat）")
        else:
            self.warn(msg)

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def _parse_int(v, loc, col, rep):
    try:
        return int(v)
    except (TypeError, ValueError):
        rep.error(f"{loc}: {col} 非整数: {v!r}")
        return None


def _parse_float(v, loc, col, rep):
    try:
        return float(v)
    except (TypeError, ValueError):
        rep.error(f"{loc}: {col} 非数值: {v!r}")
        return None


def _check_frame_span(ids, label, exp_frames, rep):
    """帧 ID 完整覆盖 0..exp_frames-1、唯一、非负（正式模式硬校验）。"""
    if any(i < 0 for i in ids):
        rep.error(f"{label}: 存在负帧 ID")
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        rep.error(f"{label}: 帧 ID 重复 {dup[:5]}")
    if exp_frames:
        missing = [i for i in range(exp_frames) if i not in set(ids)]
        if missing:
            rep.error(f"{label}: 帧 ID 不完整，缺 {len(missing)} 帧"
                      f"（如 {missing[:5]}），禁止默认 valid/空场")
        extra = [i for i in set(ids) if i >= exp_frames]
        if extra:
            rep.error(f"{label}: 范围外帧 ID {sorted(extra)[:5]}"
                      f"（>= n_frames={exp_frames}）")


def check_tracks_csv(path: Path, rep: Report, ctx: dict) -> None:
    """ctx: {status_map, exp_frames, fps, summary} 供跨文件对账。"""
    if not path.exists():
        rep.missing_file("轨迹 CSV", path, required=True)
        return
    n_rows = 0
    per_frame_ids = defaultdict(set)
    per_frame_rows = defaultdict(int)
    ts_by_track = defaultdict(list)
    binding = {}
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
        summary = ctx.get("summary") or {}
        unbound = summary.get("camera_binding") == "unbound"
        if unbound and "camera_id" in fields:
            rep.error(f"{path.name}: camera_binding=unbound 不得输出 "
                      "camera_id 列（生产端应整列省略）")
        if not unbound and summary.get("camera_binding") == "bound" \
                and "camera_id" not in fields:
            rep.error(f"{path.name}: camera_binding=bound 必须输出 "
                      "camera_id 列")
        for i, r in enumerate(reader):
            n_rows += 1
            loc = f"{path.name} 第{i + 1}行"
            fi = _parse_int(r.get("frame_id"), loc, "frame_id", rep)
            if fi is None:
                continue
            # ---- 跨文件对账：行必须属于 valid 帧且在范围内 ----
            smap = ctx.get("status_map")
            st = smap.get(fi) if smap is not None else None
            if smap is not None and st is None:
                rep.error(f"{loc}: 帧 {fi} 无帧状态记录（禁止默认 valid）")
            elif st is not None and st != "valid":
                rep.error(f"{loc}: 帧 {fi} 状态 {st}，轨迹行不得残留"
                          f"（失败帧记录必须清空）")
            if ctx.get("exp_frames") and fi >= ctx["exp_frames"]:
                rep.error(f"{loc}: 范围外帧 {fi} >= n_frames="
                          f"{ctx['exp_frames']}")
            per_frame_rows[fi] += 1
            tid = _parse_int(r.get("track_id"), loc, "track_id", rep)
            if tid is None:
                continue
            if tid < 0:
                rep.error(f"{loc}: 非法 track_id {tid}（-1 哨兵禁止写入轨迹）")
            elif tid == 0:
                rep.error(f"{loc}: 非法 track_id 0（契约保留值，轨迹层仅 >=1）")
            ts = _parse_float(r.get("timestamp_s"), loc, "timestamp_s", rep)
            if ts is not None:
                if not math.isfinite(ts) or ts < 0:
                    rep.error(f"{loc}: timestamp_s 非有限或负值: {ts}")
                else:
                    ts_by_track[tid].append((fi, ts))
                    if not _ts_consistent(ts, fi, ctx):
                        rep.error(f"{loc}: 时间戳 {ts} != frame_id/fps="
                                  f"{fi / ctx['fps']!r}（固定帧率时间基不一致）")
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
                    if k != "camera_id" and v0 is not None:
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
    # ---- 绑定列与 summary 一致（不只查列内一致）----
    _check_binding_vs_summary(binding, ctx.get("summary"), path.name, rep)
    for tid, seq in sorted(ts_by_track.items()):
        seq.sort()
        for (f0, t0), (f1, t1) in zip(seq, seq[1:]):
            if t1 < t0:
                rep.warn(f"{path.name}: track {tid} 时间戳倒序 "
                         f"帧 {f0}→{f1}（{t0}>{t1}）")
            elif t1 == t0:
                rep.warn(f"{path.name}: track {tid} 时间戳重复 "
                         f"帧 {f0}/{f1}（{t0}）")
    # ---- 逐帧行数与 count_curve 核对 ----
    curve = ctx.get("curve") or {}
    for fi, r in curve.items():
        if r["_failed"]:
            continue
        if per_frame_rows.get(fi, 0) != r["n_tracked"]:
            rep.error(f"{path.name}: 帧 {fi} tracks 行数 "
                      f"{per_frame_rows.get(fi, 0)} != count_curve n_tracked "
                      f"{r['n_tracked']}")
    ctx["per_frame_tracks"] = per_frame_rows
    ctx["tracks_rows"] = n_rows
    print(f"[tracks] {path.name}: {n_rows} 行校验完成")


def _check_binding_vs_summary(binding: dict, summary: dict, label: str,
                              rep: Report) -> None:
    """绑定列与 summary 声明一致（camera_id/image_width/image_height/
    coordinate_system 双向核对）。"""
    if not summary:
        return
    for k in ("image_width", "image_height", "coordinate_system"):
        if k in binding and binding[k] is not None \
                and str(summary.get(k)) != str(binding[k]):
            rep.error(f"{label}: 绑定列 {k}={binding[k]!r} 与 summary "
                      f"{k}={summary.get(k)!r} 不一致")
    cam_summary = summary.get("camera_binding")
    if cam_summary == "bound":
        if binding.get("camera_id") is None:
            rep.error(f"{label}: camera_binding=bound 但 tracks 无 "
                      "camera_id 列值")
        elif str(summary.get("camera_id")) != str(binding["camera_id"]):
            rep.error(f"{label}: camera_id={binding['camera_id']!r} 与 "
                      f"summary camera_id={summary.get('camera_id')!r} 不一致")
    elif cam_summary == "unbound":
        if binding.get("camera_id") is not None:
            rep.error(f"{label}: camera_binding=unbound 但 tracks 出现 "
                      f"camera_id={binding['camera_id']!r}")


def _ts_consistent(ts: float, fid: int, ctx: dict) -> bool:
    """固定帧率时间基：ts 必须等于 frame_id/fps；acquisition 基仅查有限。"""
    if ctx.get("basis") == "acquisition":
        return math.isfinite(ts) and ts >= 0
    fps = ctx.get("fps")
    if not fps:
        return True
    return abs(ts - fid / fps) <= 1e-9


def check_dets_csv(path: Path, rep: Report, ctx: dict) -> None:
    if not path.exists():
        rep.missing_file("dets CSV", path, required=True)
        return
    n = 0
    per_frame_rows = defaultdict(int)
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != DETS_HEADER:
            rep.error(f"{path.name}: 表头必须为 {DETS_HEADER}（旧 ts 名须经 "
                      "legacy_ts_adapter 转换）")
            return
        for i, r in enumerate(reader):
            n += 1
            loc = f"{path.name} 第{i + 1}行"
            fi = _parse_int(r.get("frame_id"), loc, "frame_id", rep)
            if fi is None:
                continue
            st = (ctx.get("status_map") or {}).get(fi)
            if ctx.get("status_map") is not None:
                if st is None:
                    rep.error(f"{loc}: 帧 {fi} 无帧状态记录（禁止默认 valid）")
                elif st != "valid":
                    rep.error(f"{loc}: 帧 {fi} 状态 {st}，检出行不得残留"
                              f"（失败帧记录必须清空）")
            if ctx.get("exp_frames") and fi >= ctx["exp_frames"]:
                rep.error(f"{loc}: 范围外帧 {fi} >= n_frames="
                          f"{ctx['exp_frames']}")
            per_frame_rows[fi] += 1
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
            elif not _ts_consistent(vals[5], fi, ctx):
                rep.error(f"{loc}: 时间戳 {vals[5]} != frame_id/fps="
                          f"{fi / ctx['fps']!r}（固定帧率时间基不一致）")
    curve = ctx.get("curve") or {}
    for fi, r in curve.items():
        if r["_failed"]:
            continue
        if per_frame_rows.get(fi, 0) != r["n_dets"]:
            rep.error(f"{path.name}: 帧 {fi} dets 行数 "
                      f"{per_frame_rows.get(fi, 0)} != count_curve n_dets "
                      f"{r['n_dets']}")
    ctx["per_frame_dets"] = per_frame_rows
    ctx["dets_rows"] = n
    print(f"[dets] {path.name}: {n} 行校验完成")


def check_count_curve_csv(path: Path, rep: Report, ctx: dict) -> None:
    if not path.exists():
        rep.missing_file("count_curve CSV", path, required=True)
        return
    n = 0
    curve = {}
    prev_ts = None
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != CURVE_HEADER:
            rep.error(f"{path.name}: 表头必须为 {CURVE_HEADER}")
            return
        for i, r in enumerate(reader):
            n += 1
            loc = f"{path.name} 第{i + 1}行"
            fi = _parse_int(r.get("frame_id"), loc, "frame_id", rep)
            if fi is None:
                continue
            if fi in curve:
                rep.error(f"{loc}: 帧 {fi} 重复行")
            ts_raw = r.get("timestamp_s")
            counts_empty = all(r.get(c) in (None, "")
                               for c in ("n_dets", "n_tracked",
                                         "n_unassigned",
                                         "track_det_count_ratio"))
            st = (ctx.get("status_map") or {}).get(fi)
            failed_declared = st in ("missing", "invalid")
            if counts_empty:
                # 空值语义：仅当帧被声明为失败帧时合法（契约 §4.4）
                if ctx.get("status_map") is not None \
                        and not failed_declared:
                    rep.error(f"{loc}: 帧 {fi} 计数为空但帧状态="
                              f"{st!r}（有效帧必须显式计数；有效空场=0）")
                curve[fi] = {"_failed": True}
                continue
            # ---- 非空计数：必须是 valid 帧 ----
            if ctx.get("status_map") is not None and st != "valid":
                rep.error(f"{loc}: 帧 {fi} 状态 {st} 但计数非空"
                          f"（失败帧被当作有效场）")
            ts = _parse_float(ts_raw, loc, "timestamp_s", rep)
            if ts is not None:
                if not math.isfinite(ts) or ts < 0:
                    rep.error(f"{loc}: timestamp_s 非法: {ts}")
                elif not _ts_consistent(ts, fi, ctx):
                    rep.error(f"{loc}: 时间戳 {ts} != frame_id/fps="
                              f"{fi / ctx['fps']!r}（固定帧率时间基不一致）")
                if ctx.get("basis") == "acquisition":
                    if prev_ts is not None and ts <= prev_ts:
                        rep.error(f"{loc}: acquisition 时间戳非严格递增 "
                                  f"（{prev_ts} -> {ts}），禁止静默视为有效")
                    prev_ts = ts
            nd = _parse_int(r.get("n_dets"), loc, "n_dets", rep)
            nt = _parse_int(r.get("n_tracked"), loc, "n_tracked", rep)
            nu = _parse_int(r.get("n_unassigned"), loc, "n_unassigned", rep)
            if None in (nd, nt, nu):
                continue
            if min(nd, nt, nu) < 0 or nt > nd or nt + nu != nd:
                rep.error(f"{loc}: 计数关系破裂 nt={nt} nu={nu} nd={nd}"
                          f"（n_unassigned 为算术差 nd-nt，复审 P1.4）")
            if nd == 0 and (nt != 0 or nu != 0):
                rep.error(f"{loc}: 空场计数非零")
            if nd > 0:
                try:
                    ratio = float(r["track_det_count_ratio"])
                    if abs(ratio - round(nt / nd, 4)) > 1e-9:
                        rep.error(f"{loc}: 数量比记录 {ratio} != 重算 "
                                  f"{round(nt / nd, 4)}")
                except (TypeError, ValueError):
                    rep.error(f"{loc}: 数量比非数值: "
                              f"{r.get('track_det_count_ratio')!r}")
            elif r.get("track_det_count_ratio") not in (None, ""):
                rep.error(f"{loc}: 无检出但数量比非空")
            curve[fi] = {"_failed": False, "n_dets": nd, "n_tracked": nt}
    ctx["curve"] = curve
    ctx["curve_rows"] = n
    print(f"[count_curve] {path.name}: {n} 行校验完成")


def check_frame_status_csv(path: Path, rep: Report, ctx: dict) -> None:
    if not path.exists():
        rep.missing_file("frame_status.csv", path, required=True)
        return
    n = 0
    status_map = {}
    ids = []
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if set(reader.fieldnames or []) != {"frame_id", "status"}:
            rep.error(f"{path.name}: 列必须为 frame_id,status")
        for i, r in enumerate(reader):
            n += 1
            loc = f"{path.name} 第{i + 1}行"
            fi = _parse_int(r.get("frame_id"), loc, "frame_id", rep)
            if fi is None:
                continue
            if fi in status_map:
                rep.error(f"{loc}: 帧 {fi} 状态重复行")
            s = (r.get("status") or "").strip()
            if s not in STATUS_LEGAL:
                rep.error(f"{loc}: 非法 status {s!r}"
                          f"（合法值 {sorted(STATUS_LEGAL)}）")
            status_map[fi] = s
            ids.append(fi)
    _check_frame_span(ids, path.name, ctx.get("exp_frames"), rep)
    ctx["status_map"] = status_map
    print(f"[frame_status] {path.name}: {n} 行校验完成")


def check_summary_json(path: Path, rep: Report, ctx: dict) -> None:
    if not path.exists():
        rep.missing_file("run_summary.json", path, required=True)
        return
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        rep.error(f"{path.name}: JSON 解析失败 {e}")
        return
    for key in ("fps", "n_frames", "video"):
        if key not in d:
            rep.error(f"{path.name}: 缺少必需字段 {key}（契约 §三.2）")
    fps = d.get("fps")
    if isinstance(fps, (int, float)) and (not math.isfinite(fps) or fps <= 0):
        rep.error(f"{path.name}: fps 非正有限值: {fps}")
    if isinstance(fps, int) and not isinstance(fps, bool):
        rep.warn(f"{path.name}: fps 为整数 {fps}，契约要求视频实际帧率全精度"
                 "（如 30.00738186164609），禁止取整")
    if "fps_source" not in d:
        rep.warn(f"{path.name}: 未声明 fps_source（video_metadata/"
                 "explicit_override，复审一.3）")
    if not d.get("camera_binding"):
        rep.error(f"{path.name}: 缺少 camera_binding（bound/unbound 声明）")
    if d.get("camera_binding") == "unbound" and d.get("camera_id") is not None:
        rep.error(f"{path.name}: camera_binding=unbound 时 camera_id 必须为 "
                  "null（禁止虚构）")
    if d.get("camera_binding") == "bound" and not d.get("camera_id"):
        rep.error(f"{path.name}: camera_binding=bound 时 camera_id 不能为空")
    # ---- 未标定禁物理指标（禁止虚构标定产物）----
    calib = d.get("calibration") or d.get("calibration_status") or {}
    calibrated = bool(calib.get("calibrated"))
    physical_seen = [k for k in PHYSICAL_KEYS
                     if d.get(k) not in (None, "")]
    if not calibrated and physical_seen:
        rep.error(f"{path.name}: 未标定（calibrated=false）但出现物理指标 "
                  f"{physical_seen}（禁止虚构标定产物）")
    phys_sub = d.get("physical")
    if not calibrated and isinstance(phys_sub, dict) \
            and any(v not in (None, "") for v in phys_sub.values()):
        rep.error(f"{path.name}: 未标定但 physical 块非空（禁止虚构标定产物）")
    # ---- 汇总计数一致性在全部 CSV 解析后统一核对（见 main 末尾）----
    ctx["summary"] = d
    ctx["fps"] = fps if isinstance(fps, (int, float)) and fps > 0 else None
    ctx["basis"] = d.get("timestamp_basis")
    if isinstance(d.get("n_frames"), int) and d["n_frames"] >= 0:
        ctx["exp_frames"] = d["n_frames"]
    print(f"[summary] {path.name}: 字段校验完成")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir", help="rq3_video_eval 输出目录")
    ap.add_argument("--model", default=None,
                    help="只校验指定模型子目录（如 e4a）；默认全部 b0/e0/e4a")
    ap.add_argument("--legacy-compat", action="store_true",
                    help="历史兼容模式：缺少部分文件仅 WARN（正式 v1.2 "
                         "交付默认硬失败）")
    args = ap.parse_args(argv)
    outdir = Path(args.outdir)
    rep = Report(legacy_compat=args.legacy_compat)
    models = [args.model] if args.model else ["b0", "e0", "e4a"]
    found = False
    for m in models:
        sub = outdir / m
        tp = sub / "tracks.csv"
        if not tp.exists():
            if not args.legacy_compat:
                rep.error(f"模型目录缺失: {sub}（正式模式硬失败）")
            continue
        found = True
        # 顺序：summary → frame_status → count_curve → dets → tracks，
        # 逐层填充 ctx 完成跨文件对账
        ctx = {}
        check_summary_json(sub / "run_summary.json", rep, ctx)
        check_frame_status_csv(sub / "frame_status.csv", rep, ctx)
        check_count_curve_csv(sub / "count_curve.csv", rep, ctx)
        check_dets_csv(sub / "dets.csv", rep, ctx)
        check_tracks_csv(tp, rep, ctx)
        # summary 汇总计数与 CSV 实际行数一致性（全部文件解析后核对）
        summary = ctx.get("summary") or {}
        if ctx.get("dets_rows") is not None \
                and summary.get("detected_persons") is not None \
                and summary["detected_persons"] != ctx["dets_rows"]:
            rep.error(f"{m}/run_summary.json: detected_persons "
                      f"{summary['detected_persons']} != dets 实际行数 "
                      f"{ctx['dets_rows']}")
        if ctx.get("tracks_rows") is not None \
                and summary.get("tracked_persons") is not None \
                and summary["tracked_persons"] != ctx["tracks_rows"]:
            rep.error(f"{m}/run_summary.json: tracked_persons "
                      f"{summary['tracked_persons']} != tracks 实际行数 "
                      f"{ctx['tracks_rows']}")
        # 根目录合并帧状态（如提供）与逐模型状态一致性
        root_status_path = outdir / "frame_status.csv"
        if root_status_path.exists():
            root_map = {}
            with open(root_status_path, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    root_map[int(r["frame_id"])] = (r.get("status") or "").strip()
            own = ctx.get("status_map") or {}
            for fi, st in own.items():
                if st == "invalid" and root_map.get(fi) not in ("invalid",):
                    rep.warn(f"根 frame_status 帧 {fi}={root_map.get(fi)!r} "
                             f"与 {m} 的 invalid 不一致（合并规则 "
                             "invalid > missing > valid，请核对）")
    if not found:
        rep.error(f"{outdir} 下未找到任何模型目录（模型 {models}）")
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
