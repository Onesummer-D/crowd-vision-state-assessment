# -*- coding: utf-8 -*-
"""第三批 P0.2：正式消费输入严格校验（冻结契约完整校验语义）。

复审要求（PR #19 P0.2）：
- frame_status 完整覆盖 0..n_frames-1、无重复行、无范围外帧；
- missing/invalid 帧不得存在检测或轨迹残留；
- conf ∈ [0,1]（dets 与 tracks 同口径）；
- timestamp_s 非负、有限且符合固定帧率时间基（|ts − frame/fps| ≤ 0.5·dt）；
- 各 CSV 逐帧及 summary 数量对账（有效帧口径，含区外）；
- 数据内部标识一致性：camera_id / image_width / image_height /
  coordinate_system（dets/tracks/zones 三源，绑定值按 str 规范化）；
- 标定适用性（validate_calibration_binding）：标定缺失/无效/绑定不匹配
  返回阻断原因但**不拒绝人数消费**——可靠图像人数保留，物理指标由计算
  模块输出 None 及原因（复审 P0.2：不得因标定不匹配不必要地拒绝全部
  人数消费）。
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


def validate_summary_formal(summary_raw):
    """正式 summary 校验（复审 P0.3）：正式固定帧率验收范围的声明要求。

    - timestamp_basis 必须声明为 "frame_index_over_fps"；缺失或
      "acquisition" 均不属于本轮正式固定帧率验收范围（显式拒绝并提示，
      历史/其他时间基走显式兼容模式）；
    - camera_binding 词表 bound/unbound；
    - 正式必需计数 detected_persons / tracked_persons 必须存在且为合法
      非负整数（缺登记值不得声称完成正式登记对账）。
    返回错误列表（空=通过）。
    """
    errs = []
    basis = summary_raw.get("timestamp_basis")
    if basis != "frame_index_over_fps":
        errs.append(
            f"summary timestamp_basis={basis!r} 不属于本轮正式固定帧率验收"
            f"范围（正式要求声明 'frame_index_over_fps'；缺失或 acquisition"
            f" 时间基请走显式兼容模式）")
    if summary_raw.get("camera_binding") not in ("bound", "unbound"):
        errs.append(
            f"summary camera_binding={summary_raw.get('camera_binding')!r} "
            f"非法（合法词表 bound/unbound）")
    for key in ("detected_persons", "tracked_persons"):
        v = summary_raw.get(key)
        if v is None:
            errs.append(f"正式 summary 缺少必需计数 {key}（缺登记值不得"
                        f"声称完成正式登记对账）")
        elif isinstance(v, bool) or not isinstance(v, int) or v < 0:
            errs.append(f"summary {key} 非法类型/取值: {v!r}（须为非负整数）")
    return errs


def validate_run_strict(dets, det_meta, tracks, track_meta, frame_status,
                        fps, n_frames, run_meta, zones_meta,
                        calibration=None):
    """正式消费数据契约严格校验（P0.2）。返回错误列表（空=通过）。

    只覆盖**数据内部一致性**（硬失败）：frame_status、行级残留/conf/时间
    基、summary 数量对账、dets/tracks/zones 三源标识链。标定适用性
    （标定与数据相机/分辨率/坐标系/会话绑定）**不在这里拒绝**——按复审
    要求标定缺失/过期/绑定不匹配时保留可靠图像人数、物理指标输出 None
    及原因，见 validate_calibration_binding。
    """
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

    # 数据内部标识一致性：camera_id / image_width / image_height /
    # coordinate_system（dets/tracks/zones 三源；绑定值统一按 str 规范化
    # 比较，避免 "1920" 与 1920 类型差异误报）
    def _kv(src, key):
        v = src.get(key)
        return None if v in (None, "") else str(v)
    for key in ("camera_id", "image_width", "image_height",
                "coordinate_system"):
        pairs = {
            f"dets.{key}": _kv(det_meta, key),
            f"tracks.{key}": _kv(track_meta, key),
            f"zones.{key}": _kv(zones_meta, key),
        }
        errs += _meta_chain(pairs)
    return errs


def validate_calibration_binding(calibration, det_meta, track_meta,
                                 zones_meta, run_meta):
    """标定适用性校验（P0.2）：返回阻断原因列表（空=标定可适用）。

    标定与数据的相机/分辨率/坐标系/采集会话绑定不匹配时**不拒绝消费**：
    可靠图像人数保留，检测密度与轨迹物理指标由计算模块输出 None 及
    原因；本函数结果供联合入口登记 meta.calibration.applicable。
    分辨率比较应用已知缩放系数语义（zones_meta 声明的
    pixel_scale_track_to_calib，标定像素 = 系数 × 数据像素）。
    """
    if calibration is None:
        return ["no_calibration"]
    if not calibration.valid:
        return [f"calibration_invalid: {calibration.invalid_reason}"]
    blockers = []
    coord_scale = zones_meta.get("pixel_scale_track_to_calib") or 1.0

    def _kv(src, key):
        v = src.get(key)
        return None if v in (None, "") else str(v)

    cam = _kv(det_meta, "camera_id") or _kv(track_meta, "camera_id") \
        or _kv(zones_meta, "camera_id")
    if calibration.camera_id and cam and calibration.camera_id != cam:
        blockers.append(f"camera_id 不匹配: 数据={cam} "
                        f"标定={calibration.camera_id}")
    if calibration.image_size:
        cw, ch = calibration.image_size
        dw, dh = _kv(det_meta, "image_width"), _kv(det_meta, "image_height")
        tw, th = _kv(track_meta, "image_width"), _kv(track_meta, "image_height")
        for label, w, h in (("dets", dw, dh), ("tracks", tw, th)):
            if w is None or h is None:
                continue    # 未声明分辨率的层无法验证，交由该层物理门控
            try:
                ok_res = (abs(int(w) * coord_scale - cw) < 1e-6
                          and abs(int(h) * coord_scale - ch) < 1e-6)
            except (TypeError, ValueError):
                ok_res = False
            if not ok_res:
                blockers.append(
                    f"{label} 分辨率不匹配: 数据={w}x{h}（标定像素=系数"
                    f"{coord_scale}×数据像素）标定={cw}x{ch}")
    cs = _kv(det_meta, "coordinate_system") \
        or _kv(track_meta, "coordinate_system") \
        or _kv(zones_meta, "coordinate_system")
    if calibration.coordinate_system and cs \
            and calibration.coordinate_system != cs:
        blockers.append(f"coordinate_system 不匹配: 数据={cs} "
                        f"标定={calibration.coordinate_system}")
    sess = _kv(run_meta, "session_id")
    cal_sess = calibration.session
    if cal_sess and sess and cal_sess != sess:
        blockers.append(f"采集会话不匹配: run session_id={sess!r} "
                        f"标定 session={cal_sess!r}")
    # 实测标定的会话绑定（复审 P0.2）：实测标定必须绑定采集会话；run 侧
    # 缺少 session_id 时会话无法验证，标定不适用（人数消费不受影响）
    if calibration.source == zm.CALIB_MEASURED:
        if not cal_sess:
            blockers.append("实测标定缺少 session（必须绑定采集会话）")
        elif not sess:
            blockers.append("run 缺少 session_id：标定会话无法绑定验证")
    return blockers
