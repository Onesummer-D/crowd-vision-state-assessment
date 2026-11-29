# -*- coding: utf-8 -*-
"""第三批 M1：检测层区域人数与物理密度（契约 §4.7 正式口径）。

复审（PR #18 §一）批准的限定实施：
- 检测层负责区域人数及物理密度，轨迹层负责动态指标，两套人数并列保留；
- 既有轨迹接口字段全保留（本模块为纯新增，不改动 zone_metrics_v1/
  zone_metrics_dynamic 的任何计算语义）；
- 真实空场为 0，missing/invalid 帧为 None；窗口/整体统计仅使用有效帧并
  提供有效帧覆盖率；
- 契约非法记录及绑定不一致显式拒绝（硬校验），不静默剔除掩盖交付缺陷；
  退化框剔除计数留痕；
- 密度必须同时满足 physical_ok（标定有效 ∧ 绑定通过 ∧ ROI 投影非奇异 ∧
  非重叠调试区域）∧ 真实标定 ∧ 会话绑定 ∧ 有效地面范围 ∧ 分子分母一致
  （人数范围 = 面积范围：落脚点地面投影须落在本区地面多边形内）；
- 贴边截断框若落脚点无法可靠映射（投影非有限 / 地面投影越出本区地面
  多边形），不进入物理密度分子，按原因计数留痕（人数统计口径不变）；
- 无人工 GT 时检测覆盖率 N/A；轨迹观测/检出比不作为真实召回率；
- 合成标定仅用于测试，不作为真实视频物理标定依据。

检测 CSV（契约 v1.2）：必需列 frame_id, x1, y1, x2, y2, conf, timestamp_s；
可选绑定列 camera_id, image_width, image_height, coordinate_system
（整列一致，部分行缺失显式拒绝）。

用法（库）：
    dets, det_meta = load_dets(path)
    result = compute_occupancy(dets, zones, fps, n_frames=...,
                               frame_status=..., calibration=...,
                               zones_meta=..., det_meta=...,
                               image_size=None, window_frames=None)
"""
import math
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402

_EPS = zm._EPS
DET_REQUIRED = ("frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s")
BIND_KEYS = ("camera_id", "image_width", "image_height", "coordinate_system")


# ---------------------------------------------------------------- 硬校验加载

def load_dets(path):
    """检测 CSV 契约硬校验（与 load_tracks 同级，PR #18 复审 §一.4）。

    - 缺必需列（含 timestamp_s）→ ValueError（生产端旧名 ts 不兼容）；
    - frame_id 非负整数（_strict_int，禁静默截断）；
    - 坐标/conf/timestamp_s 必须有限浮点；
    - 可选绑定列：整列一致；部分行缺失（有行填有行空）显式拒绝；
      整列缺失（v1.2 camera unbound）合法；
    - 退化框（x2<=x1 或 y2<=y1）在此**拒绝**：检测框退化说明生产端交付
      缺陷，不允许像轨迹观测那样计数剔除（复审 §一.4：非法记录显式
      拒绝，不静默剔除掩盖缺陷）。
    返回 (rows, meta)：rows 为 dict 列表；meta 为整列一致的绑定元数据。"""
    rows = []
    meta = {}
    bind_rows = {k: {"present": 0, "missing": 0} for k in BIND_KEYS}
    with open(path, encoding="utf-8") as f:
        reader = __import__("csv").DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("检测 CSV 无表头")
        missing_cols = [c for c in DET_REQUIRED if c not in reader.fieldnames]
        if missing_cols:
            raise ValueError(
                f"检测 CSV 缺少必需列 {missing_cols}（契约 v1.2 必需 "
                f"{list(DET_REQUIRED)}；生产端旧字段 ts 与 timestamp_s 不兼容）")
        for i, r in enumerate(reader):
            for k in BIND_KEYS:
                v = r.get(k)
                if v in (None, ""):
                    bind_rows[k]["missing"] += 1
                    continue
                bind_rows[k]["present"] += 1
                if k not in meta:
                    meta[k] = v
                elif meta[k] != v:
                    raise ValueError(
                        f"检测绑定元数据列 {k} 整列不一致: 首行={meta[k]!r} "
                        f"第{i + 1}行={v!r}（禁止以首行掩盖冲突）")
            try:
                fi = int(r["frame_id"])
            except ValueError:
                raise ValueError(f"检测 CSV 第{i + 1}行: frame_id 非整数 {r['frame_id']!r}")
            if fi < 0:
                raise ValueError(f"检测 CSV 第{i + 1}行: 非法 frame_id {fi}")
            vals = {}
            for c in ("x1", "y1", "x2", "y2", "conf", "timestamp_s"):
                try:
                    vals[c] = float(r[c])
                except (TypeError, ValueError):
                    raise ValueError(
                        f"检测 CSV 第{i + 1}行: 列 {c} 非数值 {r[c]!r}")
                if not math.isfinite(vals[c]):
                    raise ValueError(
                        f"检测 CSV 第{i + 1}行: 列 {c} 非有限值 {r[c]!r}")
            if vals["x2"] <= vals["x1"] or vals["y2"] <= vals["y1"]:
                raise ValueError(
                    f"检测 CSV 第{i + 1}行: 退化检测框 x1={vals['x1']} y1={vals['y1']} "
                    f"x2={vals['x2']} y2={vals['y2']}（x2>x1 且 y2>y1 为交付"
                    f"契约要求，退化框为生产端缺陷，显式拒绝而非静默剔除）")
            rows.append({"frame_id": fi, **vals})
    for k, c in bind_rows.items():
        if c["present"] and c["missing"]:
            raise ValueError(
                f"检测绑定元数据列 {k} 部分行缺失（{c['present']} 行有值 / "
                f"{c['missing']} 行空）：请整列填写或整列移除，禁止部分行缺失")
    return rows, meta


# ---------------------------------------------------------------- 窗口密度聚合

def window_density(density, valid_frames):
    """统一窗口密度计算路径（复审 P0.1）：直接聚合 occupancy 输出的
    逐帧可靠物理分子，**禁止**从图像人数（assigned）重算。

    density：_density_for_zone 输出（须含 reliable/assigned_frame_counts）。
    valid_frames：窗口内有效帧列表（空列表 → None）。

    返回 {"mean_per_m2", "peak_per_m2", "degraded_lower_bound",
          "scoring_eligible", "reason"}：
    - 几何不可用/无面积 → 全 None + 原 reason；
    - 窗口真实有效空场（assigned=0）→ 0.0（真实零值）；
    - 窗口内观测全部被排除（assigned>0 且 reliable=0）→ None +
      numerator_insufficient（不冒充真实空场）；
    - 部分排除且保留可靠观测 → 给出密度但 degraded_lower_bound=true
      （下界属性，不冒充完整区域密度），且 scoring_eligible=false
      （正式完整密度可靠性不足不得进入 CSI 评分）；
    - 无排除 → scoring_eligible = physical_ok。
    """
    vf = list(valid_frames)
    # 原因码分层（终审）：几何原因（标定/投影/域）可继承全片状态；
    # 分子可靠性（numerator_insufficient / partial_exclusion_lower_bound）
    # 与覆盖（low_window_coverage）原因必须按**当前窗口实际状态**确定，
    # 不得把全片分子原因照搬到真实有效空场窗口。
    geom = ("calibration_invalid", "binding_mismatch",
            "not_measured_calibration", "debug_overlapped_roi",
            "roi_projection_singular", "no_calibration_domain",
            "roi_extends_beyond_calibration_domain")
    reason = density.get("reason")
    if reason is not None and not reason.startswith(geom):
        reason = None
    base = {"mean_per_m2": None, "peak_per_m2": None,
            "degraded_lower_bound": False, "scoring_eligible": False,
            "reason": reason}
    if not vf:
        return base
    # 计算使用未提前舍入的正有限面积（复审 P0.2），展示层才舍入
    area = density.get("area_m2_unrounded")
    if area is None or not math.isfinite(area) or area <= 0 \
            or density.get("reliable_frame_counts") is None:
        return base
    elig = density["reliable_frame_counts"]
    asg = density.get("assigned_frame_counts") or {}
    w_elig = sum(elig.get(str(f), 0) for f in vf)
    w_asg = sum(asg.get(str(f), 0) for f in vf)
    if w_asg > 0 and w_elig == 0:
        base["reason"] = "numerator_insufficient"
        return base
    mean_c = w_elig / len(vf)
    peak_c = max((elig.get(str(f), 0) for f in vf), default=0)
    base["mean_per_m2"] = round(mean_c / area, 6)
    base["peak_per_m2"] = round(peak_c / area, 6)
    base["degraded_lower_bound"] = (w_asg - w_elig) > 0
    base["scoring_eligible"] = bool(density.get("physical_ok")
                                    and not base["degraded_lower_bound"])
    if base["degraded_lower_bound"]:
        base["reason"] = "partial_exclusion_lower_bound"
    return base


def apply_window_scoring_gate(wd, valid_frame_coverage, coverage_min):
    """综合窗口评分资格门控（复审 P0.2）：区分密度**局部可靠资格**
    （local_eligible，仅密度自身门控）与**综合窗口评分资格**
    （scoring_eligible，叠加窗口级低覆盖门控）。低覆盖窗口不得仅凭
    密度局部资格进入 CSI（M4 综合门控前的 M1 侧语义防冲突）。
    """
    wd = dict(wd)
    wd["local_eligible"] = wd["scoring_eligible"]
    if wd["local_eligible"] and valid_frame_coverage is not None \
            and valid_frame_coverage < coverage_min:
        wd["scoring_eligible"] = False
        wd["reason"] = "low_window_coverage"
    return wd


# ---------------------------------------------------------------- 主计算

def compute_occupancy(dets, zones, fps, n_frames=None, frame_status=None,
                      calibration=None, zones_meta=None, det_meta=None,
                      image_size=None, window_frames=None):
    """检测层区域人数与物理密度（两套人数口径中的检测口径）。

    返回 JSON 友好 dict：
    - zones[z]：det_persons、frames_with_det、occupancy（mean/peak 仅有效帧，
      空场为 0、无有效帧为 None）、density（physical_ok 门控，含分子排除
      原因计数）、area_m2；
    - outside / global：全局对账（det_persons == 区域之和 + 区外）；
    - quality：退化/截断/歧义/标定分辨率失配计数与 ROI 投影奇异名单；
    - valid_frame_coverage、det_coverage（无人工 GT 恒 "N/A"）；
    - windows：可选 window_frames 分窗统计（同口径，仅有效帧）。
    """
    if fps <= 0 or not math.isfinite(fps):
        raise ValueError(f"fps 必须为正有限值: {fps}")
    if n_frames is not None:
        n_frames = zm._strict_int("n_frames", n_frames)
        if n_frames < 0:
            raise ValueError(f"n_frames 必须 ≥ 0: {n_frames}")
    if window_frames is not None:
        window_frames = zm._strict_int("window_frames", window_frames)
        if window_frames < 1:
            raise ValueError(f"window_frames 必须 ≥ 1: {window_frames}")
    frame_status = frame_status or {}
    det_meta = det_meta or {}
    zones_meta = dict(zones_meta or {"mode": zm.FORMAL, "overlapped": []})
    zones_meta.setdefault("mode", zm.FORMAL)
    zones_meta.setdefault("overlapped", [])
    zones_meta.setdefault("camera_id", None)
    zones_meta.setdefault("coordinate_system", None)
    zones_meta.setdefault("pixel_scale_track_to_calib", None)
    if dets and n_frames is None:
        n_frames = max(r["frame_id"] for r in dets) + 1
    if n_frames is None:
        n_frames = 0

    # 标定绑定校验（与 zone_metrics_v1.compute 同一套语义，det_meta 换
    # track_meta；正式实测标定下数据须能验证相机/分辨率/坐标系绑定）。
    calib = calibration
    binding_reasons = []
    coord_scale = zones_meta["pixel_scale_track_to_calib"] or 1.0
    if calib and calib.valid and calib.source == zm.CALIB_MEASURED \
            and zones_meta["mode"] == zm.FORMAL:
        d_cam = det_meta.get("camera_id")
        z_cam = zones_meta["camera_id"]
        if d_cam and z_cam and d_cam != z_cam:
            binding_reasons.append(
                f"检测与区域声明的 camera_id 相互冲突: 检测={d_cam} 区域={z_cam}")
        cam = d_cam or z_cam
        if not cam:
            binding_reasons.append(
                "数据未声明 camera_id（检测列与区域文件均无），绑定无法验证")
        elif calib.camera_id and cam != calib.camera_id:
            binding_reasons.append(
                f"camera_id 不一致: 数据={cam} 标定={calib.camera_id}")
        if calib.image_size:
            cw, ch = calib.image_size
            dw, dh = det_meta.get("image_width"), det_meta.get("image_height")
            if dw is None or dh is None:
                binding_reasons.append(
                    "检测未声明 image_width/image_height，分辨率绑定无法验证")
            else:
                try:
                    ok_res = (abs(int(dw) * coord_scale - cw) < 1e-6
                              and abs(int(dh) * coord_scale - ch) < 1e-6)
                except (TypeError, ValueError):
                    ok_res = False
                if not ok_res:
                    binding_reasons.append(
                        f"图像分辨率不一致: 检测={dw}x{dh}（标定像素=系数×"
                        f"检测像素，系数 {coord_scale}）标定={cw}x{ch}")
        d_cs = det_meta.get("coordinate_system")
        z_cs = zones_meta.get("coordinate_system")
        if d_cs and z_cs and d_cs != z_cs:
            binding_reasons.append(
                f"检测与区域声明的 coordinate_system 相互冲突: 检测={d_cs} 区域={z_cs}")
        cs = d_cs or z_cs
        if not cs:
            binding_reasons.append(
                "数据未声明 coordinate_system（检测列与区域文件均无），坐标系绑定无法验证")
        elif calib.coordinate_system and cs != calib.coordinate_system:
            binding_reasons.append(
                f"坐标系不一致: 数据={cs} 标定={calib.coordinate_system}")

    quality = {
        "dropped_degenerate_boxes": 0,
        "ambiguous_assignments": 0,
        "truncated_box_observations": 0,
        "calibration_resolution_mismatch_observations": 0,
        "roi_projection_singular": [],
    }

    # 帧有效性
    n_valid = n_missing = n_invalid = 0
    for f in range(n_frames):
        s = frame_status.get(f, zm.VALID)
        if s == zm.VALID:
            n_valid += 1
        elif s == zm.MISSING:
            n_missing += 1
        elif s == zm.INVALID:
            n_invalid += 1
        else:
            raise ValueError(f"未知帧状态: {s!r}")
    valid_frames = [f for f in range(n_frames)
                    if frame_status.get(f, zm.VALID) == zm.VALID]
    coverage = round(n_valid / n_frames, 6) if n_frames else None

    # 截断判定的图像边界（检测坐标空间）：显式 image_size 优先，
    # 其次绑定列，最后标定分辨率按 coord_scale 换算。
    bounds = None
    if image_size is not None:
        w, h = image_size
        bounds = (float(w), float(h))
    elif det_meta.get("image_width") and det_meta.get("image_height"):
        bounds = (float(det_meta["image_width"]), float(det_meta["image_height"]))
    elif calib and calib.valid and calib.image_size:
        w, h = calib.image_size
        bounds = (w / coord_scale, h / coord_scale)

    # 区域归属（与轨迹同口径：框底边中点 + 先声明先赢）
    counts = {z.name: defaultdict(int) for z in zones}
    frames_with_det = {z.name: set() for z in zones}
    outside = 0
    n_rows = 0
    for r in dets:
        if frame_status.get(r["frame_id"], zm.VALID) != zm.VALID:
            continue    # 无效帧观测不参与统计（帧有效性以 frame_status 为准）
        n_rows += 1
        px, py = (r["x1"] + r["x2"]) / 2.0, r["y2"]
        z, nhits = zm.assign_zone_v1(px, py, zones)
        if nhits > 1:
            quality["ambiguous_assignments"] += 1
        truncated = False
        if bounds is not None:
            bw, bh = bounds
            if r["x1"] < -_EPS or r["y1"] < -_EPS \
                    or r["x2"] > bw + _EPS or r["y2"] > bh + _EPS:
                quality["calibration_resolution_mismatch_observations"] += 1
            truncated = (r["x1"] <= 0 or r["y1"] <= 0
                         or r["x2"] >= bw or r["y2"] >= bh)
            if truncated:
                quality["truncated_box_observations"] += 1
            r["_truncated"] = truncated
        if z == zm.OUTSIDE:
            outside += 1
            continue
        counts[z][r["frame_id"]] += 1
        frames_with_det[z].add(r["frame_id"])

    # 物理口径：ROI 地面投影（分母）与投影有效域检查。
    # 与 zone_metrics_v1.compute 完全同构（第二批A 奇异线检查）：分母
    # 符号跨越或接近零的区域物理面积及密度不可用。
    area_m2_raw = {}
    ground_polys = {}
    if calib and calib.valid and not binding_reasons:
        h2 = calib.homography[2]
        for z in zones:
            pts = []
            w_vals = []
            ok = True
            for px, py in z.polygon:
                uc, vc = px * coord_scale, py * coord_scale
                gx, gy, finite = calib.image_to_ground(uc, vc)
                w_vals.append(h2[0] * uc + h2[1] * vc + h2[2])
                if not finite:
                    ok = False
                    break
                pts.append((gx, gy))
            if ok:
                wmax = max(abs(w) for w in w_vals)
                rel = 1e-6
                near_zero = any(abs(w) < rel * wmax for w in w_vals)
                sign_flip = (min(w_vals) < -rel * wmax
                             and max(w_vals) > rel * wmax)
                if wmax < _EPS or near_zero or sign_flip:
                    ok = False
            if ok:
                _a = zm.polygon_area(pts)
                if not math.isfinite(_a) or _a <= 0:
                    ok = False    # 正有限面积校验：退化/非有限面积不可用
            if ok:
                area_m2_raw[z.name] = _a
                ground_polys[z.name] = pts
            else:
                quality["roi_projection_singular"].append(z.name)
    overlapped = set(zones_meta["overlapped"])

    # 标定有效地面域：GCP 地面点的凸包（经核验的校准有效范围，复审
    # P0.1 保守规则）：**完整 ROI 必须整个位于域内**，否则该区域完整
    # 物理密度一律 None 并记录原因；未来若计算裁剪子区域密度，须单独
    # 登记其范围/面积/人数，不得冒充完整区域密度。GCP 不足 3 个、含
    # 非有限点或包退化 → 域不可用，正式物理密度不得输出。
    def _convex_hull(points):
        pts = sorted(set(points))
        if len(pts) < 3:
            return None
        def cross(o, a, b):
            return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
        lower = []
        for p in pts:
            while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)
        upper = []
        for p in reversed(pts):
            while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)
        hull = lower[:-1] + upper[:-1]
        return hull if len(hull) >= 3 else None

    gcp_hull = None
    if calib and calib.valid and calib.gcp:
        pts = [(gx, gy) for (_, _), (gx, gy) in calib.gcp]
        if all(math.isfinite(c) for p in pts for c in p):
            gcp_hull = _convex_hull(pts)
            if gcp_hull is not None and zm.polygon_area(gcp_hull) <= _EPS:
                gcp_hull = None
    domain_available = gcp_hull is not None
    # 区域是否完整位于标定有效域内（边界含入）
    zone_in_domain = {}
    if domain_available:
        for name, poly in ground_polys.items():
            zone_in_domain[name] = all(
                zm.point_in_polygon(gx, gy, gcp_hull) for gx, gy in poly)

    def _density_for_zone(z):
        # 三层质量语义（复审 P0.1）：geometric_ok=标定几何可用（面积投影
        # 成功 ∧ 校准域可用 ∧ 完整 ROI 位于域内 ∧ 非重叠调试区 ∧ 标定有效
        # ∧ 绑定通过）；numerator_ok=分子可靠性（截断/不可映射观测全部排除
        # 时 False，真实空场/无排除为 True，几何不可用时 None）；
        # scoring_eligible=正式完整密度可进入 CSI 评分（physical_ok ∧
        # numerator_ok ∧ 非降级下界）。密度 reason 按层分级记录。
        reason = None
        if not calib or not calib.valid:
            reason = "calibration_invalid" + (
                f": {calib.invalid_reason}" if calib else "")
        elif binding_reasons:
            reason = "binding_mismatch: " + "; ".join(binding_reasons)
        elif calib.source != zm.CALIB_MEASURED:
            reason = "not_measured_calibration"
        elif z.name in overlapped:
            reason = "debug_overlapped_roi"
        elif z.name not in area_m2_raw:
            reason = "roi_projection_singular"
        elif not domain_available:
            reason = "no_calibration_domain"
        elif not zone_in_domain.get(z.name, False):
            reason = "roi_extends_beyond_calibration_domain"
        geometric_reasons = ("calibration_invalid", "binding_mismatch",
                             "roi_projection_singular",
                             "no_calibration_domain",
                             "roi_extends_beyond_calibration_domain")
        geometric_ok = (reason is None
                        or (reason is not None
                            and not reason.startswith(geometric_reasons)))
        physical_ok = reason is None
        out = {"physical_ok": physical_ok,
               "geometric_ok": geometric_ok,
               "numerator_ok": None,
               "scoring_eligible": False,
               "area_m2": round(area_m2_raw[z.name], 6)
               if z.name in area_m2_raw else None,
               "area_m2_unrounded": area_m2_raw.get(z.name),
               "mean_per_m2": None, "peak_per_m2": None,
               "reliable_frame_counts": None,
               "assigned_frame_counts": None,
               "degraded_lower_bound": False,
               "excluded_from_numerator": 0, "exclusion_reasons": {},
               "domain_available": domain_available,
               "reason": reason}
        if not geometric_ok:
            return out
        # 分子可靠性条件（复审 P0.1）：落脚点可靠 = 非截断框（贴边截断的
        # 落脚点未必是真实脚部可见位置，几何投影落入区域 ≠ 实际脚部可见）
        # ∧ 投影有限 ∧ 地面投影在本区地面多边形内 ∧ 在校准有效域内。
        # 无法可靠映射的观测按原因排除并计数；人数统计口径不变。
        # 若全部被排除（分子可靠性不足），密度输出降级为 None（reason
        # numerator_insufficient），**不得将全部排除观测误判为真实空场**。
        elig = defaultdict(int)
        assigned = defaultdict(int)
        reasons = defaultdict(int)
        assigned_valid = 0
        for r in dets:
            if frame_status.get(r["frame_id"], zm.VALID) != zm.VALID:
                continue
            px, py = (r["x1"] + r["x2"]) / 2.0, r["y2"]
            zz, _ = zm.assign_zone_v1(px, py, zones)
            if zz != z.name:
                continue
            assigned_valid += 1
            assigned[r["frame_id"]] += 1
            if r.get("_truncated"):
                reasons["truncated_unreliable_footpoint"] += 1
                continue
            gx, gy, finite = calib.image_to_ground(px * coord_scale,
                                                   py * coord_scale)
            if not finite:
                reasons["projection_non_finite"] += 1
                continue
            if not zm.point_in_polygon(gx, gy, ground_polys[z.name]):
                reasons["outside_zone_ground_domain"] += 1
                continue
            if not zm.point_in_polygon(gx, gy, gcp_hull):
                reasons["outside_calibration_domain"] += 1
                continue
            elig[r["frame_id"]] += 1
        out["excluded_from_numerator"] = sum(reasons.values())
        out["exclusion_reasons"] = dict(reasons)
        out["reliable_frame_counts"] = {str(f): elig[f] for f in sorted(elig)}
        out["assigned_frame_counts"] = {str(f): assigned[f]
                                        for f in sorted(assigned)}
        if n_valid == 0:
            return out    # 无有效帧：密度不可评估（与人数口径一致）
        if assigned_valid > 0 and sum(elig.values()) == 0:
            out["reason"] = "numerator_insufficient"
            out["numerator_ok"] = False
            return out    # 分子可靠性不足：降级 None，非真实空场
        out["numerator_ok"] = True
        area = area_m2_raw[z.name]
        mean_c = sum(elig.get(f, 0) for f in valid_frames) / n_valid
        peak_c = max((elig.get(f, 0) for f in valid_frames), default=0)
        out["mean_per_m2"] = round(mean_c / area, 6)
        out["peak_per_m2"] = round(peak_c / area, 6)
        out["degraded_lower_bound"] = out["excluded_from_numerator"] > 0
        out["scoring_eligible"] = (physical_ok
                                   and not out["degraded_lower_bound"])
        return out

    zone_out = {}
    zone_sum = 0
    for z in zones:
        det_persons = sum(counts[z.name].values())
        zone_sum += det_persons
        if n_valid == 0:
            mean_occ = peak = None    # 无有效帧：不可评估，禁止 0 冒充
        else:
            mean_occ = round(sum(counts[z.name].get(f, 0) for f in valid_frames)
                               / n_valid, 6)
            peak = max((counts[z.name].get(f, 0) for f in valid_frames),
                       default=0)
        zone_out[z.name] = {
            "det_persons": det_persons,
            "frames_with_det": len(frames_with_det[z.name]),
            "frame_counts": {str(f): counts[z.name][f]
                             for f in sorted(counts[z.name])},
            "occupancy": {
                "mean_per_frame_valid": mean_occ,
                "peak": peak,
                "valid_frame_coverage": coverage,
                "frames_valid": n_valid,
                "frames_missing": n_missing,
                "frames_invalid": n_invalid,
            },
            "density": _density_for_zone(z),
        }

    out = {
        "zones": zone_out,
        "outside": {"det_persons": outside},
        "global": {
            "det_persons": n_rows,
            "zone_sum": zone_sum,
            "reconciles": n_rows == zone_sum + outside,
        },
        "quality": quality,
        "n_frames": n_frames,
        "valid_frame_coverage": coverage,
        "det_coverage": "N/A",   # 无人工 GT：口径上不可用（非数据缺失）
    }

    if window_frames:
        windows = []
        for s in range(0, n_frames, window_frames):
            e = min(s + window_frames, n_frames)
            vf = [f for f in range(s, e)
                  if frame_status.get(f, zm.VALID) == zm.VALID]
            w = {"frame_start": s, "frame_end": e - 1, "frames_valid": len(vf)}
            if vf:
                w["valid_frame_coverage"] = round(len(vf) / (e - s), 6)
                w["zones"] = {}
                for z in zones:
                    zz = {"mean_per_frame_valid": round(
                              sum(counts[z.name].get(f, 0) for f in vf)
                              / len(vf), 6),
                          "peak": max((counts[z.name].get(f, 0) for f in vf),
                                      default=0)}
                    zz["density"] = window_density(
                        zone_out[z.name]["density"], vf)
                    zz["density"]["local_eligible"] = zz["density"][
                        "scoring_eligible"]
                    w["zones"][z.name] = zz
            else:
                w["valid_frame_coverage"] = 0.0
                w["zones"] = None    # 无有效帧：不可评估
            windows.append(w)
        out["windows"] = windows
    return out
