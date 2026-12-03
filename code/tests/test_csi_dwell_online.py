# -*- coding: utf-8 -*-
"""D7 第一批独立测试：可靠在线停留下界候选统计验收（终审裁定 §四）。

覆盖（至少）十项：
1.  两个区域不同停留时间，奇数及偶数样本中位数手算；
2.  窗末在场、离场、跨区、区外观测；
3.  短时丢失、历史身份暂存、estimated 排除；
4.  丢失后重新出现，不拼接缺口；
5.  未知进入时刻的可靠观测下界；
6.  同窗去重、跨窗持续及重叠窗口统计；
7.  真实零值、无样本、样本不足及低覆盖；
8.  无效末帧、缺帧、异常时间戳、重复身份及非法输入；
9.  相同历史前缀、不同未来离开时刻/未来缺口/最终质量状态，历史窗口
    候选值、样本、资格及原因均保持一致（前缀因果性）；
10. 实际调用 M1 区域指标模块（zone_metrics_v1）生成观测产物，与手算核对。

明确区分：本文件全部为**合成测试**（除 §10 为**实际 M1 模块调用**、
仍使用合成轨迹输入）；不含真实现场采集结果，不冒充真实实验。

用法（仓库根目录）：
    python code/tests/test_csi_dwell_online.py
"""
import csv
import json
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_dwell_online as d7               # noqa: E402
import zone_metrics_v1 as zm               # noqa: E402  只读对接（M1 接线测试）

FPS = 10.0
DT = 1.0 / FPS
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def expect_error(fn, name):
    try:
        fn()
    except ValueError:
        print(f"[PASS] {name}")
    except Exception as e:  # noqa: BLE001
        FAILS.append(name)
        print(f"[FAIL] {name} 异常类型不符: {type(e).__name__}: {e}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} 期望 ValueError 未抛出")


def obs(f, tid, zone="A", ts=None, st="ok"):
    """合成观测行（OBSERVATION_HEADER 列序）。"""
    return [f, f * DT if ts is None else ts, tid, zone,
            10.0, 10.0, None, None, 0, 0, st]


def in_zone(tid, f0, f1, zone="A", st="ok"):
    return [obs(f, tid, zone, st=st) for f in range(f0, f1 + 1)]


def close(a, b):
    return a is not None and b is not None and abs(a - b) <= 1e-9


def run_stats(rows, zone="A", w0=0, w1=9, **kw):
    kw.setdefault("session_id", "sess-d7-synthetic")
    return d7.dwell_online_stats(rows, zone, w0, w1, FPS, **kw)


def sample_of(r, tid):
    for s in r["samples"]:
        if s["track_id"] == tid:
            return s
    return None


def reason_of(r, tid):
    for e in r["excluded"]:
        if e["track_id"] == tid:
            return e["reason"]
    return None


# ---------------------------------------------------------------- 主流程
def main():
    # == 1 两区域不同停留时间，奇数/偶数中位数手算 =========================
    rows = []
    rows += in_zone(1, 0, 9)            # A: 0.9 s
    rows += in_zone(2, 2, 9)            # A: 0.7 s
    rows += in_zone(3, 5, 9)            # A: 0.4 s
    rows += in_zone(4, 0, 9, zone="B")  # B: 0.9 s
    rows += in_zone(5, 7, 9, zone="B")  # B: 0.2 s
    rA = run_stats(rows, "A", min_samples=1)
    check("§1 A 区奇数样本中位数手算 0.7（[0.9,0.7,0.4]）",
          rA["n_persons"] == 3 and close(rA["median_lower_bound_s"], 0.7),
          str((rA["n_persons"], rA["median_lower_bound_s"])))
    rB = run_stats(rows, "B", min_samples=1)
    check("§1 B 区不同停留中位数手算 0.55（[0.9,0.2] 偶数取均值）",
          rB["n_persons"] == 2 and close(rB["median_lower_bound_s"], 0.55),
          str((rB["n_persons"], rB["median_lower_bound_s"])))
    rows4 = rows + in_zone(6, 8, 9)     # A 偶数：[0.9,0.7,0.4,0.1] → 0.55
    rA4 = run_stats(rows4, "A", min_samples=1)
    check("§1 A 区偶数样本中位数手算 0.55（[0.9,0.7,0.4,0.1]）",
          rA4["n_persons"] == 4 and close(rA4["median_lower_bound_s"], 0.55),
          str((rA4["n_persons"], rA4["median_lower_bound_s"])))

    # == 2 窗末在场/离场/跨区/区外观测 =====================================
    rows = []
    rows += in_zone(1, 0, 9)                    # 在场
    rows += in_zone(2, 0, 6)                    # 离场（末帧 6）
    rows += in_zone(3, 0, 6) + in_zone(3, 7, 9, zone="B")   # 跨区至 B
    rows += in_zone(4, 0, 9, zone="__outside__")            # 仅区外
    r = run_stats(rows, "A", min_samples=1)
    check("§2 窗末在场者入样本（lower 0.9，window_start）",
          sample_of(r, 1) is not None
          and close(sample_of(r, 1)["lower_bound_s"], 0.9)
          and sample_of(r, 1)["entry_basis"] == "window_start")
    check("§2 离场者排除（no_window_end_presence）",
          sample_of(r, 2) is None
          and reason_of(r, 2) == "no_window_end_presence")
    check("§2 跨区者排除（窗末在 B，不在 A 样本）",
          sample_of(r, 3) is None
          and reason_of(r, 3) == "no_window_end_presence")
    check("§2 区外观测者登记 not_in_zone",
          reason_of(r, 4) == "not_in_zone")
    rB = run_stats(rows, "B", min_samples=1)
    check("§2 跨区进入 B 者按 B 统计（observed_cross，lower 0.2）",
          sample_of(rB, 3) is not None
          and sample_of(rB, 3)["entry_basis"] == "observed_cross"
          and close(sample_of(rB, 3)["lower_bound_s"], 0.2),
          str(sample_of(rB, 3)))
    # 自区外直接进入（相邻帧跨界证据）
    rows = in_zone(1, 0, 4, zone="__outside__") + in_zone(1, 5, 9)
    r = run_stats(rows, "A", min_samples=1)
    check("§2 区外→区内相邻跨界 → observed_cross",
          sample_of(r, 1)["entry_basis"] == "observed_cross")

    # == 3 短时丢失/历史身份暂存/estimated 排除 =============================
    rows = in_zone(1, 0, 8)                     # 末帧 9 丢失（lost=1）
    r = run_stats(rows, "A", min_samples=1)
    check("§3 短时丢失（lost=1）无窗末在场证据 → 排除",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence")
    rows = in_zone(1, 0, 4)                     # 超时失活（lost=5 ≥ timeout?）
    r = run_stats(rows, "A", min_samples=1, timeout_frames=4)
    check("§3 超时失活（lost=5 ≥ timeout 4）→ 排除（仅诊断）",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence")
    # estimated：窗末观测时间戳重复（v1 口径 estimated 因素）
    rows = in_zone(1, 0, 8) + [obs(9, 1, "A", st="duplicate")]
    r = run_stats(rows, "A", min_samples=1)
    check("§3 estimated 排除：窗末 duplicate ts 不作可靠在场证据",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "window_end_ts_not_reliable")
    rows = in_zone(1, 0, 8) + [obs(9, 1, "A", st="bad_ts")]
    r = run_stats(rows, "A", min_samples=1)
    check("§3 estimated 排除：窗末 bad_ts 排除",
          reason_of(r, 1) == "window_end_ts_not_reliable")
    rows = in_zone(1, 0, 8) + [obs(9, 1, "A", st="out_of_order")]
    r = run_stats(rows, "A", min_samples=1)
    check("§3 estimated 排除：窗末 out_of_order 排除",
          reason_of(r, 1) == "window_end_ts_not_reliable")

    # == 4 丢失后重新出现，不拼接缺口 ======================================
    rows = in_zone(1, 0, 4) + in_zone(1, 7, 9)  # 缺口 5–6，最新前缀 7–9
    r = run_stats(rows, "A", min_samples=1)
    s = sample_of(r, 1)
    check("§4 重现者不拼接缺口：lower=0.2（7→9 帧），非 0.9",
          s is not None and close(s["lower_bound_s"], 0.2)
          and s["entry_basis"] == "reappearance_latest_prefix",
          str(s))

    # == 5 未知进入时刻的可靠观测下界 ======================================
    rows = in_zone(1, 5, 9)                     # 中途出现，进入未知
    r = run_stats(rows, "A", min_samples=1)
    s = sample_of(r, 1)
    check("§5 未知进入 → 可靠连续观测起点下界 0.4，标注 appearance",
          s is not None and close(s["lower_bound_s"], 0.4)
          and s["entry_basis"] == "appearance", str(s))

    # == 6 同窗去重、跨窗持续及重叠窗口 ====================================
    rows = []
    for tid in (1, 2, 3, 4, 5):
        rows += in_zone(tid, 0, 9)
    r = run_stats(rows, "A", min_samples=1)
    check("§6 同窗去重：5 轨迹各一样本，n_persons=5",
          r["n_persons"] == 5 and len(r["samples"]) == 5)
    # 跨窗持续：0–19 全程在区，两窗分别统计
    rows = in_zone(1, 0, 19)
    w1 = run_stats(rows, "A", 0, 9, min_samples=1)
    w2 = run_stats(rows, "A", 10, 19, min_samples=1)
    check("§6 跨窗驻留者每窗分别统计（两窗各 1 样本，均 window_start）",
          w1["n_persons"] == 1 and w2["n_persons"] == 1
          and sample_of(w2, 1)["entry_basis"] == "window_start")
    check("§6 重叠窗口（[0,9] 与 [5,14]）分别统计互不污染",
          close(sample_of(run_stats(rows, "A", 0, 9, min_samples=1), 1)
                ["lower_bound_s"], 0.9)
          and close(sample_of(run_stats(rows, "A", 5, 14, min_samples=1), 1)
                    ["lower_bound_s"], 0.9))
    check("§6 单轨迹下界随窗口推进单调不减（0.9 → 1.4）",
          close(sample_of(run_stats(rows, "A", 0, 14, min_samples=1), 1)
                ["lower_bound_s"], 1.4))
    # 群体中位数不要求单调：长停留者退出样本、短停留者进入可拉低中位
    # 手算：窗 [0,14] → t1/t2 各 1.4s，中位 1.4；窗 [0,19] → t1 增至 1.9s
    # （单轨迹单调），t2 已离场排除、t3 仅 0.2s 进入 → 中位 (1.9+0.2)/2=1.05
    rows_nm = in_zone(1, 0, 19) + in_zone(2, 0, 14) + in_zone(3, 17, 19)
    r_w1 = run_stats(rows_nm, "A", 0, 14, min_samples=1)
    r_w2 = run_stats(rows_nm, "A", 0, 19, min_samples=1)
    check("§6 群体中位数不要求单调（窗 [0,14] 中位 1.4 → 窗 [0,19] 中位 1.05）",
          close(r_w1["median_lower_bound_s"], 1.4)
          and close(r_w2["median_lower_bound_s"], 1.05),
          str((r_w1["median_lower_bound_s"], r_w2["median_lower_bound_s"])))

    # == 7 真实零值、无样本、样本不足、低覆盖 ================================
    rows = [obs(9, 1, "A")] + [obs(9, 2, "A")] + [obs(9, 3, "A")]
    r = run_stats(rows, "A", min_samples=3)
    check("§7 单次可靠观测 → 0.0 秒真实观测下界（非 None）",
          r["n_persons"] == 3 and r["median_lower_bound_s"] is not None
          and r["median_lower_bound_s"] == 0.0,
          str(r["median_lower_bound_s"]))
    rows = [obs(f, 1, "__outside__") for f in range(10)]
    r = run_stats(rows, "A", min_samples=1)
    check("§7 空场（仅区外观测）→ empty，中位 None",
          r["quality_state"] == "empty" and r["n_persons"] == 0
          and r["median_lower_bound_s"] is None)
    rows = in_zone(1, 0, 9) + in_zone(2, 0, 9)
    r = run_stats(rows, "A", min_samples=5)
    check("§7 样本不足（2 < min_samples 5）→ 中位 None",
          r["quality_state"] == "insufficient_samples"
          and r["median_lower_bound_s"] is None)
    rows = in_zone(1, 0, 9) + in_zone(2, 0, 9) + in_zone(3, 0, 9)
    fv = {f: f not in (2, 4, 6, 8, 9) for f in range(10)}   # 5/10 有效
    r = run_stats(rows, "A", min_samples=1, frame_valid=fv)
    check("§7 低覆盖（0.5 < 0.8）→ 中位 None，coverage 留痕",
          r["quality_state"] == "low_coverage"
          and r["median_lower_bound_s"] is None
          and close(r["coverage"]["ratio"], 0.5), str(r["coverage"]))
    # 无效末帧：窗末帧显式无效 → 窗末观测不消费 → 无在场证据
    rows = in_zone(1, 0, 9)
    r = run_stats(rows, "A", min_samples=1, frame_valid={9: False})
    check("§8 无效末帧 → 排除（no_window_end_presence）",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence")
    expect_error(lambda: d7.dwell_online_stats([], "A", 0, 9, -1.0),
                 "§8 非法 fps（负）→ ValueError")
    expect_error(lambda: d7.dwell_online_stats([], "A", 0, 9, float("nan")),
                 "§8 非法 fps（NaN）→ ValueError")
    # 缺帧（窗内中段缺帧）：不拼接、不补时间
    fv = {f: f != 5 for f in range(10)}
    r = run_stats(rows, "A", min_samples=1, frame_valid=fv)
    s = sample_of(r, 1)
    check("§8 缺帧：可靠前缀截断到最新连续段（lower=0.3，6→9 帧）",
          s is not None and close(s["lower_bound_s"], 0.3)
          and s["entry_basis"] == "reappearance_latest_prefix",
          str(s))

    # == 8 异常时间戳 / 重复身份 / 非法输入 =================================
    rows = in_zone(1, 0, 4) + [obs(5, 1, "A", st="bad_ts")] + in_zone(1, 6, 9)
    r = run_stats(rows, "A", min_samples=1)
    s = sample_of(r, 1)
    check("§8 段内异常 ts：可靠前缀自最新 ok 连续段起算（lower=0.3）",
          s is not None and close(s["lower_bound_s"], 0.3),
          str(s))
    dup = in_zone(1, 0, 9) + [obs(9, 1, "A")]
    expect_error(lambda: run_stats(dup, "A", min_samples=1),
                 "§8 同帧重复身份 → ValueError")
    expect_error(lambda: run_stats([], "A", 9, 0), "§8 start>end → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)[:5]], "A", 0, 9),
                 "§8 观测行列数不足 → ValueError")
    expect_error(lambda: run_stats([obs(1, 0)], "A", 0, 9),
                 "§8 track_id=0 → ValueError")
    expect_error(lambda: run_stats([obs(1, -1)], "A", 0, 9),
                 "§8 track_id=-1 → ValueError")
    expect_error(lambda: run_stats([obs(-1, 1)], "A", 0, 9),
                 "§8 负 frame_id → ValueError")
    expect_error(lambda: run_stats([[0, -1.0, 1, "A", 0, 0, None, None, 0, 0,
                                     "ok"]], "A", 0, 9),
                 "§8 负 timestamp → ValueError")
    expect_error(lambda: run_stats([obs(1, 1, st="weird")], "A", 0, 9),
                 "§8 非法 ts_status → ValueError")
    expect_error(lambda: run_stats([obs(1, 1), obs(2, 1)], "A", 0, 9,
                                   min_samples=0),
                 "§8 min_samples=0 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9, coverage_min=1.5),
                 "§8 coverage_min>1 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9, frame_valid=[1, 2]),
                 "§8 frame_valid 类型非法 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "  ", 0, 9),
                 "§8 空白 zone → ValueError")

    # == 9 前缀因果性：相同历史前缀、不同未来 → 历史窗口输出一致 ==========
    hist = in_zone(1, 0, 9) + in_zone(2, 3, 9)
    fut_leave = hist + in_zone(1, 10, 15) + in_zone(2, 10, 15)
    fut_stay = hist + in_zone(1, 10, 19) + in_zone(2, 10, 19)
    fut_gap = hist + in_zone(1, 13, 19) + in_zone(2, 13, 19)
    r_hist = run_stats(hist, "A", 0, 9, min_samples=1)
    outs = {k: run_stats(v, "A", 0, 9, min_samples=1)
            for k, v in (("leave", fut_leave), ("stay", fut_stay),
                         ("gap", fut_gap))}
    probe = ("median_lower_bound_s", "n_persons", "samples", "excluded",
             "quality_state")
    check("§9 相同前缀不同未来（离开/停留/缺口）历史窗口输出逐项一致",
          all(all(outs[k][p] == r_hist[p] for p in probe) for k in outs),
          str({k: outs[k]["median_lower_bound_s"] for k in outs}))
    # 完整段口径对比（附录 D.2）：enter=10s（帧 100），exit=40s（帧 400）；
    # 窗口末帧 299（t=29.9s）：完整段 30s 依赖未来 → 在线下界 19.9s
    rows = in_zone(1, 100, 299)
    rows_full = rows + in_zone(1, 300, 399) \
        + [obs(400, 1, "__outside__")]
    r_online = run_stats(rows, "A", 0, 299, min_samples=1)
    r_future = run_stats(rows_full, "A", 0, 299, min_samples=1)
    s_online = sample_of(r_online, 1)
    check("§9 在线口径：截至窗末未离开 → 下界 19.9s（非完整段 30s）",
          s_online is not None and close(s_online["lower_bound_s"], 19.9),
          str(s_online))
    check("§9 未来 exit 观测不改变历史窗口输出",
          r_future["samples"] == r_online["samples"]
          and r_future["median_lower_bound_s"]
          == r_online["median_lower_bound_s"])
    # lost 且窗末无在场证据（附录 D.2 第二分支）：帧 249 后丢失
    rows_lost = in_zone(1, 100, 249)
    r_lost = run_stats(rows_lost, "A", 0, 299, min_samples=1)
    check("§9 窗末前丢失且无在场证据 → 排除样本、仅诊断",
          sample_of(r_lost, 1) is None
          and reason_of(r_lost, 1) == "no_window_end_presence")

    # == 10 实际 M1 模块调用接线（合成轨迹，非真实采集） ====================
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        zones_doc = {"zones": [
            {"name": "A", "type": "open",
             "polygon": [[0, 0], [50, 0], [50, 50], [0, 50]]},
            {"name": "B", "type": "open",
             "polygon": [[50, 0], [100, 0], [100, 50], [50, 50]]}]}
        (tmp / "zones.json").write_text(json.dumps(zones_doc),
                                        encoding="utf-8")
        header = ["frame_id", "timestamp_s", "track_id", "x1", "y1",
                  "x2", "y2", "conf"]
        trk_rows = []
        for f in range(0, 20):      # tid1：A 区 0–19（跨全窗）
            trk_rows.append([f, f * DT, 1, 10, 20, 20, 40, 0.9])
            trk_rows.append([f, f * DT, 2, 60, 20, 70, 40, 0.9])  # B 区
        for f in range(0, 15):      # tid3：A 区 0–14，窗末前离场
            trk_rows.append([f, f * DT, 3, 30, 20, 40, 40, 0.9])
        for f in range(15, 20):     # tid3 离开 A（进入区外）
            trk_rows.append([f, f * DT, 3, 10, 60, 20, 80, 0.9])
        with open(tmp / "tracks.csv", "w", newline="",
                  encoding="utf-8") as fcsv:
            w = csv.writer(fcsv)
            w.writerow(header)
            w.writerows(trk_rows)
        zones, zones_meta = zm.load_zones_v1(tmp / "zones.json")
        tracks, track_meta = zm.load_tracks(tmp / "tracks.csv")
        (_fr, _tr, _sr, _zn, _q, obs_rows) = zm.compute(
            tracks, zones, FPS, zones_meta=zones_meta, track_meta=track_meta)
        check("§10 M1 实际产出观测产物（obs_rows 非空，列序对齐）",
              len(obs_rows) > 0
              and all(len(r) == len(zm.OBSERVATION_HEADER)
                      for r in obs_rows))
        rA = d7.dwell_online_stats(
            obs_rows, "A", 0, 19, FPS, min_samples=1,
            session_id="sess-d7-m1-wiring", roi_version="roi-v1")
        # 手算：tid1 全程在 A → 1.9s（window_start）；tid3 窗末已离开 → 排除
        check("§10 A 区接线手算：中位 1.9（tid1），tid3 排除",
              rA["n_persons"] == 1
              and close(rA["median_lower_bound_s"], 1.9)
              and sample_of(rA, 1) is not None
              and sample_of(rA, 1)["entry_basis"] == "window_start"
              and reason_of(rA, 3) == "no_window_end_presence",
              str((rA["n_persons"], rA["median_lower_bound_s"])))
        rB = d7.dwell_online_stats(
            obs_rows, "B", 0, 19, FPS, min_samples=1,
            session_id="sess-d7-m1-wiring", roi_version="roi-v1")
        check("§10 B 区接线手算：中位 1.9（tid2）",
              rB["n_persons"] == 1
              and close(rB["median_lower_bound_s"], 1.9))
        try:
            json.dumps(rA, allow_nan=False)
            ser = True
        except ValueError:
            ser = False
        check("§10 输出 json.dumps(allow_nan=False) 可序列化", ser)
        check("§10 输出声明 candidate_only 且 formal_scoring_permitted=False",
              rA["candidate_only"] is True
              and rA["formal_scoring_permitted"] is False)

    # == 绑定缺失语义 =======================================================
    r = run_stats(in_zone(1, 0, 9) , "A", min_samples=1, session_id=None)
    check("绑定缺失（session_id=None）→ binding_missing，中位 None",
          r["quality_state"] == "binding_missing"
          and r["median_lower_bound_s"] is None)

    # == 汇总 ===============================================================
    print(f"\n共 {len(FAILS)} 项失败" if FAILS else "\n全部通过")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
