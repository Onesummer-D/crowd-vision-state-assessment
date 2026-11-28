# -*- coding: utf-8 -*-
"""第二批B 动态指标手算/合成用例校验器。

校验规则（终审 §四）：
- 期望 JSON 树与实际结果树深比较：未知期望键直接报错（不允许静默跳过）、
  类型不符报错、None 只等于 None、数值容差 1e-9、拒绝 NaN/inf；
- 每例可选 config.json 覆盖 DynamicConfig 与 v1 n_frames；
- 覆盖场景：静止/正常通行/双向运动/逆向运动/轨迹中断/异常时间戳/无标定/
  绑定失败/全窗口无效/真实空场/跨窗口滞留/趋势。

用法(在 code/ 目录下):
    python tests/run_hand_cases_dynamic.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_dynamic as zd      # noqa: E402

BASE = Path(__file__).resolve().parent / "hand_cases_dynamic"
FPS = 10.0


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _cmp(got, exp, label, errs):
    if _is_num(got) and isinstance(got, float) and not math.isfinite(got):
        errs.append(f"{label}: 非有限指标 {got}")
        return
    if isinstance(exp, dict):
        if not isinstance(got, dict):
            errs.append(f"{label}: 期望对象 实际{type(got).__name__}")
            return
        for k, v in exp.items():
            if k not in got:
                errs.append(f"{label}.{k}: 实际结果缺失该键")
            else:
                _cmp(got[k], v, f"{label}.{k}", errs)
    elif isinstance(exp, list):
        if not isinstance(got, list) or len(got) != len(exp):
            errs.append(f"{label}: 期望列表{exp!r:.80} 实际{got!r:.80}")
            return
        for i, (g, e) in enumerate(zip(got, exp)):
            _cmp(g, e, f"{label}[{i}]", errs)
    elif exp is None:
        if got is not None:
            errs.append(f"{label}: 期望空值(不可评估) 实际{got}")
    elif got is None:
        errs.append(f"{label}: 期望{exp!r} 实际空值(不可评估)")
    elif isinstance(exp, bool):
        if bool(got) != exp:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    elif isinstance(exp, str):
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")
    elif _is_num(exp):
        if not _is_num(got) or abs(got - exp) > 1e-9:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    else:
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")


def run_case(case_dir):
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    errs = []
    cfg_j = {}
    cfg_path = case_dir / "config.json"
    if cfg_path.exists():
        cfg_j = json.loads(cfg_path.read_text(encoding="utf-8"))
    zones, zones_meta = zm.load_zones_v1(case_dir / "zones.json")
    tracks, track_meta = zm.load_tracks(case_dir / "tracks.csv")
    status_path = case_dir / "frame_status.csv"
    frame_status = zm.load_frame_status(status_path if status_path.exists() else None)
    calib = zm.load_calibration(case_dir / "calib.json") \
        if (case_dir / "calib.json").exists() else None
    out = zm.compute(tracks, zones, cfg_j.get("fps", FPS),
                     n_frames=cfg_j.get("n_frames"),
                     frame_status=frame_status, calibration=calib,
                     zones_meta=zones_meta, track_meta=track_meta)
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = out
    cfg = zd.DynamicConfig(
        fps=cfg_j.get("fps", FPS),
        window_frames=cfg_j.get("window_frames", 10),
        step_frames=cfg_j.get("step_frames", 10),
        v_stationary=cfg_j.get("v_stationary", 0.1),
        theta_stag_s=cfg_j.get("theta_stag_s", 2.0),
        min_samples=cfg_j.get("min_samples", 3),
        coverage_min=cfg_j.get("coverage_min", 0.8),
        main_directions=cfg_j.get("main_directions"),
        trend_eps=cfg_j.get("trend_eps", 1e-9),
        min_trend_points=cfg_j.get("min_trend_points", 5),
        lost_frames=cfg_j.get("lost_frames", 5),
        timeout_frames=cfg_j.get("timeout_frames", 10),
    )
    result = zd.compute_dynamic(obs_rows, track_rows, frame_rows, zone_names,
                                summary_rows, quality, cfg)
    if "v1_quality" in exp:
        _cmp(quality, exp.pop("v1_quality"), "v1质量", errs)
    _cmp(result, exp, "dynamic", errs)
    return errs


def _run_dynamic(case_dir, tracks=None, n_frames=None):
    """执行 v1 + 动态管线；可注入截断后的轨迹与 n_frames。"""
    cfg_j = {}
    cfg_path = case_dir / "config.json"
    if cfg_path.exists():
        cfg_j = json.loads(cfg_path.read_text(encoding="utf-8"))
    zones, zones_meta = zm.load_zones_v1(case_dir / "zones.json")
    if tracks is None:
        tracks, track_meta = zm.load_tracks(case_dir / "tracks.csv")
    else:
        _, track_meta = zm.load_tracks(case_dir / "tracks.csv")
    status_path = case_dir / "frame_status.csv"
    frame_status = zm.load_frame_status(status_path if status_path.exists() else None)
    calib = zm.load_calibration(case_dir / "calib.json") \
        if (case_dir / "calib.json").exists() else None
    if n_frames is None:
        n_frames = cfg_j.get("n_frames")
    out = zm.compute(tracks, zones, cfg_j.get("fps", FPS),
                     n_frames=n_frames,
                     frame_status=frame_status, calibration=calib,
                     zones_meta=zones_meta, track_meta=track_meta)
    cfg = zd.DynamicConfig(
        fps=cfg_j.get("fps", FPS),
        window_frames=cfg_j.get("window_frames", 10),
        step_frames=cfg_j.get("step_frames", 10),
        v_stationary=cfg_j.get("v_stationary", 0.1),
        theta_stag_s=cfg_j.get("theta_stag_s", 2.0),
        min_samples=cfg_j.get("min_samples", 3),
        coverage_min=cfg_j.get("coverage_min", 0.8),
        main_directions=cfg_j.get("main_directions"),
        trend_eps=cfg_j.get("trend_eps", 1e-9),
        min_trend_points=cfg_j.get("min_trend_points", 5),
        lost_frames=cfg_j.get("lost_frames", 5),
        timeout_frames=cfg_j.get("timeout_frames", 10),
    )
    return zd.compute_dynamic(out[5], out[1], out[0], out[3], out[2], out[4],
                              cfg)


def prefix_consistency_check():
    """复审场景3：相同前缀、不同未来轨迹的在线输出一致性。

    取 case_dyn_13 的 39 帧输入跑全量，再将轨迹截断到前 20 帧（未来轨迹
    不同）重跑；前 2 个窗口的全部输出必须逐键相等（JSON 深比较）。
    若在线指标依赖未来数据（未来信息泄漏），截断后前缀窗口输出会变化。"""
    case_dir = BASE / "case_dyn_13_disappear_empty_windows"
    full = json.loads(json.dumps(_run_dynamic(case_dir), ensure_ascii=False))
    tracks, _ = zm.load_tracks(case_dir / "tracks.csv")
    cut = 19    # 保留帧 0..19（前 2 个窗口）
    trunc = [dict(r) for r in tracks if r["frame_id"] <= cut]
    part = json.loads(json.dumps(_run_dynamic(case_dir, tracks=trunc,
                                             n_frames=cut + 1),
                                 ensure_ascii=False))
    errs = []
    _cmp(part["windows"], full["windows"][:2], "前缀一致性", errs)
    return errs


# ---------------------------------------------------------------- 因果性回归
# 复审 §二：真正具有不同未来轨迹的对照测试。共同前缀内已完成窗口的全部
# 在线输出必须在所有未来变体（含截断）之间逐键一致。
# 区域夹具：A = x∈[0,100]，B = x∈[120,220]，100–120 之间为区外。
_ZONES_GAP = {"zones": [
    {"name": "A", "x1": 0, "y1": 0, "x2": 100, "y2": 100},
    {"name": "B", "x1": 120, "y1": 0, "x2": 220, "y2": 100},
]}


def _causality_fixture_dir():
    """临时夹具目录：gap 区域定义 + d15 合成标定（绑定校验跳过）。"""
    d = Path(tempfile.mkdtemp())
    (d / "zones.json").write_text(json.dumps(_ZONES_GAP, ensure_ascii=False),
                                  encoding="utf-8")
    calib = (BASE / "case_dyn_15_boundary_confirmed_exit" / "calib.json") \
        .read_text(encoding="utf-8")
    (d / "calib.json").write_text(calib, encoding="utf-8")
    return d


def _write_tracks_csv(d, rows):
    import csv as _csv
    import io as _io
    buf = _io.StringIO()
    w = _csv.writer(buf)
    w.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1",
                "x2", "y2", "conf"])
    for r in rows:
        w.writerow(r)
    (d / "tracks.csv").write_text(buf.getvalue(), encoding="utf-8")


def _in_a(f):
    return (f, f / 10.0, 1, 40, 30, 60, 50, 0.9)      # 落脚点 (50,50) ∈ A


def _in_b(f):
    return (f, f / 10.0, 1, 150, 30, 170, 50, 0.9)    # 落脚点 (160,50) ∈ B


def _outside(f):
    return (f, f / 10.0, 1, 100, 30, 120, 50, 0.9)    # 落脚点 (110,50) 区外


def _run_causality(d, rows, n_frames, frame_status=None):
    """运行一个因果性变体；frame_status 为 CSV 文本（None 表示无帧状态文件）。

    夹具管理修复（复审 P0.2）：帧状态由调用方显式传入，不得由本函数
    静默删除——否则无效帧条件不实际参与计算，因果性断言形同虚设。"""
    _write_tracks_csv(d, rows)
    fs_path = d / "frame_status.csv"
    if frame_status is None:
        if fs_path.exists():
            fs_path.unlink()
    else:
        fs_path.write_text(frame_status, encoding="utf-8")
    return json.loads(json.dumps(_run_dynamic(d, n_frames=n_frames),
                                 ensure_ascii=False))


def _assert_same_prefix(errs, label, variants, n_prefix_windows=2,
                        extra_checks=None):
    """variants: {名称: 完整输出字典}；共同前缀的前 n 个窗口逐键一致。"""
    ref_name = next(iter(variants))
    ref = variants[ref_name]["windows"][:n_prefix_windows]
    for name, out in variants.items():
        _cmp(out["windows"][:n_prefix_windows], ref,
             f"{label}[{name}]", errs)
    if extra_checks:
        for name, out in variants.items():
            for desc, fn in extra_checks:
                try:
                    fn(out)
                except Exception as e:  # noqa: BLE001
                    errs.append(f"{label}[{name}] {desc}: {e}")


def causality_checks():
    """三组真正不同未来轨迹的对照（复审 §二）。

    S1 前缀在 A（0–19），未来分化：持续消失 / 返回 A / 进入 B / 出区滞留；
    S2 前缀内 A→outside（0–9 在 A，10–19 区外），未来：持续区外 /
      返回 A（outside→A）/ 进入 B（A→outside→B）——同时验证 outside 段
      确认区域退出（w1 的 A.out_confirmed == 1，全部变体一致）；
    S3 前缀含短时丢失（缺口 5–9，恰为 lost_frames 边界）与无效帧间隔
      （12–13 invalid），未来：消失 / 继续。
    截断运行（n_frames=20，未来轨迹被切除）也必须一致。"""
    errs = []
    d = _causality_fixture_dir()

    # —— S1：前缀在 A，四种未来 ——
    prefix = [_in_a(f) for f in range(20)]
    s1 = {
        "持续消失": _run_causality(d, prefix, 30),
        "返回A": _run_causality(
            d, prefix + [_in_a(f) for f in range(20, 30)], 30),
        "进入B": _run_causality(
            d, prefix + [_in_b(f) for f in range(20, 30)], 30),
        "出区滞留": _run_causality(
            d, prefix + [_outside(f) for f in range(20, 30)], 30),
        "截断": _run_causality(d, prefix, 20),
    }
    _assert_same_prefix(errs, "S1", s1)

    # —— S2：前缀内 A→outside，三种未来 + 截断 ——
    prefix2 = [_in_a(f) for f in range(10)] + [_outside(f) for f in range(10, 20)]
    s2 = {
        "持续区外": _run_causality(
            d, prefix2 + [_outside(f) for f in range(20, 30)], 30),
        "返回A": _run_causality(
            d, prefix2 + [_in_a(f) for f in range(20, 30)], 30),
        "进入B": _run_causality(
            d, prefix2 + [_in_b(f) for f in range(20, 30)], 30),
        "截断": _run_causality(d, prefix2, 20),
    }
    _assert_same_prefix(errs, "S2", s2)

    def _check_a_exit_confirmed(out):
        fl = out["windows"][1]["zones"]["A"]["flow"]
        assert fl["out_confirmed"] == 1, \
            f"A→outside 退出须由区外段确认 out_confirmed=1: {fl}"
    _assert_same_prefix(errs, "S2退出确认", s2, extra_checks=[
        ("A.out_confirmed", _check_a_exit_confirmed)])

    # —— S3：短时丢失 + 无效帧间隔，两种未来 + 截断 ——
    # 夹具修复（复审 P0.2）：帧状态 CSV 由各变体显式持有，_run_causality
    # 不再静默删除；无效帧 12–13 必须实际参与计算（coverage 断言验证）。
    prefix3 = [_in_a(f) for f in range(5)] + [_in_a(f) for f in range(10, 20)]
    fs3 = "frame_id,status\n" + "\n".join(
        [f"{i},invalid" for i in (12, 13)] +
        [f"{i},valid" for i in range(20) if i not in (12, 13)]) + "\n"
    fs30 = "frame_id,status\n" + "\n".join(
        [f"{i},invalid" for i in (12, 13)] +
        [f"{i},valid" for i in range(30) if i not in (12, 13)]) + "\n"
    s3 = {
        "消失": _run_causality(d, prefix3, 30, frame_status=fs30),
        "继续": _run_causality(
            d, prefix3 + [_in_a(f) for f in range(20, 30)], 30,
            frame_status=fs30),
        "截断": _run_causality(d, prefix3, 20, frame_status=fs3),
    }
    _assert_same_prefix(errs, "S3", s3)

    def _check_invalid_frames_participate(out):
        # 无效帧 12–13 实际参与计算：w1=[10,19] 含两帧无效 → 覆盖率 0.8，
        # 其余窗口 1.0；若帧状态被静默删除，w1 覆盖率将为 1.0（夹具失效即
        # 此断言失败）。
        covs = [w["coverage"] for w in out["windows"]]
        assert abs(covs[1] - 0.8) <= 1e-9, \
            f"w1 覆盖率应反映无效帧 12–13（0.8）: {covs[1]}"
        assert all(abs(c - 1.0) <= 1e-9 for i, c in enumerate(covs)
                   if i != 1), f"无效帧不得外溢到其他窗口: {covs}"
    _assert_same_prefix(errs, "S3无效帧参与", s3, extra_checks=[
        ("无效帧实际参与", _check_invalid_frames_participate)])

    # —— S4：窗口内丢失 × 四未来（复审 P0.2 新增）——
    # 共同前缀：0–13 在 A（appearance 0），14 起身份丢失（丢失发生在
    # 窗口 w1=[10,19] 内部）；未来：持续消失 / 恢复到 A / 出现在 B / 截断。
    # 共同历史窗口 w0、w1 的全部在线输出必须逐键一致——退出事件不得
    # 用"轨迹终止"未来知识在缺席首帧表达；失活（13+10=23）与恢复/跨界
    # （20）均按实际发生时刻在 w2 表达。
    prefix4 = [_in_a(f) for f in range(14)]
    s4 = {
        "持续消失": _run_causality(d, prefix4, 30),
        "恢复到A": _run_causality(
            d, prefix4 + [_in_a(f) for f in range(20, 30)], 30),
        "出现在B": _run_causality(
            d, prefix4 + [_in_b(f) for f in range(20, 30)], 30),
        "截断": _run_causality(d, prefix4, 20),
    }
    _assert_same_prefix(errs, "S4", s4)

    def _check_s4_occurrence_times(out, label):
        if label == "截断":
            return    # 截断只有 w0/w1，无 w2 发生时刻断言
        w2 = out["windows"][2]
        if label == "持续消失":
            # 失活可知时刻 = 末次观测 13 + timeout 10 = 23 ∈ w2：
            # 以 disappearance（非 confirmed）表达一次。
            fl = w2["zones"]["A"]["flow"]
            assert fl["out_disappearance"] == 1 and fl["out_confirmed"] == 0, \
                f"持续消失应在 w2 表达失活 disappearance=1: {fl}"
        elif label == "恢复到A":
            fl = w2["zones"]["A"]["flow"]
            assert fl["in_gap"] == 1 and fl["out_gap"] == 1 \
                and fl["out_disappearance"] == 0, \
                f"恢复到A应按实际发生时刻表达 gap 进出（20 帧）: {fl}"
        elif label == "出现在B":
            fa = w2["zones"]["A"]["flow"]
            fb = w2["zones"]["B"]["flow"]
            # A 段 0-13 以缺口结束、后继为 B 区段 → 退出分类 cross_gap
            # （跨区有缺口），可用时刻 = 后继段首帧 20。
            assert fa["out_cross_gap"] == 1 and fa["out_disappearance"] == 0, \
                f"A 退出按 cross_gap 表达于 20 帧: {fa}"
            assert fb["in_cross_gap"] == 1, \
                f"B 进入按 cross_gap 表达于 20 帧: {fb}"
    for name, out in s4.items():
        try:
            _check_s4_occurrence_times(out, name)
        except Exception as e:  # noqa: BLE001
            errs.append(f"S4[{name}] 按实际发生时刻表达: {e}")

    # —— S5：当前窗口内已达 timeout，未来窗口才重新出现（验收边界 2）——
    # 共同前缀：0–13 在 A，14 起丢失；timeout=10 → 失活可知时刻 23 ∈ w2。
    # 未来：持续消失 / 超时后恢复A（25）/ 超时后跨区B（25）/ 截断（n=20）。
    # 未来后继段（25 > 23）不得推迟历史失活事件：失活必须按 23 以
    # disappearance 表达，后继段仅作新进入事件；共同历史窗口逐键一致。
    prefix5 = [_in_a(f) for f in range(14)]
    s5 = {
        "持续消失": _run_causality(d, prefix5, 30),
        "超时后恢复A": _run_causality(
            d, prefix5 + [_in_a(f) for f in range(25, 30)], 30),
        "超时后跨区B": _run_causality(
            d, prefix5 + [_in_b(f) for f in range(25, 30)], 30),
        "截断": _run_causality(d, prefix5, 20),
    }
    _assert_same_prefix(errs, "S5", s5, n_prefix_windows=2)
    # 注：w2（20–29）含未来分化点（恢复/跨界发生在 25），不做全窗口深比较；
    # 失活事件侧的跨变体一致性由 _check_s5_not_delayed 按键断言
    #（A.out_disappearance 三变体必须一致且 == 1，不得被后继段推迟）。

    def _check_s5_not_delayed(out, label):
        if label == "截断":
            return
        w2 = out["windows"][2]
        fa = w2["zones"]["A"]["flow"]
        # 失活事件在 23（w2）按 disappearance 表达，不得被 25 的后继段推迟：
        # 三个完整变体的 A.out_disappearance 必须一致且 == 1。
        assert fa["out_disappearance"] == 1 and fa["out_confirmed"] == 0, \
            f"失活不得被未来后继段推迟/改写: {fa}"
        if label == "超时后恢复A":
            assert fa["in_gap"] == 1, \
                f"恢复段应作新进入事件（in_gap@25）: {fa}"
        elif label == "超时后跨区B":
            fb = w2["zones"]["B"]["flow"]
            assert fb["in_cross_gap"] == 1, \
                f"跨区后继段应作新进入事件（in_cross_gap@25）: {fb}"
    for name, out in s5.items():
        try:
            _check_s5_not_delayed(out, name)
        except Exception as e:  # noqa: BLE001
            errs.append(f"S5[{name}] 失活不被未来推迟: {e}")
    return errs


def main():
    failures = 0
    for case in sorted(BASE.iterdir()):
        if not case.is_dir():
            continue
        errs = run_case(case)
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] {case.name}")
        for e in errs:
            print("   ", e)
        failures += bool(errs)
    errs = prefix_consistency_check()
    status = "PASS" if not errs else "FAIL"
    print(f"[{status}] prefix_consistency（相同前缀不同未来轨迹）")
    for e in errs:
        print("   ", e)
    failures += bool(errs)
    errs = causality_checks()
    status = "PASS" if not errs else "FAIL"
    print(f"[{status}] causality（真不同未来轨迹：S1 四未来 / S2 区外跨界 / "
          f"S3 丢失+无效帧（夹具修复）/ S4 窗口内丢失四未来 / "
          f"S5 超时后恢复跨区不失活推迟）")
    for e in errs:
        print("   ", e)
    failures += bool(errs)
    print("ALL PASS" if not failures else f"{failures} case(s) FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
