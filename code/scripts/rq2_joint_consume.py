# -*- coding: utf-8 -*-
"""第三批 P0.3：双数据源联合消费入口（同一模型目录一键消费）。

统一读取 <model_dir>/ 下的 dets.csv、tracks.csv、frame_status.csv、
count_curve.csv、run_summary.json、zones.json（可用 --zones 显式覆盖，
连续 ROI 优先）及可选标定（--calib 显式参数优先；未指定时读取模型目录
calib.json 并记录来源）；复用 zone_metrics_occupancy（检测层）、
zone_metrics_v1 + zone_metrics_dynamic（轨迹层），**不修改任何已验收
计算语义**。

正式校验（默认严格）：
- 复用已验收的 rq3_track_contract_check v1.3 检查函数（summary 绑定/
  frame_status 覆盖/count_curve 逐帧对账/dets/tracks 行级与同帧
  track_id 唯一性/时间基），ERROR 硬失败，不另维护第三套生产契约；
- rq2_input_validation 补充数据内部标识链与行级校验；
- 标定缺失/过期/绑定不匹配**不拒绝人数消费**（保留可靠图像人数），
  物理指标输出 None 及原因，阻断原因登记于 meta.calibration.blockers；
- --allow-defaults 仅用于显式标注的历史兼容/合成测试，不作正式验收路径。

窗口密度走统一路径（复审 P0.1）：直接聚合 occupancy 输出的逐帧可靠
物理分子（zo.window_density），禁止从图像人数重算；区分几何标定可用、
分子可靠性与窗口评分可用性（scoring_eligible）。

输出（JSON，--out 落盘）：
- meta：输入文件 SHA-256 指纹、manifest 指纹与核验范围、ROI 版本、
  标定来源/适用性/版本、正式/历史兼容模式、窗口配置（候选参数化）；
- per_frame：同一帧的检测人数与轨迹对照人数（0/None 语义 + 帧状态）；
- windows：对齐动态窗口的两套人数统计 + 统一路径窗口物理密度 +
  有效帧覆盖率 + 低覆盖降级标记；
- ratio：轨迹观测/检出数量比（分母为 0 时 None，不宣称真实召回率）；
- v1_track_segments：v1 驻留段透传（供窗口适配 D7 可靠停留口径消费，
  PR #22 复审 P0.3，不改动 v1 计算语义）；
- meta.main_direction_config / meta.csi_applicability：提供 zone_cfgs 时
  由 M2 适用性实际传入主方向（vector 生效于 DynamicConfig，版本单独
  登记），供窗口适配与 M4 门控消费。
- det_occupancy / track_reference：检测层与轨迹层**分别**提供全局、
  区域与区外对账（不得以检测层自洽代替轨迹层对账）。

用法（仓库根目录）：
    python code/scripts/rq2_joint_consume.py <model_dir> [--zones z.json]
        [--calib c.json] [--allow-defaults] [--coverage-min 0.8]
        [--window-frames 300] [--step-frames 300] [--out result.json]

三模型样本批量复算见 rq2_joint_recompute.py。
"""
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_dynamic as zd      # noqa: E402
import zone_metrics_occupancy as zo    # noqa: E402
import rq2_input_validation as rv      # noqa: E402
import rq3_track_contract_check as rc  # noqa: E402
import csi_applicability as m2         # noqa: E402
import csi_rules as cr                 # noqa: E402

CONTRACT_VERSION = "1.2"
ROI_VERSION_TAG = "zones_file_sha256"   # ROI 版本 = 区域文件内容指纹


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_contract_v13(model_dir, allow_defaults):
    """复用 rq3_track_contract_check v1.3 正式模式检查（ERROR 硬失败）。

    历史兼容（--allow-defaults）下使用 legacy_compat 报告（WARN 不致命），
    但本入口仍要求 dets/tracks/summary 三件套存在。"""
    rep = rc.Report(legacy_compat=allow_defaults)
    ctx = {}
    rc.check_summary_json(model_dir / "run_summary.json", rep, ctx)
    rc.check_frame_status_csv(model_dir / "frame_status.csv", rep, ctx)
    rc.check_count_curve_csv(model_dir / "count_curve.csv", rep, ctx)
    rc.check_dets_csv(model_dir / "dets.csv", rep, ctx)
    rc.check_tracks_csv(model_dir / "tracks.csv", rep, ctx)
    return rep


def _resolve_calibration(model_dir, calib_path):
    """标定解析（复审 P0.2）：--calib 显式参数优先；未指定时读取模型目录
    calib.json 并记录来源；均无则 None。返回 (calib, source, calib_file)。"""
    if calib_path:
        p = Path(calib_path)
        if not p.exists():
            raise ValueError(f"--calib 指定标定文件不存在: {p}")
        return zm.load_calibration(p), f"explicit_arg:{p}", p
    p = Path(model_dir) / "calib.json"
    if p.exists():
        return zm.load_calibration(p), "model_dir:calib.json", p
    return None, None, None


def _manifest_evidence(model_dir, zones_file, zones_path):
    """证据链（P1）：delivery_manifest.json 的 SHA-256 及**分范围**核验。

    范围区分（复审 P1；终审修正为四分桶）：当前模型子目录条目
    （<model>/*，6 件）、其他模型子目录条目（<other>/*，12 件）、
    真正共享文件条目（无前缀，6 件）、全 manifest 总数（24 件）。
    每范围分别记录字节级 SHA-256 一致数与 LF 归一化一致数（Windows
    检出的 CRLF 差异不掩盖真实内容差异）。空核验范围或真实内容不符
    不得宣称冻结样本验收通过（由调用方依据本结构判定）。
    """
    model_dir = Path(model_dir)

    def _verify(entries, base):
        out = {"in_scope": len(entries), "verified": 0,
               "mismatch_line_ending": 0, "mismatch_content": 0,
               "missing_files": 0, "mismatch_files": []}
        for f in entries:
            fp = base / f["path"]
            if not fp.exists():
                out["missing_files"] += 1
                out["mismatch_files"].append(f"{f['path']}（登记文件缺失）")
                continue
            if _sha256(fp) == f["sha256"]:
                out["verified"] += 1
                continue
            norm = hashlib.sha256(
                fp.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            if norm == f["sha256"]:
                out["mismatch_line_ending"] += 1
                out["mismatch_files"].append(
                    f"{f['path']}（检出 CRLF 归一化差异，LF 哈希一致）")
            else:
                out["mismatch_content"] += 1
                out["mismatch_files"].append(f"{f['path']}（内容不一致）")
        return out

    for cand in (model_dir.parent / "delivery_manifest.json",
                 model_dir / "delivery_manifest.json"):
        if cand.exists():
            man = json.loads(cand.read_text(encoding="utf-8"))
            prefix = "" if cand.parent == model_dir else model_dir.name + "/"
            files = man.get("files", [])
            # 四分桶（终审）：当前模型 / 其他模型 / 真正共享。其他模型
            # 以样本根下实际存在的同级模型子目录名识别，不得把其余两
            # 个模型的 12 件误归入共享范围。
            siblings = set()
            if prefix:
                try:
                    siblings = {p.name for p in model_dir.parent.iterdir()
                                if p.is_dir()} - {model_dir.name}
                except OSError:
                    siblings = set()

            def _first(path):
                return path.split("/", 1)[0]

            model_paths, other_paths = set(), set()
            model_entries = [f for f in files
                             if prefix and f["path"].startswith(prefix)]
            other_entries = [f for f in files
                             if prefix and "/" in f["path"]
                             and not f["path"].startswith(prefix)
                             and _first(f["path"]) in siblings]
            model_paths = {f["path"] for f in model_entries}
            other_paths = {f["path"] for f in other_entries}
            shared_entries = [f for f in files
                              if f["path"] not in model_paths
                              and f["path"] not in other_paths]
            ev = {
                "path": str(cand), "sha256": _sha256(cand),
                "n_entries_total": len(files),
                "model_subdir": _verify(model_entries, cand.parent),
                "other_models": _verify(other_entries, cand.parent),
                "shared": _verify(shared_entries, cand.parent),
                "verification_scope":
                    "四分桶核验：model_subdir（当前<model>/*）/ other_models"
                    "（其余模型子目录/*）/ shared（真正共享无前缀）/ "
                    "n_entries_total（全 manifest）；字节级与 LF 归一化一致数"
                    "分别记录",
            }
            zones_override = None
            if zones_path is not None:
                zf = Path(zones_path)
                same = zf.resolve() == (Path(model_dir) / "zones.json") \
                    .resolve()
                zones_override = {
                    "path": str(zf), "sha256": _sha256(zf),
                    "overrides_model_dir_zones": not same,
                }
            ev["zones_override"] = zones_override
            return ev
    return None


def load_model_dir(model_dir, zones_path=None, calib_path=None,
                   allow_defaults=False):
    """统一加载 + 正式严格校验。返回计算所需全部对象与 meta。"""
    model_dir = Path(model_dir)
    dets_p = model_dir / "dets.csv"
    tracks_p = model_dir / "tracks.csv"
    status_p = model_dir / "frame_status.csv"
    summary_p = model_dir / "run_summary.json"
    curve_p = model_dir / "count_curve.csv"
    for p in (dets_p, tracks_p, summary_p):
        if not p.exists():
            raise ValueError(f"模型目录缺少必需文件: {p}")
    if not status_p.exists() and not allow_defaults:
        raise ValueError(
            "正式消费缺少 frame_status.csv（不默认缺失帧为 valid；历史兼容"
            "请显式 --allow-defaults）")

    # 复用 v1.3 契约检查器（正式模式硬失败；--allow-defaults 为兼容模式）
    rep = _check_contract_v13(model_dir, allow_defaults)
    if rep.errors:
        raise ValueError("契约 v1.3 校验拒绝：\n- " + "\n- ".join(rep.errors))

    run_meta = zm.load_run_metadata(summary_p)
    summary_raw = json.loads(summary_p.read_text(encoding="utf-8"))
    dets, det_meta = zo.load_dets(dets_p)
    tracks, track_meta = zm.load_tracks(tracks_p)
    # 轻量适配（复审 P0.2）：v1.3 正式 dets.csv 表头固定 7 列、不含绑定列；
    # 检测层绑定采用 delivery 级声明（run_summary，已由 v1.3 检查器与
    # tracks 绑定列双向核验），向 det_meta 补齐后供 occupancy 绑定验证。
    for k in ("camera_id", "image_width", "image_height",
              "coordinate_system"):
        if det_meta.get(k) in (None, "") \
                and summary_raw.get(k) not in (None, ""):
            det_meta[k] = str(summary_raw[k])
    frame_status = rv.load_frame_status_strict(status_p) \
        if status_p.exists() else {}
    if allow_defaults:
        for f in range(run_meta["n_frames"]):
            frame_status.setdefault(f, zm.VALID)
    zones_file = Path(zones_path) if zones_path else model_dir / "zones.json"
    if not zones_file.exists():
        raise ValueError(f"区域文件缺失: {zones_file}（可用 --zones 显式指定）")
    zones, zones_meta = zm.load_zones_v1(zones_file)
    calib, calib_source, calib_file = _resolve_calibration(model_dir, calib_path)

    errs = rv.validate_run_strict(
        dets, det_meta, tracks, track_meta, frame_status,
        run_meta["fps"], run_meta["n_frames"], run_meta, zones_meta)
    if not allow_defaults:
        # 正式固定帧率验收范围声明（P0.3）；历史兼容模式不套用本轮口径
        errs += rv.validate_summary_formal(summary_raw)
    if errs:
        raise ValueError("正式严格校验拒绝：\n- " + "\n- ".join(errs))
    # 标定适用性：不拒绝人数消费，仅登记阻断原因（物理指标输出 None+原因）。
    # raw_calib 与 effective_calib 严格区分（复审 P0.1）：存在阻断原因时
    # 计算模块实际禁用物理标定（effective valid=False，原因携带），而非
    # 仅记录 meta.applicable=false；原始标定指纹/版本/原因保留于 meta。
    calib_blockers = rv.validate_calibration_binding(
        calib, det_meta, track_meta, zones_meta, run_meta)
    raw_calib = calib
    if calib is not None and calib_blockers:
        calib = zm._invalid_calib(
            calib.version, calib.camera_id, calib.source, calib.image_size,
            calib.gcp, calib.verification,
            "calibration_blocked: " + "; ".join(calib_blockers))
    return {
        "run_meta": run_meta, "dets": dets, "det_meta": det_meta,
        "tracks": tracks, "track_meta": track_meta,
        "frame_status": frame_status, "zones": zones,
        "zones_meta": zones_meta, "calib": calib,
        "raw_calib": raw_calib,
        "zones_file": zones_file, "model_dir": str(model_dir),
        "calib_source": calib_source, "calib_file": str(calib_file) \
            if calib_file else None,
        "calib_blockers": calib_blockers,
        "manifest": _manifest_evidence(model_dir, zones_file, zones_path),
        "contract_warnings": rep.warnings,
        "allow_defaults": allow_defaults,
        "input_files": {
            "dets.csv": dets_p, "tracks.csv": tracks_p,
            "frame_status.csv": status_p, "run_summary.json": summary_p,
            "count_curve.csv": curve_p, "zones.json": zones_file,
            **({"calib.json": calib_file} if calib_file else {}),
        },
    }


def joint_consume(loaded, coverage_min=0.8, window_frames=300,
                  step_frames=300, zone_cfgs=None, min_samples=None):
    """执行双源消费并返回合并结果（见模块 docstring）。

    zone_cfgs（PR #22 复审 P0.3 接线 + 本轮裁定 §三 对账）：
    {区域名: M2 四轴+额外配置 dict}。提供时按链路 外部区域配置 → M2
    适用性 → M1 动态计算 处理：逐区域运行
    csi_applicability.evaluate_applicability，将
    main_direction_effective.vector **实际传入**
    DynamicConfig.main_directions（不得仅登记配置而不生效），配置版本
    单独进入 meta.main_direction_config；M2 适用性输出留存于
    meta.csi_applicability 供窗口适配与 M4 门控消费。
    **对账规则**：zone_cfgs 不得含未知区域（显式拒绝）；真实 ROI 中
    存在但缺少配置的区域 → region_config_missing（该域不可评估）；
    配置 zone_type 与真实 ROI zone_type 冲突 → config_invalid（不得借
    错误 open 配置解除 corridor 的 D6 关键性）；主方向仅 corridor
    生效（M2 拒绝）；非法会签状态显式拒绝（M2 validate_signoffs）。

    窗口/门控参数经 csi_rules.normalize_window_config 共享规范化入口
    （本轮裁定 §三）：min_samples 默认取 csi_rules 默认（5），同一实际
    参数驱动 dynamic、adapter 与 gate；meta.window_config 记录实际
    窗口长度、步长、覆盖率门槛与样本数。
    """
    wc = cr.normalize_window_config({
        "coverage_min": coverage_min,
        "min_samples": cr.DEFAULT_PARAMS["min_samples"]
        if min_samples is None else min_samples,
        "window_frames": window_frames, "step_frames": step_frames})
    coverage_min = wc["coverage_min"]
    min_samples = wc["min_samples"]
    window_frames = wc["window_frames"]
    step_frames = wc["step_frames"]
    run_meta = loaded["run_meta"]
    fps = run_meta["fps"]
    n_frames = run_meta["n_frames"]
    frame_status = loaded["frame_status"]
    zones = loaded["zones"]
    zones_meta = loaded["zones_meta"]
    calib = loaded["calib"]

    occ = zo.compute_occupancy(
        loaded["dets"], zones, fps, n_frames=n_frames,
        frame_status=frame_status, calibration=calib,
        zones_meta=zones_meta, det_meta=loaded["det_meta"])
    v1 = zm.compute(loaded["tracks"], zones, fps, n_frames=n_frames,
                    frame_status=frame_status, calibration=calib,
                    zones_meta=zones_meta, track_meta=loaded["track_meta"])
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = v1

    # ---- PR #22 复审 P0.3 + 本轮裁定 §三：M2 适用性 → 主方向实际
    # 传入动态计算 + zone_cfgs 对账 --------------------------------------
    main_directions, md_versions, app_map = {}, {}, {}
    if zone_cfgs:
        unknown = sorted(set(zone_cfgs) - set(zone_names))
        if unknown:
            raise ValueError(
                f"zone_cfgs 含未知区域 {unknown}（显式拒绝；区域配置"
                f"必须与真实 ROI 一致）")
        roi_type = {zz.name: zz.zone_type for zz in zones}
        for z in zone_names:
            cfg = (zone_cfgs or {}).get(z)
            if cfg is None:
                # 缺少区域配置：该域明确不可评估（配置未就绪），不静默
                app_map[z] = {
                    "applicable": [], "critical": [], "not_applicable": [],
                    "config_not_ready": [{"domain": "ALL",
                                          "reason": "region_config_missing"}],
                    "config_invalid": [], "diagnostic_only": [],
                    "region_config_missing": True,
                    "topology_pending_signoff": True,
                    "formal_scoring_permitted": False,
                    "main_direction_effective": None}
                continue
            if cfg.get("zone_type") != roi_type.get(z):
                # 区域类型冲突：显式拒绝（不得借错误 open 配置解除
                # corridor 的 D6 关键性）
                app_map[z] = {
                    "applicable": [], "critical": [], "not_applicable": [],
                    "config_not_ready": [],
                    "config_invalid": [
                        f"zone_type 对账冲突：配置 {cfg.get('zone_type')!r}"
                        f" vs 真实 ROI {roi_type.get(z)!r}"],
                    "diagnostic_only": [],
                    "main_direction_effective": None}
                continue
            so = cfg.get("signoffs")
            app = m2.evaluate_applicability(
                {k: v for k, v in cfg.items() if k != "signoffs"}, so)
            app_map[z] = app
            md_eff = app.get("main_direction_effective")
            if md_eff is not None:
                main_directions[z] = md_eff["vector"]
                md_versions[z] = md_eff["version"]

    dyn = zd.compute_dynamic(
        obs_rows, track_rows, frame_rows, zone_names, summary_rows, quality,
        zd.DynamicConfig(fps=fps, window_frames=window_frames,
                         step_frames=step_frames, coverage_min=coverage_min,
                         min_samples=min_samples,
                         main_directions=main_directions or None))

    # per-frame 双源人数（0/None 语义：无效帧 None，真实空场 0）
    per_frame = []
    det_counts = {z: occ["zones"][z].get("frame_counts", {})
                  for z in occ["zones"]}
    for row in frame_rows:
        fi = row[0]
        st = frame_status.get(fi, zm.VALID)
        entry = {"frame_id": fi, "status": st,
                 "det": {}, "track_ref": {}}
        for i, z in enumerate(zone_names):
            if st == zm.VALID:
                entry["det"][z] = det_counts.get(z, {}).get(str(fi), 0)
                entry["track_ref"][z] = row[i + 1]
            else:
                entry["det"][z] = None
                entry["track_ref"][z] = None
        per_frame.append(entry)

    # 轨迹观测/检出数量比（有效帧口径；分母 0 → None）
    n_det = sum(1 for r in loaded["dets"]
                if frame_status.get(r["frame_id"]) == zm.VALID)
    n_trk = sum(1 for r in loaded["tracks"]
                if frame_status.get(r["frame_id"]) == zm.VALID)
    ratio = (round(n_trk / n_det, 6) if n_det > 0 else None)

    # 轨迹层对账（与检测层独立）：区域/区外/全局 vs summary 登记。
    # 校验 区域之和 + outside == global == 登记值；缺登记值 → reconciles
    # 为 None（不声称完成正式登记对账，复审 P0.3）。
    track_zone = {z: 0 for z in zone_names}
    track_outside = 0
    for r in loaded["tracks"]:
        if frame_status.get(r["frame_id"], zm.VALID) != zm.VALID:
            continue
        px, py = (r["x1"] + r["x2"]) / 2.0, r["y2"]
        zz, _ = zm.assign_zone_v1(px, py, zones)
        if zz == zm.OUTSIDE:
            track_outside += 1
        else:
            track_zone[zz] += 1
    track_registered = run_meta.get("tracked_persons")
    det_registered = run_meta.get("detected_persons")

    def _recon(zone_counts, outside_n, global_n, registered):
        internal_ok = (sum(zone_counts.values()) + outside_n) == global_n
        if registered is None:
            return {"zones": zone_counts, "outside": outside_n,
                    "global": global_n, "summary_registered": None,
                    "zones_plus_outside_equals_global": internal_ok,
                    "reconciles": None}
        return {"zones": zone_counts, "outside": outside_n,
                "global": global_n, "summary_registered": registered,
                "zones_plus_outside_equals_global": internal_ok,
                "reconciles": bool(internal_ok and registered == global_n)}

    # 对齐动态窗口的双源统计 + 统一路径窗口密度 + 低覆盖降级
    windows = []
    for w in dyn.get("windows", []):
        s, e = w["frame_start"], w["frame_end"]
        vf = [f for f in range(s, e + 1)
              if frame_status.get(f, zm.VALID) == zm.VALID]
        cov = round(len(vf) / (e - s + 1), 6) if e >= s else None
        wout = {"frame_start": s, "frame_end": e, "frames_valid": len(vf),
                "valid_frame_coverage": cov,
                "degraded_low_coverage": bool(cov is not None
                                              and cov < coverage_min)}
        if vf:
            wout["det"] = {}
            wout["track_ref"] = {}
            wout["window_density"] = {}
            for z in zone_names:
                wout["det"][z] = {
                    "mean_per_frame_valid": round(
                        sum(det_counts.get(z, {}).get(str(f), 0) for f in vf)
                        / len(vf), 6),
                    "peak": max((det_counts.get(z, {}).get(str(f), 0)
                                 for f in vf), default=0)}
                vals = [row[i + 1] for row in frame_rows
                        for i, zz in enumerate(zone_names)
                        if zz == z and row[0] in vf and row[i + 1] is not None]
                wout["track_ref"][z] = {
                    "mean_per_frame_valid": round(sum(vals) / len(vf), 6)
                    if vals else None,
                    "peak": max(vals) if vals else None}
                # 统一路径窗口密度：聚合 occupancy 可靠物理分子，
                # 不从图像人数重算（复审 P0.1）；叠加窗口级评分资格门控
                # （低覆盖不得仅凭密度局部资格进入 CSI，复审 P0.2）
                wout["window_density"][z] = zo.apply_window_scoring_gate(
                    zo.window_density(occ["zones"][z]["density"], vf),
                    cov, coverage_min)
        else:
            wout["det"] = None
            wout["track_ref"] = None
            wout["window_density"] = None
        windows.append(wout)

    return {
        "meta": {
            "model_dir": str(loaded.get("model_dir", "")),
            "zones_file": str(loaded["zones_file"]),
            "roi_version": _sha256(loaded["zones_file"]),
            "contract_version": CONTRACT_VERSION,
            "mode": "historical_compat(--allow-defaults)"
            if loaded.get("allow_defaults") else "formal_strict",
            "window_config": {"window_frames": window_frames,
                               "step_frames": step_frames,
                               "coverage_min_candidate": coverage_min,
                               "min_samples_candidate": min_samples},
            "main_direction_config": {
                "effective": {z: list(v) for z, v in
                              main_directions.items()},
                "versions": md_versions,
                "note": "主方向按地面坐标口径（单主方向边界，双向通道"
                        "保持待验证范围）；配置版本单独登记，不新增"
                        "DynamicConfig 版本参数",
            },
            "csi_applicability": app_map,
            "csi_rules_config_version": cr.RULES_CONFIG_VERSION,
            "input_files": {k: (_sha256(p) if Path(p).exists() else None)
                            for k, p in loaded["input_files"].items()},
            "manifest": loaded["manifest"],
            "calibration": {
                "source": loaded["calib_source"],
                "applicable": not loaded["calib_blockers"],
                "effective": ("active" if not loaded["calib_blockers"]
                              else "disabled（阻断原因见 blockers）"),
                "blockers": loaded["calib_blockers"],
                "raw_version": loaded["raw_calib"].version
                if loaded["raw_calib"] else None,
                "raw_session": loaded["raw_calib"].session
                if loaded["raw_calib"] else None,
                "session": calib.session if calib else None,
                "version": calib.version if calib else None,
                "sha256": _sha256(loaded["calib_file"])
                if loaded["calib_file"] else None,
            },
            "contract_warnings": loaded["contract_warnings"],
            "fps": fps, "n_frames": n_frames,
            "session_id": run_meta.get("session_id"),
        },
        "per_frame": per_frame,
        "windows": windows,
        "ratio": {"track_obs_to_det_ratio": ratio,
                  "numerator": n_trk, "denominator": n_det,
                  "semantics": "observation_ratio_not_recall",
                  "note": "轨迹观测数/检出数；无关联索引证明，不宣称真实"
                          "召回率；分母为 0 时 None"},
        "det_occupancy": occ,
        "det_reconciliation": _recon(
            {z: occ["zones"][z]["det_persons"] for z in zone_names},
            occ["outside"]["det_persons"], occ["global"]["det_persons"],
            det_registered),
        "track_reconciliation": _recon(
            track_zone, track_outside, n_trk, track_registered),
        "dynamic_digest": dyn,
        # PR #22 复审 P0.3：v1 驻留段随结果透传（窗口适配 D7 可靠停留
        # 口径消费；不改动 v1 计算语义）。列为 v1 track_summary 同构：
        # (tid, zone, frames, dwell_s, entered, exited, start, end,
        #  enter_class, exit_class, dwell_status)
        "v1_track_segments": track_rows,
    }


def main():
    ap = argparse.ArgumentParser(description="RQ2 双数据源联合消费入口")
    ap.add_argument("model_dir")
    ap.add_argument("--zones", default=None)
    ap.add_argument("--calib", default=None,
                    help="显式标定文件（优先）；未指定时读取模型目录 calib.json")
    ap.add_argument("--allow-defaults", action="store_true",
                    help="显式启用历史兼容/合成测试便捷默认（非正式验收路径）")
    ap.add_argument("--coverage-min", type=float, default=0.8,
                    help="低覆盖降级候选门槛（参数化，不冻结正式阈值）")
    ap.add_argument("--window-frames", type=int, default=300)
    ap.add_argument("--step-frames", type=int, default=300)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    loaded = load_model_dir(args.model_dir, args.zones, args.calib,
                            args.allow_defaults)
    result = joint_consume(loaded, coverage_min=args.coverage_min,
                           window_frames=args.window_frames,
                           step_frames=args.step_frames)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"已写出: {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
