# -*- coding: utf-8 -*-
"""区域指标模块 v1（2026-11-25，第二批A：空间与尺度基础）。

在 v0.2 口径之上扩展，**不改动 v0.2 模块**（`zone_metrics.py` 与其 14 个手算用例
保持冻结，历史结果可复现）。v0.2 与 v1 的人员位置口径不同（框中心 vs 落脚点），
两版指标**禁止直接混用**；像素密度仅为调试指标，不得当作物理密度。

新能力（复审"第二批A"范围）：
1. 空间结构：多边形 ROI（保留矩形兼容入口）、开放/通道两类空间、瓶颈附加属性；
   边界点归属包容、相邻/重叠区域按文件顺序"先声明先赢"且记录歧义计数、
   无效多边形（顶点不足/零面积/自相交）加载期显式拒绝。
2. 人员位置：检测框底边中心为近似地面落脚点（`position_mode="footpoint"`，v1 默认），
   保留框中心口径（`"center"`）供对照；图像截断的框给出质量标记
   （需标定提供图像分辨率；无标定时该标记不可用）。
3. 尺度标定接口：陈主责生成与误差核验，本模块只消费（参数约定见
   docs/区域指标v1空间尺度接口.md）：标定版本、相机/节点标识、图像分辨率与
   坐标系、地面控制点（米）、单应性矩阵及转换方向、独立核验点误差、
   有效性及失效原因。初期允许合成标定。缺矩阵但有 ≥4 组 GCP 时可用 DLT 求解。
4. 物理指标：ROI 物理面积（m²， shoelace 公式作用于地面坐标）与物理密度
   （人/m²）。标定无效/缺失时输出人数与相对指标，物理密度输出空值并附失效原因；
   正式 CSI 与绝对速度同样不可用（速度在第二批B实现）。
5. 轨迹与数据质量：(track_id, frame_id) 重复行保留首条并计数；退化检测框剔除
   并计数；异常时间戳（非有限/负值）不用作停留端点并计数，时间戳不可用段落回退
   帧数/fps 并计数；无效帧观测整体剔除（同 v0.2）；视频首尾截断在事件分类中体现。
6. 事件分类契约（供第二批B流量计算）：每个驻留段的进入/离开事件分类——
   confirmed（段边界另一侧有他区/区外观测，真实跨界）、appearance（窗口首帧出现，
   可能本来就在内）、disappearance（窗口末帧消失，可能仍在内）、gap（同区中断
   拆分，可能从未离开）。轨迹出现/终止不直接等价于真实进出。
   全窗口无有效帧时任何计数 0 仅表示"未记录到有效事件"，不证明现场真实次数为 0。

输入（轨迹与帧状态接口与 v0.2 冻结接口一致）:
    tracks CSV: frame_id, timestamp_s, track_id, x1, y1, x2, y2, conf
    zones JSON（v1）: {"zones":[{"name","type":"open|corridor","bottleneck":false,
                                "polygon":[[x,y],...]} 或 {"x1","y1","x2","y2"}, ...]}
                      兼容 v0.2 的裸矩形列表（type 默认 open，口径 center 与否由
                      position_mode 决定）
    frame_status CSV（可选）: frame_id,status  (status ∈ valid/missing/invalid)
    calibration JSON（可选）: 见 docs/区域指标v1空间尺度接口.md

确定性: 纯标准库实现，同一输入输出完全一致，供手算/合成用例逐位比对。
"""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
import statistics

OUTSIDE = "__outside__"
VALID, MISSING, INVALID = "valid", "missing", "invalid"
FOOTPOINT, CENTER = "footpoint", "center"
ZONE_TYPES = ("open", "corridor")
EVENT_CONFIRMED, EVENT_APPEARANCE, EVENT_DISAPPEARANCE, EVENT_GAP = (
    "confirmed", "appearance", "disappearance", "gap")
_EPS = 1e-9


# ---------------------------------------------------------------- 几何基元

def _cross(ax, ay, bx, by):
    return ax * by - ay * bx


def _on_segment(px, py, ax, ay, bx, by):
    """点是否在线段 ab 上（含端点，容差 _EPS）。"""
    if abs(_cross(bx - ax, by - ay, px - ax, py - ay)) > _EPS:
        return False
    return (min(ax, bx) - _EPS <= px <= max(ax, bx) + _EPS
            and min(ay, by) - _EPS <= py <= max(ay, by) + _EPS)


def _segments_intersect(a1, a2, b1, b2):
    """两线段是否相交（含共点）。用于自相交检测。"""
    d1 = _cross(b2[0] - b1[0], b2[1] - b1[1], a1[0] - b1[0], a1[1] - b1[1])
    d2 = _cross(b2[0] - b1[0], b2[1] - b1[1], a2[0] - b1[0], a2[1] - b1[1])
    d3 = _cross(a2[0] - a1[0], a2[1] - a1[1], b1[0] - a1[0], b1[1] - a1[1])
    d4 = _cross(a2[0] - a1[0], a2[1] - a1[1], b2[0] - a1[0], b2[1] - a1[1])
    if ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
       ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS)):
        return True
    return (_on_segment(*a1, *b1, *b2) or _on_segment(*a2, *b1, *b2)
            or _on_segment(*b1, *a1, *a2) or _on_segment(*b2, *a1, *a2))


def point_in_polygon(px, py, poly):
    """射线法 + 边界包容：点在边上（含顶点）记为属于该多边形。"""
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if _on_segment(px, py, ax, ay, bx, by):
            return True
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > py) != (yj > py):
            x_in = (xj - xi) * (py - yi) / (yj - yi) + xi
            if px < x_in:
                inside = not inside
        j = i
    return inside


def polygon_area(poly):
    """鞋带公式面积（不退化时恒为正，调用方保证）。"""
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _polygon_self_intersects(poly):
    n = len(poly)
    edges = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            # 相邻边共享顶点，跳过
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            if _segments_intersect(edges[i][0], edges[i][1], edges[j][0], edges[j][1]):
                return True
    return False


# ---------------------------------------------------------------- 区域

class Zone:
    __slots__ = ("name", "zone_type", "bottleneck", "polygon")

    def __init__(self, name, zone_type, bottleneck, polygon):
        self.name = name
        self.zone_type = zone_type
        self.bottleneck = bool(bottleneck)
        self.polygon = polygon


def _validate_polygon(name, poly):
    if len(poly) < 3:
        raise ValueError(f"区域 {name}: 多边形顶点不足 3 个")
    uniq = []
    for p in poly:
        if not all(math.isfinite(c) for c in p):
            raise ValueError(f"区域 {name}: 多边形顶点含非有限坐标 {p}")
        if p not in uniq:
            uniq.append(p)
    if len(uniq) < 3:
        raise ValueError(f"区域 {name}: 多边形有效顶点不足 3 个（存在重复顶点）")
    if polygon_area(uniq) <= _EPS:
        raise ValueError(f"区域 {name}: 多边形面积为零（顶点共线或退化）")
    if _polygon_self_intersects(uniq):
        raise ValueError(f"区域 {name}: 多边形自相交")


def load_zones_v1(path):
    """加载 v1 区域定义；兼容 v0.2 裸矩形列表。无效多边形加载期显式拒绝。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    entries = data["zones"] if isinstance(data, dict) else data
    seen = set()
    zones = []
    for z in entries:
        name = z["name"]
        if name in seen:
            raise ValueError(f"区域名重复: {name}")
        seen.add(name)
        ztype = z.get("type", "open")
        if ztype not in ZONE_TYPES:
            raise ValueError(f"区域 {name}: 未知空间类型 {ztype}（应为 open/corridor）")
        if "polygon" in z:
            poly = [(float(x), float(y)) for x, y in z["polygon"]]
            _validate_polygon(name, poly)
        else:
            x1, y1, x2, y2 = float(z["x1"]), float(z["y1"]), float(z["x2"]), float(z["y2"])
            if x2 - x1 <= _EPS or y2 - y1 <= _EPS:
                raise ValueError(f"区域 {name}: 矩形退化（x2<=x1 或 y2<=y1）")
            poly = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        zones.append(Zone(name, ztype, z.get("bottleneck", False), poly))
    return zones


def assign_zone_v1(px, py, zones):
    """按文件顺序"先声明先赢"；返回 (区域名, 命中区域数)。
    边界点包容；重叠/共界命中 >1 时归首个声明区域并记歧义。"""
    hits = [z for z in zones if point_in_polygon(px, py, z.polygon)]
    if not hits:
        return OUTSIDE, 0
    return hits[0].name, len(hits)


# ---------------------------------------------------------------- 尺度标定

class Calibration:
    __slots__ = ("version", "camera_id", "image_size", "homography",
                 "direction", "gcp", "verification", "valid", "invalid_reason")

    def __init__(self, version, camera_id, image_size, homography, direction,
                 gcp, verification, valid, invalid_reason):
        self.version = version
        self.camera_id = camera_id
        self.image_size = image_size            # (width, height) 或 None
        self.homography = homography            # 3x3 或 None
        self.direction = direction              # "image_to_ground"
        self.gcp = gcp
        self.verification = verification
        self.valid = valid
        self.invalid_reason = invalid_reason

    def image_to_ground(self, u, v):
        """像素 -> 地面（米）。调用方须先确认 valid；返回 (x_m, y_m, 有限)。"""
        h = self.homography
        den = h[2][0] * u + h[2][1] * v + h[2][2]
        if abs(den) < _EPS:
            return None, None, False
        x = (h[0][0] * u + h[0][1] * v + h[0][2]) / den
        y = (h[1][0] * u + h[1][1] * v + h[1][2]) / den
        return x, y, math.isfinite(x) and math.isfinite(y)


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _solve_linear(a, b):
    """高斯消元（部分主元）解 a x = b；a 为 n×n。奇异时返回 None。"""
    n = len(a)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < _EPS:
            return None
        m[col], m[piv] = m[piv], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))
        x[r] = s / m[r][r]
    return x


def _dlt_from_gcp(gcp):
    """由 ≥4 组 GCP（像素->米）求单应性（DLT，正规方程）。不足/退化返回 None。"""
    if len(gcp) < 4:
        return None
    rows = []
    for (u, v), (x, y) in gcp:
        rows.append([-u, -v, -1, 0, 0, 0, x * u, x * v, x])
        rows.append([0, 0, 0, -u, -v, -1, y * u, y * v, y])
    # 正规方程 (A^T A) h = 0 的最小特征向量不可纯 stdlib 稳定求得；
    # 采用固定尺度的线性化：令 h9 = 1（要求 h33 非零），解 8×8 最小二乘。
    ata = [[0.0] * 8 for _ in range(8)]
    atb = [0.0] * 8
    for r in rows:
        a8, b8 = r[:8], -r[8]
        for i in range(8):
            atb[i] += a8[i] * b8
            for j in range(8):
                ata[i][j] += a8[i] * a8[j]
    sol = _solve_linear(ata, atb)
    if sol is None:
        return None
    h = [sol[0:3], sol[3:6], sol[6:8] + [1.0]]
    return h if abs(_det3(h)) > _EPS else None


def load_calibration(path):
    """消费标定 JSON（契约见 docs/区域指标v1空间尺度接口.md）。
    结构缺失/矩阵退化/标记无效 → Calibration(valid=False, 原因)。"""
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    version = d.get("version")
    camera_id = d.get("camera_id")
    img = d.get("image_size") or {}
    image_size = (int(img["width"]), int(img["height"])) if img.get("width") else None
    gcp = [((float(p["image"][0]), float(p["image"][1])),
            (float(p["ground"][0]), float(p["ground"][1]))) for p in d.get("gcp", [])]
    verification = [(float(p.get("error_m", 0.0))) for p in d.get("verification", [])]
    homography = d.get("homography")
    if homography is not None:
        homography = [[float(c) for c in row] for row in homography]
        if len(homography) != 3 or any(len(r) != 3 for r in homography) \
                or not all(math.isfinite(c) for r in homography for c in r):
            return Calibration(version, camera_id, image_size, None, None, gcp,
                               verification, False, "单应性矩阵非 3×3 或含非有限元素")
        if abs(_det3(homography)) < _EPS:
            return Calibration(version, camera_id, image_size, None, None, gcp,
                               verification, False, "单应性矩阵退化（det≈0）")
    else:
        homography = _dlt_from_gcp(gcp)
        if homography is None:
            return Calibration(version, camera_id, image_size, None, None, gcp,
                               verification, False, "缺少单应性矩阵且 GCP 不足 4 组")
    if d.get("valid") is False:
        return Calibration(version, camera_id, image_size, homography,
                           d.get("homography_direction", "image_to_ground"), gcp,
                           verification, False, d.get("invalid_reason") or "标定文件标记为无效")
    if d.get("homography_direction", "image_to_ground") != "image_to_ground":
        return Calibration(version, camera_id, image_size, None, None, gcp,
                           verification, False, "不支持的转换方向（仅支持 image_to_ground）")
    return Calibration(version, camera_id, image_size, homography,
                       "image_to_ground", gcp, verification, True, None)


# ---------------------------------------------------------------- 输入加载

def load_tracks(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "frame_id": int(r["frame_id"]),
                "timestamp_s": float(r.get("timestamp_s", 0)),
                "track_id": int(r["track_id"]),
                "x1": float(r["x1"]), "y1": float(r["y1"]),
                "x2": float(r["x2"]), "y2": float(r["y2"]),
                "conf": float(r.get("conf", 0)),
            })
    return rows


def load_frame_status(path):
    status = {}
    if not path:
        return status
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = r["status"].strip()
            assert s in (VALID, MISSING, INVALID), f"未知帧状态: {s}"
            status[int(r["frame_id"])] = s
    return status


# ---------------------------------------------------------------- 主计算

def _position(r, mode):
    if mode == FOOTPOINT:
        return (r["x1"] + r["x2"]) / 2.0, r["y2"]
    return (r["x1"] + r["x2"]) / 2.0, (r["y1"] + r["y2"]) / 2.0


def nominal_dt(pairs):
    """轨迹名义帧间隔 = 有效时间戳差分中位数；回退 None。"""
    ts = sorted(t for _, t in pairs)
    if len(ts) < 2:
        return None
    dts = [b - a for a, b in zip(ts, ts[1:]) if b > a]
    return statistics.median(dts) if dts else None


def split_stay_segments(obs, interruption_frames):
    """同 v0.2 拆分规则：明确跨区必拆；同区缺席 >= interruption_frames 拆；
    缺席 1–2 帧不拆。返回 [(zone, [frames], end_reason), ...]，
    end_reason ∈ {None(跨区切换结束), EVENT_GAP(中断结束)}，供事件分类使用。"""
    segments = []
    cur_zone, cur_frames = obs[0][1], [obs[0][0]]
    for (pf, pz), (nf, nz) in zip(obs, obs[1:]):
        gap = nf - pf - 1
        if nz != pz:
            segments.append((cur_zone, cur_frames, None))
            cur_zone, cur_frames = nz, [nf]
        elif gap >= interruption_frames:
            segments.append((cur_zone, cur_frames, EVENT_GAP))
            cur_zone, cur_frames = nz, [nf]
        else:
            cur_frames.append(nf)
    segments.append((cur_zone, cur_frames, None))
    return segments


def compute(tracks, zones, fps, n_frames=None, frame_status=None,
            calibration=None, position_mode=FOOTPOINT, interruption_frames=3):
    """返回 (frame_rows, track_rows, summary_rows, zone_names, quality)。
    所有非有限指标一律置 None 并计数，校验器同时拒绝 NaN/inf 漏报。"""
    frame_status = frame_status or {}
    calib = calibration
    quality = {
        "position_mode": position_mode,
        "dropped_duplicate_rows": 0,
        "dropped_invalid_frame_rows": 0,
        "dropped_degenerate_boxes": 0,
        "observations_bad_ts": 0,
        "dwell_fallback_fps_segments": 0,
        "ambiguous_assignments": 0,
        "truncated_box_observations": 0,
        "calibration_valid": bool(calib and calib.valid),
        "calibration_invalid_reason": calib.invalid_reason if calib else "no_calibration",
        "zones_total": len(zones),
        "segments_total": 0,
        "segments_confirmed_boundary": 0,
        "segments_appearance": 0,
        "segments_disappearance": 0,
        "segments_gap_split": 0,
    }
    if position_mode not in (FOOTPOINT, CENTER):
        raise ValueError(f"未知位置口径: {position_mode}")
    zone_names = [z.name for z in zones]
    if n_frames is None:
        hi = max((r["frame_id"] for r in tracks), default=-1)
        hi = max(hi, max(frame_status.keys(), default=-1))
        n_frames = hi + 1

    occ = defaultdict(lambda: defaultdict(int))
    obs_of = defaultdict(list)      # track -> [(frame, zone, ts_good, truncated)]
    seen_tf = set()
    last_ts = {}
    for r in tracks:
        tid, fi = r["track_id"], r["frame_id"]
        key = (tid, fi)
        if key in seen_tf:
            quality["dropped_duplicate_rows"] += 1
            continue
        seen_tf.add(key)
        if frame_status.get(fi, VALID) != VALID:
            quality["dropped_invalid_frame_rows"] += 1
            continue
        if not all(math.isfinite(v) for v in (r["x1"], r["y1"], r["x2"], r["y2"])) \
                or r["x2"] - r["x1"] <= _EPS or r["y2"] - r["y1"] <= _EPS:
            quality["dropped_degenerate_boxes"] += 1
            continue
        ts = r["timestamp_s"]
        ts_good = math.isfinite(ts) and ts >= 0
        if not ts_good:
            quality["observations_bad_ts"] += 1
        elif tid in last_ts and ts < last_ts[tid]:
            quality["observations_bad_ts"] += 1      # 时间戳倒序，仅计数，仍可用
        if ts_good:
            last_ts[tid] = max(last_ts.get(tid, ts), ts)
        px, py = _position(r, position_mode)
        z, nhits = assign_zone_v1(px, py, zones)
        if nhits > 1:
            quality["ambiguous_assignments"] += 1
        truncated = False
        if calib and calib.valid and calib.image_size:
            w, h = calib.image_size
            truncated = r["x1"] <= 0 or r["y1"] <= 0 or r["x2"] >= w or r["y2"] >= h
            if truncated:
                quality["truncated_box_observations"] += 1
        occ[fi][z] += 1
        obs_of[tid].append((fi, z, ts if ts_good else None, truncated))

    dt_of = {}
    ts_of = {}
    for tid, obs in obs_of.items():
        ts_of[tid] = {f: t for f, _, t, _ in obs if t is not None}
        dt_of[tid] = nominal_dt([(f, t) for f, t in ts_of[tid].items()])

    def dwell_s(tid, seg_frames):
        dt = dt_of.get(tid)
        ts = ts_of.get(tid, {})
        t0, t1 = ts.get(seg_frames[0]), ts.get(seg_frames[-1])
        if dt and t0 is not None and t1 is not None and t1 >= t0:
            return (t1 - t0) + dt
        quality["dwell_fallback_fps_segments"] += 1
        return len(seg_frames) / fps

    track_rows = []   # (tid, zone, frames, dwell, entered, exited, start, end, enter_class, exit_class)
    enter_cnt = defaultdict(int)
    exit_cnt = defaultdict(int)
    enter_cls = defaultdict(lambda: defaultdict(int))
    exit_cls = defaultdict(lambda: defaultdict(int))
    for tid in sorted(obs_of):
        obs = sorted(obs_of[tid])
        seq = [(f, z) for f, z, _, _ in obs]
        segs = split_stay_segments(seq, interruption_frames)
        for idx, (z, seg_frames, end_reason) in enumerate(segs):
            quality["segments_total"] += 1
            start_reason = segs[idx - 1][2] if idx > 0 else None
            # 进入分类：首段（首帧或前史不可知）= appearance（不确定）；
            # 前段以中断结束 = gap（同区中断重现，可能从未离开）；
            # 前段以跨区结束 = confirmed（明确观测到的跨界）。
            if idx == 0:
                enter_kind = EVENT_APPEARANCE
            elif start_reason == EVENT_GAP:
                enter_kind = EVENT_GAP
            else:
                enter_kind = EVENT_CONFIRMED
            # 离开分类：末段（窗口内终止，含遮挡终止与视频末尾截断）= disappearance
            # （不确定）；本段以中断结束 = gap；以跨区结束 = confirmed。
            if idx == len(segs) - 1:
                exit_kind = EVENT_DISAPPEARANCE
            elif end_reason == EVENT_GAP:
                exit_kind = EVENT_GAP
            else:
                exit_kind = EVENT_CONFIRMED
            d = dwell_s(tid, seg_frames)
            track_rows.append([tid, z, len(seg_frames), round(d, 6), 1, 1,
                               seg_frames[0], seg_frames[-1], enter_kind, exit_kind])
            if z in zone_names:
                enter_cnt[z] += 1
                exit_cnt[z] += 1
                enter_cls[z][enter_kind] += 1
                exit_cls[z][exit_kind] += 1

    # 段级质量统计（按进入类计数，避免双计）
    for row in track_rows:
        k = row[8]
        quality[{"confirmed": "segments_confirmed_boundary",
                 "appearance": "segments_appearance",
                 "disappearance": "segments_disappearance",
                 "gap": "segments_gap_split"}[k]] += 1

    frame_rows = []
    max_occ = defaultdict(int)
    sum_occ = defaultdict(int)
    n_valid = n_missing = n_invalid = 0
    for fi in range(n_frames):
        st = frame_status.get(fi, VALID)
        row = [fi]
        for z in zone_names:
            if st == VALID:
                c = occ[fi].get(z, 0)
                if not math.isfinite(c):
                    c = None
                row.append(c)
                if c is not None:
                    max_occ[z] = max(max_occ[z], c)
                    sum_occ[z] += c
            else:
                row.append(None)
        frame_rows.append(row)
        if st == VALID:
            n_valid += 1
        elif st == MISSING:
            n_missing += 1
        else:
            n_invalid += 1

    # 物理尺度：地面坐标多边形面积
    area_m2 = {}
    if calib and calib.valid:
        for z in zones:
            pts = []
            ok = True
            for u, v in z.polygon:
                x, y, finite = calib.image_to_ground(u, v)
                if not finite:
                    ok = False
                    break
                pts.append((x, y))
            area_m2[z.name] = round(polygon_area(pts), 6) if ok else None

    summary_rows = []
    for z in zones:
        area_px = round(polygon_area(z.polygon), 6)
        if n_valid == 0:
            mx = mean_occ = peak_px = dens = None    # 不可评估，禁止 0 冒充
        else:
            mx = max_occ[z.name]
            mean_occ = round(sum_occ[z.name] / n_valid, 6)
            peak_px = round(mx / area_px * 10000, 6)  # 调试指标，非物理密度
            am = area_m2.get(z.name)
            dens = round(mx / am, 6) if (calib and calib.valid and am) else None
        summary_rows.append([z.name, z.zone_type, int(z.bottleneck),
                             enter_cnt[z.name], exit_cnt[z.name],
                             enter_cls[z.name][EVENT_CONFIRMED],
                             enter_cls[z.name][EVENT_APPEARANCE],
                             enter_cls[z.name][EVENT_GAP],
                             exit_cls[z.name][EVENT_CONFIRMED],
                             exit_cls[z.name][EVENT_DISAPPEARANCE],
                             exit_cls[z.name][EVENT_GAP],
                             mx, mean_occ, peak_px, area_px, area_m2.get(z.name), dens,
                             n_valid, n_missing, n_invalid])
    return frame_rows, track_rows, summary_rows, zone_names, quality


SUMMARY_HEADER = ["zone", "zone_type", "bottleneck",
                  "enter_events", "exit_events",
                  "enter_confirmed", "enter_appearance", "enter_gap",
                  "exit_confirmed", "exit_disappearance", "exit_gap",
                  "max_occupancy", "mean_occupancy_valid_frames",
                  "peak_density_per_10k_px2_debug", "area_px2", "area_m2",
                  "peak_density_per_m2", "frames_valid", "frames_missing", "frames_invalid"]


def main():
    tracks_path, zones_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    fps = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
    status_path = sys.argv[5] if len(sys.argv) > 5 else None
    calib_path = sys.argv[6] if len(sys.argv) > 6 else None
    position_mode = sys.argv[7] if len(sys.argv) > 7 else FOOTPOINT
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tracks = load_tracks(tracks_path)
    zones = load_zones_v1(zones_path)
    frame_status = load_frame_status(status_path)
    calibration = load_calibration(calib_path) if calib_path else None
    frame_rows, track_rows, summary_rows, zone_names, quality = compute(
        tracks, zones, fps, frame_status=frame_status,
        calibration=calibration, position_mode=position_mode)

    with open(out / "zone_frame_occupancy.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id"] + [f"occ_{z}" for z in zone_names])
        w.writerows(frame_rows)
    with open(out / "zone_track_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["track_id", "zone", "frames_in_zone", "dwell_s",
                    "entered", "exited", "seg_start_frame", "seg_end_frame",
                    "enter_class", "exit_class"])
        w.writerows(track_rows)
    with open(out / "zone_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(SUMMARY_HEADER)
        w.writerows(summary_rows)
    with open(out / "quality_report.json", "w", encoding="utf-8") as f:
        json.dump(quality, f, ensure_ascii=False, indent=1)
    print(f"输出: {out}/zone_frame_occupancy.csv, zone_track_summary.csv, "
          f"zone_summary.csv, quality_report.json")


if __name__ == "__main__":
    main()
