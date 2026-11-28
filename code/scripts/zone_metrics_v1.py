# -*- coding: utf-8 -*-
"""区域指标模块 v1.2（2026-11-27，第二批A复审 ADJUST WITH PARTIAL ACCEPTANCE 收尾）。

相对 v1.1（5082695/e342238）的定向整改（接口仅追加不破坏）：
物理指标质量门控（复审 §一）：
- ROI 投影奇异检查升级为**分母符号检查**：对区域全部顶点计算投影分母
  w = h31·u + h32·v + h33，任一 |w| 接近零（相对 max|w| < 1e-6）或 w 在
  顶点间变号（地平线穿过区域，映射虽有限但严重畸变/翻转）→ 该区域物理
  面积/密度输出 None，列入 quality["roi_projection_singular"]。
- 单应性归一化接受**任意非零整体尺度**：按绝对值最大元素归一化（h33 为零
  时不再跳过），等价矩阵不因尺度不同被误判退化。
- 正式实测标定（source="measured"）**绑定校验**：轨迹 CSV 可声明
  camera_id/image_width/image_height/coordinate_system 列（**整列必须一致**），
  区域文件可声明顶层 camera_id/coordinate_system/pixel_scale_track_to_calib
  （已知缩放换算系数，**标定像素 = 系数 × 轨迹像素**）。轨迹、ROI、标定三方
  两两独立校验（轨迹与区域各自声明冲突时显式报冲突，禁止 or 掩盖）；绑定
  不一致或正式模式下无法验证绑定 → 物理指标（area_m2/peak_density_per_m2）
  一律 None，计入 quality["calibration_binding_mismatch"](+原因列表)；人数等
  指标不受影响。检测框越界仅为辅助质量信号，不替代绑定验证。
- 正式标定缺少有效矩阵时**禁用 DLT 自动补齐**（仅合成标定允许 DLT 开发求解）；
  核验点增加结构与有限性校验（image/ground 坐标须为有限数对）。
- 合成标定仅用于开发/测试/展示：quality 输出 calibration_source/
  calibration_version，正式交付物不得混用合成与实测标定结果。
ROI 几何（复审 §二，采用方案 A）：
- 正式模式仅接受**经验证的凸多边形**（含矩形），凹多边形加载期显式拒绝，
  复杂空间由多个不重叠凸区域表达；调试模式仍接受任意简单多边形（其重叠
  判定不保证覆盖凹多边形完全重合等边角，输出不得用于正式 CSI）。
- 重复顶点在验证时剔除，**实际使用的多边形与通过验证的多边形一致**
  （含首尾闭合顶点重复）。
时间与停留质量（复审 §三）：
- 重复时间戳策略：保留用于事件/占用统计（dwell 时间基为帧号 + 视频名义
  间隔），但标记含重复 ts 的停留段为 estimated——异常时间不得作为可靠
  速度输入（速度属第二批B，输入侧须消费该标记）。
- dwell_status 综合考虑事件边界、段内观测缺口（1–2 帧未拆段缺口）、
  时间戳有效性（fallback/重复）及 FPS 回退：lower_bound 仅在时间基完全
  可靠（端点 ts 齐且有序、无段内缺口、无重复 ts）的窗口截断段使用；
  含任一估计因素 → estimated；两侧 confirmed 且时间基干净 → observed。
- confirmed 仅表示连续有效观测下的区域切换，流量口径需结合真实时间轴与
  轨迹质量，不宣称为无误差的实际跨界次数。

历史版本整改（v1.1/v1.0）见 git log；接口契约见
docs/区域指标v1空间尺度接口.md。

输入:
    tracks CSV: frame_id, timestamp_s, track_id, x1, y1, x2, y2, conf
                （可选追加列，正式实测标定绑定校验用，须整列一致：
                 camera_id, image_width, image_height, coordinate_system）
    zones JSON（v1）: {"mode":"formal|debug"(可选，默认formal),
                      "camera_id":str(可选), "coordinate_system":str(可选),
                      "pixel_scale_track_to_calib":正数(可选，已知缩放换算),
                      "zones":[{"name","type","bottleneck","polygon"|rect}, ...]}
    frame_status CSV（可选）: frame_id,status  (status ∈ valid/missing/invalid)
    calibration JSON（可选）: 见接口文档（source/camera_id/image_size/
                              coordinate_system/gcp/homography/verification/valid）

确定性: 纯标准库实现，同一输入输出完全一致。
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
FORMAL, DEBUG = "formal", "debug"
CALIB_SYNTHETIC, CALIB_MEASURED = "synthetic", "measured"
EVENT_CONFIRMED, EVENT_APPEARANCE = "confirmed", "appearance"
EVENT_DISAPPEARANCE, EVENT_GAP, EVENT_CROSS_GAP = "disappearance", "gap", "cross_gap"
DWELL_OBSERVED, DWELL_ESTIMATED, DWELL_LOWER = "observed", "estimated", "lower_bound"
_EPS = 1e-9


# ---------------------------------------------------------------- 几何基元

def _cross(ax, ay, bx, by):
    return ax * by - ay * bx


def _on_segment(px, py, ax, ay, bx, by):
    if abs(_cross(bx - ax, by - ay, px - ax, py - ay)) > _EPS:
        return False
    return (min(ax, bx) - _EPS <= px <= max(ax, bx) + _EPS
            and min(ay, by) - _EPS <= py <= max(ay, by) + _EPS)


def _segments_intersect(a1, a2, b1, b2):
    d1 = _cross(b2[0] - b1[0], b2[1] - b1[1], a1[0] - b1[0], a1[1] - b1[1])
    d2 = _cross(b2[0] - b1[0], b2[1] - b1[1], a2[0] - b1[0], a2[1] - b1[1])
    d3 = _cross(a2[0] - a1[0], a2[1] - a1[1], b1[0] - a1[0], b1[1] - a1[1])
    d4 = _cross(a2[0] - a1[0], a2[1] - a1[1], b2[0] - a1[0], b2[1] - a1[1])
    if ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
       ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS)):
        return True
    return (_on_segment(*a1, *b1, *b2) or _on_segment(*a2, *b1, *b2)
            or _on_segment(*b1, *a1, *a2) or _on_segment(*b2, *a1, *a2))


def _proper_cross(a1, a2, b1, b2):
    """真交点：严格异号相穿（非端点接触、非共线重叠）。"""
    d1 = _cross(b2[0] - b1[0], b2[1] - b1[1], a1[0] - b1[0], a1[1] - b1[1])
    d2 = _cross(b2[0] - b1[0], b2[1] - b1[1], a2[0] - b1[0], a2[1] - b1[1])
    d3 = _cross(a2[0] - a1[0], a2[1] - a1[1], b1[0] - a1[0], b1[1] - a1[1])
    d4 = _cross(a2[0] - a1[0], a2[1] - a1[1], b2[0] - a1[0], b2[1] - a1[1])
    return ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
           ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS))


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


def _strictly_inside(px, py, poly):
    """严格内部（边界点不算），用于重叠判定。"""
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if _on_segment(px, py, ax, ay, bx, by):
            return False
    return point_in_polygon(px, py, poly)


def polygon_area(poly):
    """鞋带公式面积（恒非负）。内部计算保持完整精度，仅在输出时舍入。"""
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _signed_area(poly):
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def _polygon_self_intersects(poly):
    n = len(poly)
    edges = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            if _segments_intersect(edges[i][0], edges[i][1], edges[j][0], edges[j][1]):
                return True
    return False


def _is_convex(poly):
    n = len(poly)
    if n < 3:
        return False
    sign = 0
    for i in range(n):
        a, b, c = poly[i], poly[(i + 1) % n], poly[(i + 2) % n]
        cr = _cross(b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1])
        if abs(cr) <= _EPS:
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def _line_intersection(p1, p2, p3, p4):
    """直线 p1p2 与 p3p4 的交点（假设不平行）。"""
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    x4, y4 = p4
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < _EPS:
        return p2
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def _clip_convex(subject, clip):
    """Sutherland–Hodgman：用凸多边形 clip 裁剪 subject，返回交多边形顶点。"""
    if _signed_area(clip) < 0:
        clip = list(reversed(clip))

    def inside(p, a, b):
        return _cross(b[0] - a[0], b[1] - a[1], p[0] - a[0], p[1] - a[1]) >= -_EPS

    output = list(subject)
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]
        if not output:
            break
        inp, output = output, []
        s = inp[-1]
        for e in inp:
            if inside(e, a, b):
                if not inside(s, a, b):
                    output.append(_line_intersection(s, e, a, b))
                output.append(e)
            elif inside(s, a, b):
                output.append(_line_intersection(s, e, a, b))
            s = e
    return output


def polygons_overlap(a, b):
    """正面积重叠判定（共享边界/点接触不算）。
    判定路径：严格内部顶点 → 真交点 → 一方凸时精确裁剪求面积。"""
    for p in a:
        if _strictly_inside(p[0], p[1], b):
            return True
    for p in b:
        if _strictly_inside(p[0], p[1], a):
            return True
    na, nb = len(a), len(b)
    for i in range(na):
        for j in range(nb):
            if _proper_cross(a[i], a[(i + 1) % na], b[j], b[(j + 1) % nb]):
                return True
    if _is_convex(b):
        return polygon_area(_clip_convex(a, b)) > _EPS
    if _is_convex(a):
        return polygon_area(_clip_convex(b, a)) > _EPS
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
    """验证并返回**去重后的**多边形：实际使用的多边形与通过验证的多边形
    必须一致（含首尾闭合顶点重复、相邻重复顶点，一律在验证时剔除）。
    校验：≥3 顶点、坐标有限、面积非零、无自相交。"""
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
    return uniq


def _validate_zone_name(name, seen):
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"无效区域名: {name!r}（不能为空）")
    if name == OUTSIDE:
        raise ValueError(f"无效区域名: {OUTSIDE!r} 为保留名（区域外留痕专用）")
    if name in seen:
        raise ValueError(f"区域名重复: {name}")


def load_zones_v1(path):
    """加载 v1 区域定义，返回 (zones, zones_meta)。
    zones_meta = {"mode", "overlapped"(调试模式正面积重叠区域名),
                  "camera_id", "coordinate_system",
                  "pixel_scale_track_to_calib"(可选正数)}
    正式模式（默认）：仅凸多边形（方案 A），禁止正面积重叠（共享边界允许），
    加载期显式拒绝；复杂空间由多个不重叠凸区域表达。重复顶点验证时剔除。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    meta = {"camera_id": None, "coordinate_system": None,
            "pixel_scale_track_to_calib": None}
    if isinstance(data, dict):
        meta["camera_id"] = data.get("camera_id")
        meta["coordinate_system"] = data.get("coordinate_system")
        scale = data.get("pixel_scale_track_to_calib")
        if scale is not None:
            scale = float(scale)
            if not math.isfinite(scale) or scale <= 0:
                raise ValueError(f"pixel_scale_track_to_calib 必须为正有限数: {scale!r}")
            meta["pixel_scale_track_to_calib"] = scale
        mode = data.get("mode", FORMAL)
        entries = data["zones"]
    else:
        mode = FORMAL
        entries = data
    if mode not in (FORMAL, DEBUG):
        raise ValueError(f"未知区域文件模式: {mode!r}（应为 formal/debug）")
    seen = set()
    zones = []
    for z in entries:
        name = z["name"]
        _validate_zone_name(name, seen)
        seen.add(name)
        ztype = z.get("type", "open")
        if ztype not in ZONE_TYPES:
            raise ValueError(f"区域 {name}: 未知空间类型 {ztype}（应为 open/corridor）")
        if "polygon" in z:
            poly = [(float(x), float(y)) for x, y in z["polygon"]]
            poly = _validate_polygon(name, poly)
            if mode == FORMAL and not _is_convex(poly):
                raise ValueError(
                    f"区域 {name}: 正式模式仅支持凸多边形（方案 A，经核验的简单"
                    f"空间定义）；凹区域请拆分为多个不重叠凸区域，"
                    f"或调试用 \"mode\":\"debug\"（不得用于正式 CSI）")
        else:
            rect = [float(z[k]) for k in ("x1", "y1", "x2", "y2")]
            if not all(math.isfinite(c) for c in rect):
                raise ValueError(f"区域 {name}: 矩形坐标含非有限值")
            x1, y1, x2, y2 = rect
            if x2 - x1 <= _EPS or y2 - y1 <= _EPS:
                raise ValueError(f"区域 {name}: 矩形退化（x2<=x1 或 y2<=y1）")
            poly = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        zones.append(Zone(name, ztype, z.get("bottleneck", False), poly))
    overlapped = []
    for i in range(len(zones)):
        for j in range(i + 1, len(zones)):
            if polygons_overlap(zones[i].polygon, zones[j].polygon):
                if mode == FORMAL:
                    raise ValueError(
                        f"区域重叠：{zones[i].name} 与 {zones[j].name} 存在正面积重叠"
                        f"（正式模式禁止，共享边界允许；调试用 \"mode\":\"debug\"）")
                for nm in (zones[i].name, zones[j].name):
                    if nm not in overlapped:
                        overlapped.append(nm)
    meta["mode"] = mode
    meta["overlapped"] = overlapped
    return zones, meta


def assign_zone_v1(px, py, zones):
    """按文件顺序"先声明先赢"；返回 (区域名, 命中区域数)。
    正式文件已保证无重叠；调试模式下重叠命中 >1 归首个声明区域并记歧义。"""
    hits = [z for z in zones if point_in_polygon(px, py, z.polygon)]
    if not hits:
        return OUTSIDE, 0
    return hits[0].name, len(hits)


# ---------------------------------------------------------------- 尺度标定

class Calibration:
    __slots__ = ("version", "camera_id", "source", "image_size", "homography",
                 "direction", "coordinate_system", "gcp", "verification",
                 "valid", "invalid_reason", "session")

    def __init__(self, version, camera_id, source, image_size, homography,
                 direction, gcp, verification, valid, invalid_reason,
                 coordinate_system=None, session=None):
        self.version = version
        self.session = session              # 采集会话标识（可选，契约 §三.4）
        self.version = version
        self.camera_id = camera_id
        self.source = source
        self.image_size = image_size            # (width, height) 或 None
        self.homography = homography            # 3x3（已按最大元素尺度归一化）或 None
        self.direction = direction
        self.coordinate_system = coordinate_system
        self.gcp = gcp
        self.verification = verification        # [error_m, ...]（可为空/含 None 前已被拒）
        self.valid = valid
        self.invalid_reason = invalid_reason

    def image_to_ground(self, u, v):
        """像素 -> 地面（米）。调用方须先确认 valid；返回 (x, y, 有限)。"""
        h = self.homography
        den = h[2][0] * u + h[2][1] * v + h[2][2]
        if abs(den) < _EPS:
            return None, None, False
        x = (h[0][0] * u + h[0][1] * v + h[0][2]) / den
        y = (h[1][0] * u + h[1][1] * v + h[1][2]) / den
        return x, y, math.isfinite(x) and math.isfinite(y)


def _invalid_calib(version, camera_id, source, image_size, gcp, verification, reason):
    return Calibration(version, camera_id, source, image_size, None, None,
                       gcp, verification, False, reason)


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _solve_linear(a, b):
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
    """由 ≥4 组 GCP 求单应性（DLT，正规方程 + h33=1 线性化）。仅开发验证用。"""
    if len(gcp) < 4:
        return None
    rows = []
    for (u, v), (x, y) in gcp:
        rows.append([-u, -v, -1, 0, 0, 0, x * u, x * v, x])
        rows.append([0, 0, 0, -u, -v, -1, y * u, y * v, y])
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
    合成标定（source="synthetic"）用于开发验证；正式实测标定缺省严格校验：
    缺明确 valid=true / 相机标识 / 正数分辨率 / 坐标系 / 核验记录（误差缺失
    不得默认 0）一律判无效。无效时保留人数等指标，物理指标 None + 原因。"""
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    version = d.get("version")
    camera_id = d.get("camera_id")
    source = d.get("source", CALIB_MEASURED)   # 缺省按正式实测严格校验
    gcp = [((float(p["image"][0]), float(p["image"][1])),
            (float(p["ground"][0]), float(p["ground"][1]))) for p in d.get("gcp", [])]
    verification = []
    verif_bad = False
    for p in d.get("verification", []):
        e = p.get("error_m")
        img_ok = False
        grd_ok = False
        try:
            im = p["image"]
            gr = p["ground"]
            img_ok = len(im) == 2 and all(math.isfinite(float(c)) for c in im)
            grd_ok = len(gr) == 2 and all(math.isfinite(float(c)) for c in gr)
        except (KeyError, TypeError, ValueError):
            pass
        if not img_ok or not grd_ok or e is None or not isinstance(e, (int, float)) \
                or not math.isfinite(e) or e < 0:
            verif_bad = True
            break
        verification.append(float(e))
    img = d.get("image_size") or {}
    iw, ih = img.get("width"), img.get("height")
    image_size = None
    if isinstance(iw, int) and isinstance(ih, int) and iw > 0 and ih > 0:
        image_size = (iw, ih)
    if source not in (CALIB_SYNTHETIC, CALIB_MEASURED):
        return _invalid_calib(version, camera_id, source, image_size, gcp,
                              verification, f"未知标定来源: {source!r}")
    homography = d.get("homography")
    if homography is not None:
        try:
            homography = [[float(c) for c in row] for row in homography]
        except (TypeError, ValueError):
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "单应性矩阵非数值")
        if len(homography) != 3 or any(len(r) != 3 for r in homography) \
                or not all(math.isfinite(c) for r in homography for c in r):
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "单应性矩阵非 3×3 或含非有限元素")
        # 任意非零整体尺度归一化：按绝对值最大元素归一，h33 为零的等价
        # 矩阵不再被漏归一化或因尺度小被误判退化。
        flat = [c for row in homography for c in row]
        pivot = max(flat, key=abs)
        if pivot == 0.0:
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "单应性矩阵全零")
        # 任意非零整体尺度均可：按最大元素归一；极小尺度归一后若超出浮点
        # 可表示范围（非有限）则判无效，不再把小尺度误判为退化。
        homography = [[c / pivot for c in row] for row in homography]
        if not all(math.isfinite(c) for row in homography for c in row):
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification,
                                  "归一化后含非有限元素（矩阵整体尺度超出可表示范围）")
        det = _det3(homography)
        if not math.isfinite(det) or abs(det) < 1e-12:
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "单应性矩阵退化（det≈0）")
    else:
        if source == CALIB_MEASURED:
            # 正式标定必须自带有效矩阵，禁用开发用 DLT 自动补齐
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification,
                                  "正式标定缺少有效单应性矩阵（禁用 DLT 自动补齐）")
        homography = _dlt_from_gcp(gcp)
        if homography is None:
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "缺少单应性矩阵且 GCP 不足 4 组")
    if d.get("homography_direction", "image_to_ground") != "image_to_ground":
        return _invalid_calib(version, camera_id, source, image_size, gcp,
                              verification, "不支持的转换方向（仅支持 image_to_ground）")
    if source == CALIB_MEASURED:
        if d.get("valid") is not True:
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "正式标定缺少明确 valid=true 声明")
        if not isinstance(camera_id, str) or not camera_id.strip():
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "正式标定缺少相机或节点标识")
        if image_size is None:
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "正式标定缺少正数图像分辨率")
        if not isinstance(d.get("coordinate_system"), str) or not d["coordinate_system"].strip():
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "正式标定缺少坐标系说明")
        if not d.get("verification"):
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "正式标定缺少独立核验记录")
        if verif_bad:
            return _invalid_calib(version, camera_id, source, image_size, gcp,
                                  verification, "核验误差缺失或非有限/负数（不得默认 0）")
    else:
        if d.get("valid") is False:
            return Calibration(version, camera_id, source, image_size, homography,
                               d.get("homography_direction", "image_to_ground"), gcp,
                               verification, False,
                               d.get("invalid_reason") or "标定文件标记为无效",
                               coordinate_system=d.get("coordinate_system"))
    return Calibration(version, camera_id, source, image_size, homography,
                       "image_to_ground", gcp, verification, True, None,
                       coordinate_system=d.get("coordinate_system"),
                       session=d.get("session_id"))


# ---------------------------------------------------------------- 输入加载

def _strict_int(name, v):
    """整数参数硬校验（复审三.4）：禁止 int() 静默截断非整数（3.5→3）。"""
    if isinstance(v, bool):
        raise ValueError(f"{name} 必须为整数: {v!r}")
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if math.isfinite(v) and v.is_integer():
            return int(v)
        raise ValueError(f"{name} 必须为整数，禁止静默截断: {v!r}")
    raise ValueError(f"{name} 必须为整数: {v!r}")


def load_run_metadata(path):
    """读取生产端 run/summary JSON（RQ2-RQ3 契约 §三.2/三.4 消费端入口）。

    返回 {"fps": float, "n_frames": int, "video": str|None,
          "session_id": str|None, "detected_persons": int|None,
          "tracked_persons": int|None}：
    - fps / n_frames 必需（fps 为视频实际帧率全精度；n_frames 供空轨迹场景
      提供帧范围，消费端 compute(n_frames=...) 使用）；
    - session_id 采集会话标识（可选，与标定 JSON session_id 对应）；
    - detected_persons / tracked_persons：全片检出总数与有效身份轨迹观测总数
      （可选；关联覆盖率 = tracked/detected，口径待与生产端共同确认，
      见 docs/RQ2_RQ3轨迹数据接口契约.md §四.6）。缺失键为 None。"""
    with open(path, encoding="utf-8") as f:
        d = json.load(f)

    def _opt_int(key):
        v = d.get(key)
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError(f"run 元数据 {key} 非整数: {d.get(key)!r}")
        if isinstance(v, float):
            if not math.isfinite(v) or not v.is_integer():
                raise ValueError(f"run 元数据 {key} 非整数: {d.get(key)!r}")
        try:
            v = int(v)
        except (TypeError, ValueError):
            raise ValueError(f"run 元数据 {key} 非整数: {d.get(key)!r}")
        if v < 0:
            raise ValueError(f"run 元数据 {key} 为负: {v}")
        return v

    fps = d.get("fps")
    n_frames = d.get("n_frames")
    if fps is None or n_frames is None:
        raise ValueError("run 元数据缺少必需字段 fps / n_frames")
    fps = float(fps)
    n_frames = _strict_int("n_frames", n_frames)
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError(f"run 元数据 fps 必须为正有限值: {fps}")
    if n_frames < 0:
        raise ValueError(f"run 元数据 n_frames 必须 ≥ 0: {n_frames}")
    return {
        "fps": fps, "n_frames": n_frames,
        "video": d.get("video"),
        "session_id": d.get("session_id"),
        "detected_persons": _opt_int("detected_persons"),
        "tracked_persons": _opt_int("tracked_persons"),
    }


def load_tracks(path):
    """tracks CSV 必需列：frame_id, timestamp_s, track_id, x1..y2, conf。
    可选绑定元数据列（正式实测标定绑定校验用）：camera_id, image_width,
    image_height, coordinate_system——**逐行校验整列一致**，不一致显式拒绝。

    接口契约硬校验（docs/RQ2_RQ3轨迹数据接口契约.md，RQ2-RQ3 联调整改）：
    - `timestamp_s` 列必须存在——RQ3 生产端旧字段名 `ts` 与本接口不兼容，
      缺列静默置 0 会导致全部时间戳重复/失真（速度、停留不可评估）；
    - track_id 必须为正整数（≥1；ByteTrack 未分配身份的哨兵值 -1 与保留值 0
      禁止写入轨迹，否则全部同 id 观测跨帧拼成伪轨迹，污染停留与事件）；
    - frame_id 必须为非负整数。"""
    rows = []
    meta = {}
    bind_rows = {k: {"present": 0, "missing": 0}
                 for k in ("camera_id", "image_width", "image_height",
                           "coordinate_system")}
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "timestamp_s" not in reader.fieldnames:
            raise ValueError(
                "轨迹 CSV 缺少必需列 timestamp_s（生产端字段 ts 不兼容；"
                "缺列曾导致全部时间戳被静默置 0）。"
                "见 docs/RQ2_RQ3轨迹数据接口契约.md")
        for i, r in enumerate(reader):
            for k in bind_rows:
                v = r.get(k)
                if v in (None, ""):
                    bind_rows[k]["missing"] += 1
                    continue
                bind_rows[k]["present"] += 1
                if k not in meta:
                    meta[k] = v
                elif meta[k] != v:
                    raise ValueError(
                        f"轨迹绑定元数据列 {k} 整列不一致: 首行={meta[k]!r} "
                        f"第{i + 1}行={v!r}（禁止以首行掩盖冲突）")
            tid = int(r["track_id"])
            fi = int(r["frame_id"])
            if tid < 1:
                raise ValueError(
                    f"轨迹 CSV 第{i + 1}行: 非法 track_id {tid}"
                    f"（合法范围 ≥1；-1 为 ByteTrack 未分配身份哨兵、0 为保留值，"
                    f"均不得写入轨迹文件；未确认身份的检出应丢弃或修正跟踪后输出）")
            if fi < 0:
                raise ValueError(f"轨迹 CSV 第{i + 1}行: 非法 frame_id {fi}")
            rows.append({
                "frame_id": fi,
                "timestamp_s": float(r["timestamp_s"]),
                "track_id": tid,
                "x1": float(r["x1"]), "y1": float(r["y1"]),
                "x2": float(r["x2"]), "y2": float(r["y2"]),
                "conf": float(r.get("conf", 0)),
            })
    # 绑定列部分行缺失（有行填、有行空）→ 显式拒绝（复审三.5）：整列缺失
    # （可选列不提供）或整列齐全均合法；半吊子绑定无法验证，不得静默按
    # 缺失处理（会绕开正式标定绑定校验）也不得按在场行推断。
    for k, c in bind_rows.items():
        if c["present"] and c["missing"]:
            raise ValueError(
                f"轨迹绑定元数据列 {k} 部分行缺失（{c['present']} 行有值 / "
                f"{c['missing']} 行空）：请整列填写或整列移除，禁止部分行缺失"
                f"（正式标定绑定无法验证）")
    return rows, meta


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


def split_stay_segments(obs, interruption_frames):
    """同 v0.2 拆分规则：明确跨区必拆；同区缺席 >= interruption_frames 拆；
    缺席 1–2 帧不拆。返回 [(zone, [frames], end_reason), ...]，
    end_reason ∈ {None(跨区切换结束), EVENT_GAP(中断结束)}。"""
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
            calibration=None, position_mode=FOOTPOINT, interruption_frames=3,
            zones_meta=None, track_meta=None):
    """返回 (frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows)。
    obs_rows 为观测级导出（OBSERVATION_HEADER 列序），供第二批B动态指标与
    Web 后端消费。名义采样间隔以视频时间轴为准：video_dt = 1/fps。"""
    frame_status = frame_status or {}
    calib = calibration
    track_meta = track_meta or {}
    zones_meta = dict(zones_meta or {"mode": FORMAL, "overlapped": []})
    zones_meta.setdefault("mode", FORMAL)
    zones_meta.setdefault("overlapped", [])
    zones_meta.setdefault("camera_id", None)
    zones_meta.setdefault("coordinate_system", None)
    zones_meta.setdefault("pixel_scale_track_to_calib", None)
    if fps <= 0 or not math.isfinite(fps):
        raise ValueError(f"fps 必须为正有限值: {fps}")
    if n_frames is not None:
        n_frames = _strict_int("n_frames", n_frames)
        if n_frames < 0:
            raise ValueError(f"n_frames 必须 ≥ 0: {n_frames}")
    video_dt = 1.0 / fps

    # 正式实测标定绑定校验（复审 §一.3/.4 + 第二批B前置修复）：轨迹/区域实际
    # 使用的相机、分辨率（可经已知缩放换算）、坐标系必须与标定一致或可由
    # 声明系数换算；不一致或正式模式下无法验证 → 物理指标一律 None（人数等
    # 指标不受影响）。三方（轨迹、ROI、标定）两两独立校验，禁止 or 掩盖冲突。
    # 检测框越界（calibration_resolution_mismatch*）仅为辅助质量信号。
    # pixel_scale_track_to_calib 定义：标定像素 = 系数 × 轨迹像素
    # （换算与分辨率校验同为乘法，方向一致）。
    binding_reasons = []
    coord_scale = zones_meta["pixel_scale_track_to_calib"] or 1.0
    if calib and calib.valid and calib.source == CALIB_MEASURED \
            and zones_meta["mode"] == FORMAL:
        t_cam = track_meta.get("camera_id")
        z_cam = zones_meta.get("camera_id")
        if t_cam and z_cam and t_cam != z_cam:
            binding_reasons.append(
                f"轨迹与区域声明的 camera_id 相互冲突: 轨迹={t_cam} 区域={z_cam}")
        cam = t_cam or z_cam
        if not cam:
            binding_reasons.append("数据未声明 camera_id（轨迹列与区域文件均无），绑定无法验证")
        elif calib.camera_id and cam != calib.camera_id:
            binding_reasons.append(
                f"camera_id 不一致: 数据={cam} 标定={calib.camera_id}")
        if calib.image_size:
            cw, ch = calib.image_size
            tw, th = track_meta.get("image_width"), track_meta.get("image_height")
            if tw is None or th is None:
                binding_reasons.append(
                    "轨迹未声明 image_width/image_height，分辨率绑定无法验证")
            else:
                try:
                    ok_res = (abs(int(tw) * coord_scale - cw) < 1e-6
                              and abs(int(th) * coord_scale - ch) < 1e-6)
                except ValueError:
                    ok_res = False
                if not ok_res:
                    binding_reasons.append(
                        f"图像分辨率不一致: 轨迹={tw}x{th}（标定像素=系数×轨迹像素，"
                        f"系数 {coord_scale}）标定={cw}x{ch}")
        t_cs = track_meta.get("coordinate_system")
        z_cs = zones_meta.get("coordinate_system")
        if t_cs and z_cs and t_cs != z_cs:
            binding_reasons.append(
                f"轨迹与区域声明的 coordinate_system 相互冲突: 轨迹={t_cs} 区域={z_cs}")
        cs = t_cs or z_cs
        if not cs:
            binding_reasons.append("数据未声明 coordinate_system（轨迹列与区域文件均无），坐标系绑定无法验证")
        elif calib.coordinate_system and cs != calib.coordinate_system:
            binding_reasons.append(
                f"坐标系不一致: 数据={cs} 标定={calib.coordinate_system}")

    quality = {
        "position_mode": position_mode,
        "dropped_duplicate_rows": 0,
        "dropped_invalid_frame_rows": 0,
        "dropped_degenerate_boxes": 0,
        "observations_bad_ts": 0,
        "observations_out_of_order_ts": 0,
        "observations_duplicate_ts": 0,
        "dwell_fallback_fps_segments": 0,
        "ambiguous_assignments": 0,
        "truncated_box_observations": 0,
        "calibration_resolution_mismatch": False,
        "calibration_resolution_mismatch_observations": 0,
        "estimated_frame_dt_s": None,
        "dwell_segments_with_anomalous_ts": 0,
        "calibration_valid": bool(calib and calib.valid),
        "calibration_invalid_reason": calib.invalid_reason if calib else "no_calibration",
        "calibration_source": calib.source if calib else None,
        "calibration_version": calib.version if calib else None,
        "calibration_session": calib.session if calib else None,
        "calibration_binding_mismatch": bool(binding_reasons),
        "calibration_binding_mismatch_reasons": list(binding_reasons),
        "zones_total": len(zones),
        "zones_mode": zones_meta["mode"],
        "overlapped_zones_debug": list(zones_meta["overlapped"]),
        "roi_projection_singular": [],
        "segments_total": 0,
        "enter_confirmed": 0, "enter_appearance": 0,
        "enter_gap": 0, "enter_cross_gap": 0,
        "exit_confirmed": 0, "exit_disappearance": 0,
        "exit_gap": 0, "exit_cross_gap": 0,
    }
    if position_mode not in (FOOTPOINT, CENTER):
        raise ValueError(f"未知位置口径: {position_mode}")
    zone_names = [z.name for z in zones]
    if n_frames is None:
        hi = max((r["frame_id"] for r in tracks), default=-1)
        hi = max(hi, max(frame_status.keys(), default=-1))
        n_frames = hi + 1

    occ = defaultdict(lambda: defaultdict(int))
    obs_of = defaultdict(list)      # track -> [(frame, zone, ts_raw, truncated)]
    seen_tf = set()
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
        px, py = _position(r, position_mode)
        z, nhits = assign_zone_v1(px, py, zones)
        if nhits > 1:
            quality["ambiguous_assignments"] += 1
        truncated = False
        if calib and calib.valid and calib.image_size:
            # 越界/截断判定的图像边界按轨迹坐标空间换算（标定像素=系数×轨迹像素）
            w, h = calib.image_size
            tw_bound, th_bound = w / coord_scale, h / coord_scale
            if r["x1"] < -_EPS or r["y1"] < -_EPS \
                    or r["x2"] > tw_bound + _EPS or r["y2"] > th_bound + _EPS:
                quality["calibration_resolution_mismatch_observations"] += 1
            truncated = r["x1"] <= 0 or r["y1"] <= 0 \
                or r["x2"] >= tw_bound or r["y2"] >= th_bound
            if truncated:
                quality["truncated_box_observations"] += 1
        occ[fi][z] += 1
        obs_of[tid].append((fi, z, r["timestamp_s"], truncated, px, py, nhits > 1))

    # 时间戳按帧序列校验：非有限/负值剔除（observations_bad_ts）；倒序剔除且
    # 不作为可靠时间（observations_out_of_order_ts）；重复时间戳计数但仍可用
    # （observations_duplicate_ts，dwell 由实际端点时间差 + 视频名义间隔得出）。
    ts_of = {}
    ts_status = {}          # (tid, frame) -> ok/bad_ts/out_of_order/duplicate
    anomalous_frames = {}   # tid -> 因异常 ts 被剔除的帧集合（段内异常时间戳标记）
    dt_samples = []
    for tid, obs in obs_of.items():
        usable = {}
        last_good = None
        for f, _, ts, *_ in sorted(obs):
            if not math.isfinite(ts) or ts < 0:
                quality["observations_bad_ts"] += 1
                ts_status[(tid, f)] = "bad_ts"
                anomalous_frames.setdefault(tid, set()).add(f)
                continue
            if last_good is not None and ts < last_good:
                quality["observations_out_of_order_ts"] += 1
                ts_status[(tid, f)] = "out_of_order"
                anomalous_frames.setdefault(tid, set()).add(f)
                continue
            if last_good is not None and ts == last_good:
                quality["observations_duplicate_ts"] += 1
                ts_status[(tid, f)] = "duplicate"
            else:
                ts_status[(tid, f)] = "ok"
            usable[f] = ts
            last_good = ts
        ts_of[tid] = usable
        frames = sorted(usable)
        for f0, f1 in zip(frames, frames[1:]):
            gap = f1 - f0
            if gap >= 1:
                # 名义采样间隔诊断：按帧号差加权，漏帧时间跨度不会被当作单帧间隔
                dt_samples.append((usable[f1] - usable[f0]) / gap)
    quality["estimated_frame_dt_s"] = round(statistics.median(dt_samples), 6) \
        if dt_samples else None
    quality["calibration_resolution_mismatch"] = (
        quality["calibration_resolution_mismatch_observations"] > 0)

    def dwell_s(tid, seg_frames):
        """返回 (时长秒, 是否 FPS 回退)。时间基 = 端点时间差 + 视频名义间隔；
        端点 ts 缺失/无序时回退 帧数/fps（标记 dwell_fallback_fps_segments）。"""
        ts = ts_of.get(tid, {})
        t0, t1 = ts.get(seg_frames[0]), ts.get(seg_frames[-1])
        if t0 is not None and t1 is not None and t1 >= t0:
            return (t1 - t0) + video_dt, False     # 名义间隔以视频时间轴为准
        quality["dwell_fallback_fps_segments"] += 1
        return len(seg_frames) / fps, True

    track_rows = []   # (tid, zone, frames, dwell, entered, exited, start, end,
                      #  enter_class, exit_class, dwell_status)
    enter_cnt = defaultdict(int)
    exit_cnt = defaultdict(int)
    enter_cls = defaultdict(lambda: defaultdict(int))
    exit_cls = defaultdict(lambda: defaultdict(int))
    for tid in sorted(obs_of):
        obs = sorted(obs_of[tid])
        seq = [(f, z) for f, z, *_ in obs]
        segs = split_stay_segments(seq, interruption_frames)
        for idx, (z, seg_frames, end_reason) in enumerate(segs):
            quality["segments_total"] += 1
            start_reason = segs[idx - 1][2] if idx > 0 else None
            gap_before = seg_frames[0] - segs[idx - 1][1][-1] - 1 if idx > 0 else 0
            # 进入分类：首段 appearance；前段同区中断 → gap；前段跨区且观测连续
            # （gap == 0）→ confirmed；前段跨区但有缺口 → cross_gap。
            if idx == 0:
                enter_kind = EVENT_APPEARANCE
            elif start_reason == EVENT_GAP:
                enter_kind = EVENT_GAP
            elif gap_before == 0:
                enter_kind = EVENT_CONFIRMED
            else:
                enter_kind = EVENT_CROSS_GAP
            # 离开分类：末段 disappearance；本段同区中断结束 → gap；跨区连续
            # （gap == 0）→ confirmed；跨区有缺口 → cross_gap。
            if idx == len(segs) - 1:
                exit_kind = EVENT_DISAPPEARANCE
            elif end_reason == EVENT_GAP:
                exit_kind = EVENT_GAP
            else:
                gap_after = segs[idx + 1][1][0] - seg_frames[-1] - 1
                exit_kind = EVENT_CONFIRMED if gap_after == 0 else EVENT_CROSS_GAP
            # 停留质量标记（复审 §三.2/.4 细化）：
            # lower_bound 仅在"窗口截断（appearance/disappearance）且时间基完全
            # 可靠"时给出——端点 ts 齐且有序、段内无观测缺口（1–2 帧未拆段
            # 缺口也算估计因素）、无重复时间戳、未走 FPS 回退；
            # 含任一估计因素（边界 gap/cross_gap、FPS 回退、段内缺口、重复 ts）
            # → estimated（含插值/回退的时长不得未经说明称为严格下界）；
            # 两侧 confirmed 且时间基干净 → observed。
            seg_ts = [ts_of.get(tid, {}).get(f) for f in seg_frames]
            paired_ts = [(a, b) for a, b in zip(seg_ts, seg_ts[1:])
                         if a is not None and b is not None]
            dup_in_seg = any(a == b for a, b in paired_ts)
            internal_gap = any(b - a > 1 for a, b in zip(seg_frames, seg_frames[1:]))
            internal_anom = any(f in anomalous_frames.get(tid, ())
                                for f in seg_frames)
            if internal_anom:
                quality["dwell_segments_with_anomalous_ts"] += 1
            d, used_fallback = dwell_s(tid, seg_frames)
            truncated = enter_kind == EVENT_APPEARANCE \
                or exit_kind == EVENT_DISAPPEARANCE
            if enter_kind in (EVENT_GAP, EVENT_CROSS_GAP) \
                    or exit_kind in (EVENT_GAP, EVENT_CROSS_GAP) \
                    or used_fallback or internal_gap or dup_in_seg or internal_anom:
                dwell_status = DWELL_ESTIMATED
            elif truncated:
                dwell_status = DWELL_LOWER
            else:
                dwell_status = DWELL_OBSERVED
            track_rows.append([tid, z, len(seg_frames), round(d, 6), 1, 1,
                               seg_frames[0], seg_frames[-1],
                               enter_kind, exit_kind, dwell_status])
            if z in zone_names:
                enter_cnt[z] += 1
                exit_cnt[z] += 1
                enter_cls[z][enter_kind] += 1
                exit_cls[z][exit_kind] += 1
            quality[f"enter_{enter_kind}"] += 1
            quality[f"exit_{exit_kind}"] += 1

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
                row.append(c)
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

    # 物理尺度：地面坐标多边形面积（内部完整精度，输出时才舍入）。
    # 绑定校验未通过（binding_reasons）时一律不产出物理指标。
    # 投影分母符号检查：w = h31·u + h32·v + h33，任一 |w| 接近零（相对
    # max|w| < 1e-6）或 w 在顶点间变号（地平线穿过区域，映射虽有限但
    # 畸变/翻转）→ 该区域物理面积/密度不可用，列入 roi_projection_singular。
    area_m2_raw = {}
    if calib and calib.valid and not binding_reasons:
        for z in zones:
            w_vals = []
            pts = []
            ok = True
            for u, v in z.polygon:
                # 坐标换算：标定像素 = 系数 × 轨迹像素（与分辨率绑定校验同向）
                uc, vc = u * coord_scale, v * coord_scale
                x, y, finite = calib.image_to_ground(uc, vc)
                den = (calib.homography[2][0] * uc + calib.homography[2][1] * vc
                       + calib.homography[2][2])
                w_vals.append(den)
                if not finite:
                    ok = False
                    break
                pts.append((x, y))
            if ok:
                wmax = max(abs(w) for w in w_vals)
                rel = 1e-6
                near_zero = any(abs(w) < rel * wmax for w in w_vals)
                sign_flip = (min(w_vals) < -rel * wmax
                             and max(w_vals) > rel * wmax)
                if wmax < _EPS or near_zero or sign_flip:
                    ok = False
            if ok:
                area_m2_raw[z.name] = polygon_area(pts)
            else:
                quality["roi_projection_singular"].append(z.name)
    overlapped = set(zones_meta["overlapped"])
    summary_rows = []
    for z in zones:
        area_px_raw = polygon_area(z.polygon)
        physical_ok = (calib and calib.valid and not binding_reasons
                       and z.name in area_m2_raw
                       and z.name not in overlapped)
        if n_valid == 0:
            mx = mean_occ = peak_px = dens = None    # 不可评估，禁止 0 冒充
        else:
            mx = max_occ[z.name]
            mean_occ = round(sum_occ[z.name] / n_valid, 6)
            peak_px = round(mx / area_px_raw * 10000, 6)  # 调试指标，非物理密度
            if physical_ok:
                dens = round(mx / area_m2_raw[z.name], 6)
            else:
                dens = None   # 标定无效/缺失、ROI 投影奇异或调试模式重叠区域
        summary_rows.append([z.name, z.zone_type, int(z.bottleneck),
                             enter_cnt[z.name], exit_cnt[z.name],
                             enter_cls[z.name][EVENT_CONFIRMED],
                             enter_cls[z.name][EVENT_APPEARANCE],
                             enter_cls[z.name][EVENT_GAP],
                             enter_cls[z.name][EVENT_CROSS_GAP],
                             exit_cls[z.name][EVENT_CONFIRMED],
                             exit_cls[z.name][EVENT_DISAPPEARANCE],
                             exit_cls[z.name][EVENT_GAP],
                             exit_cls[z.name][EVENT_CROSS_GAP],
                             mx, mean_occ, peak_px,
                             round(area_px_raw, 6),
                             round(area_m2_raw[z.name], 6) if z.name in area_m2_raw else None,
                             dens, n_valid, n_missing, n_invalid])
    # 观测级导出（第二批B数据接口 §三）：帧级轨迹观测 + 地面坐标 + 质量标记，
    # 供动态指标与 Web 后端消费；跨窗口轨迹状态由 DynamicConfig/state 机制承载。
    obs_rows = []
    physical_usable = bool(calib and calib.valid and not binding_reasons)
    for tid in sorted(obs_of):
        for f, z, ts_raw, truncated, px, py, ambiguous in sorted(obs_of[tid]):
            gx = gy = None
            if physical_usable:
                gx, gy, finite = calib.image_to_ground(px * coord_scale,
                                                       py * coord_scale)
                if not finite:
                    gx = gy = None
            obs_rows.append([f, ts_raw, tid, z, round(px, 6), round(py, 6),
                             round(gx, 6) if gx is not None else None,
                             round(gy, 6) if gy is not None else None,
                             int(truncated), int(ambiguous),
                             ts_status.get((tid, f), "ok")])
    return frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows


OBSERVATION_HEADER = ["frame_id", "timestamp_s", "track_id", "zone",
                      "fp_x", "fp_y", "ground_x", "ground_y",
                      "truncated", "ambiguous", "ts_status"]


SUMMARY_HEADER = ["zone", "zone_type", "bottleneck",
                  "enter_events", "exit_events",
                  "enter_confirmed", "enter_appearance", "enter_gap", "enter_cross_gap",
                  "exit_confirmed", "exit_disappearance", "exit_gap", "exit_cross_gap",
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
    tracks, track_meta = load_tracks(tracks_path)
    zones, zones_meta = load_zones_v1(zones_path)
    frame_status = load_frame_status(status_path)
    calibration = load_calibration(calib_path) if calib_path else None
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = compute(
        tracks, zones, fps, frame_status=frame_status,
        calibration=calibration, position_mode=position_mode, zones_meta=zones_meta,
        track_meta=track_meta)

    with open(out / "zone_frame_occupancy.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id"] + [f"occ_{z}" for z in zone_names])
        w.writerows(frame_rows)
    with open(out / "zone_observations.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(OBSERVATION_HEADER)
        w.writerows(obs_rows)
    with open(out / "zone_track_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["track_id", "zone", "frames_in_zone", "dwell_s",
                    "entered", "exited", "seg_start_frame", "seg_end_frame",
                    "enter_class", "exit_class", "dwell_status"])
        w.writerows(track_rows)
    with open(out / "zone_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(SUMMARY_HEADER)
        w.writerows(summary_rows)
    with open(out / "quality_report.json", "w", encoding="utf-8") as f:
        json.dump(quality, f, ensure_ascii=False, indent=1)
    print(f"输出: {out}/zone_frame_occupancy.csv, zone_observations.csv, "
          f"zone_track_summary.csv, zone_summary.csv, quality_report.json")


if __name__ == "__main__":
    main()
