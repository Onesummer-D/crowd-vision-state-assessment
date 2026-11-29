# -*- coding: utf-8 -*-
"""第三批 P0.2：正式消费输入严格校验（冻结契约完整校验语义）。

复审要求（PR #19 P0.2）：
- frame_status 完整覆盖 0..n_frames-1、无重复行、无范围外帧；
- missing/invalid 帧不得存在检测或轨迹残留；
- conf ∈ [0,1]（dets 与 tracks 同口径）；
- timestamp_s 非负、有限且符合固定帧率时间基（|ts − frame/fps| ≤ 0.5·dt）；
- 各 CSV 逐帧及 summary 数量对账（有效帧口径，含区外）；
- 相机、分辨率、坐标系及采集会话一致性（dets/tracks 绑定列、区域文件、
  标定、run 元数据 session_id 两两可验证时不得冲突）。
- 历史兼容与合成便捷默认必须显式启用（allow_defaults=True）；正式入口
  （默认）不默认缺失帧为 valid——frame_status 缺失或覆盖不全即拒绝。

所有违规显式拒绝（ValueError），不静默剔除掩盖交付缺陷。
"""
import csv
import math

import zone_metrics_v1 as zm

# 固定帧率时间基容差（视频时间轴：ts 应为 frame/fps，样本实测精确为 0 偏差）
_TS_TOL_FACTOR = 0.5


def load_frame_status_strict(path):
    """frame_status 严格加载：重复状态行显式拒绝（历史 load_frame_status
    的 dict 语义会静默覆盖重复行，正式消费不允许）。"""
    seen = set()
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fi = int(r["frame_id"])
            if fi in seen:
                raise ValueError(
                    f"frame_status 存在重复状态行: 帧 {fi}（正式消费拒绝）")
            seen.add(fi)
    return zm.load_frame_status(path)


def validate_frame_status_strict(frame_status, n_frames):
    """frame_status 严格校验：完整覆盖、无重复/越界（加载期已防重复键，
    此处对显式传入的 dict 校验覆盖性与范围）。正式入口不允许缺行。"""
    n_frames = zm._strict_int("n_frames", n_frames)
    missing = [f for f in range(n_frames) if f not in frame_status]
    if missing:
        raise ValueError(
            f"frame_status 覆盖不完整：{len(missing)} 帧缺行（首缺帧 "
            f"{missing[0]}）；正式消费不允许默认缺失帧为 valid"
            f"（历史兼容请显式 allow_defaults=True 补全）")
    bad = [f for f in frame_status if f < 0 or f >= n_frames]
    if bad:
        raise ValueError(
            f"frame_status 存在范围外帧号: {sorted(bad)[:5]}（合法范围 "
            f"0..{n_frames - 1}）")


def validate_rows_strict(rows, kind, fps, frame_status):
    """dets/tracks 行级严格校验：帧状态残留、conf、时间基。

    kind ∈ {"dets", "tracks"}；rows 为 load_dets/load_tracks 输出
    （已通过列级硬校验）。"""
    video_dt = 1.0 / fps
    tol = _TS_TOL_FACTOR * video_dt
    residue = conf_bad = ts_bad = 0
    for r in rows:
        fi = r["frame_id"]
        st = frame_status.get(fi)
        if st != zm.VALID:
            residue += 1    # missing/invalid 帧残留（覆盖缺失已在覆盖性检查拒绝）
            continue
        c = r.get("conf")
        if c is not None and not (0.0 <= c <= 1.0):
            conf_bad += 1
        ts = r["timestamp_s"]
        if not math.isfinite(ts) or ts < 0 or abs(ts - fi * video_dt) > tol:
            ts_bad += 1
    errs = []
    if residue:
        errs.append(f"{kind}: {residue} 行位于 missing/invalid 帧（残留）")
    if conf_bad:
        errs.append(f"{kind}: {conf_bad} 行 conf 超出 [0,1]")
    if ts_bad:
        errs.append(f"{kind}: {ts_bad} 行 timestamp_s 非法（负/非有限/"
                    f"偏离固定帧率时间基>{tol:.6f}s）")
    return errs


def _meta_chain(pairs):
    """多来源同名字段一致性：两两可验证（均非 None）时不得冲突。"""
    errs = []
    names = list(pairs)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            n1, v1 = names[i], pairs[names[i]]
            n2, v2 = names[j], pairs[names[j]]
            if v1 is not None and v2 is not None and v1 != v2:
                errs.append(f"标识冲突: {n1}={v1!r} vs {n2}={v2!r}")
    return errs


def validate_run_strict(dets, det_meta, tracks, track_meta, frame_status,
                        fps, n_frames, run_meta, zones_meta, calibration=None):
    """正式消费全量严格校验（P0.2）。返回错误列表（空=通过）。"""
    errs = []
    n_frames = zm._strict_int("n_frames", n_frames)
    validate_frame_status_strict(frame_status, n_frames)
    errs += validate_rows_strict(dets, "dets", fps, frame_status)
    errs += validate_rows_strict(tracks, "tracks", fps, frame_status)

    # 数量对账：有效帧口径（残留为 0 时等于全量），含区外
    n_det = sum(1 for r in dets
                if frame_status.get(r["frame_id"]) == zm.VALID)
    n_trk = sum(1 for r in tracks
                if frame_status.get(r["frame_id"]) == zm.VALID)
    if run_meta.get("detected_persons") is not None \
            and run_meta["detected_persons"] != n_det:
        errs.append(f"对账失败: summary detected_persons="
                    f"{run_meta['detected_persons']} ≠ dets 有效帧行数 {n_det}")
    if run_meta.get("tracked_persons") is not None \
            and run_meta["tracked_persons"] != n_trk:
        errs.append(f"对账失败: summary tracked_persons="
                    f"{run_meta['tracked_persons']} ≠ tracks 有效帧行数 {n_trk}")

    # 标识一致性：camera_id / image_width / image_height / coordinate_system /
    # 采集会话（run 元数据 session_id 与标定 session）
    def _kv(src, key):
        v = src.get(key)
        return None if v in (None, "") else v
    for key in ("camera_id", "image_width", "image_height",
                "coordinate_system"):
        pairs = {
            f"dets.{key}": _kv(det_meta, key),
            f"tracks.{key}": _kv(track_meta, key),
            f"zones.{key}": _kv(zones_meta, key),
        }
        if calibration is not None and calibration.valid:
            if key == "camera_id":
                pairs["calib.camera_id"] = calibration.camera_id
            elif key == "coordinate_system":
                pairs["calib.coordinate_system"] = calibration.coordinate_system
            elif key == "image_width" and calibration.image_size:
                pairs["calib.image_width"] = calibration.image_size[0]
            elif key == "image_height" and calibration.image_size:
                pairs["calib.image_height"] = calibration.image_size[1]
        errs += _meta_chain(pairs)
    sess = _kv(run_meta, "session_id")
    cal_sess = calibration.session if calibration else None
    if sess is not None and cal_sess is not None and sess != cal_sess:
        errs.append(f"采集会话不一致: run session_id={sess!r} "
                    f"vs 标定 session={cal_sess!r}")
    return errs
