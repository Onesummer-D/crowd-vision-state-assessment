# -*- coding: utf-8 -*-
"""D7 第一批独立测试：可靠在线停留下界候选统计验收（终审条件合并修正）。

覆盖（至少）以下方面：
1.  两个区域不同停留时间，奇数及偶数样本中位数手算；
2.  窗末在场、离场、跨区、区外观测；
3.  短时丢失、超时失活（diagnostic_class 细分）、estimated 排除；
4.  丢失后重新出现，不拼接缺口；
5.  未知进入时刻的可靠观测下界；
6.  同窗去重、跨窗持续、重叠窗口与跨窗连续前缀（相同窗末不同窗口
    起点下界一致；长期驻留 vs 新进入；窗首前缺帧/坏时间戳/跨区反例；
    history_truncated 标注）；
7.  真实零值、无可靠样本（不宣称真实物理空场）、样本不足、低覆盖与
    覆盖门控未舍入边界；
8.  无效末帧、缺帧、异常时间戳、重复身份（先于质量过滤）、质量标志
    与非法输入、frame_valid 必填哨兵、空观测行结构化拒绝；
8b. 质量标志行为（truncated 保守排除/断段；ambiguous 断段排除且不作
    跨界证据；坏时间戳不作跨界证据）；
9.  前缀因果性：相同历史前缀、不同未来（含未来畸形行与未来 frame_valid
    条目）→ 历史窗口完整输出逐项一致；输入顺序无关性；相邻时间戳严格
    递增断段；
10. 实际调用 M1 区域指标模块（zone_metrics_v1）生成观测产物，与手算核对；
11. 绑定门控与数值闭包：双绑定缺失；保留未舍入统计值（正时长不变零、
    舍入不增大下界）；偶数中位数稳定计算（大数不溢出）；超大整数/非
    有限值/极小 fps/超大帧号结构化拒绝；json 序列化闭包。

明确区分：本文件全部为**合成测试**（除 §10 为**实际 M1 模块调用**、
仍使用合成轨迹输入）；不含真实现场采集结果，不冒充真实实验。凡使用
min_samples=1 的低样本手算均为合成测试性质，不代表正式配置门槛。
合成测试统一显式传入 frame_valid=None（调用方已验证全部帧有效的候选
断言，显式留痕），不使用缺参默认。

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


def obs(f, tid, zone="A", ts=None, st="ok", tr=0, amb=0):
    """合成观测行（OBSERVATION_HEADER 列序）。"""
    return [f, f * DT if ts is None else ts, tid, zone,
            10.0, 10.0, None, None, tr, amb, st]


def in_zone(tid, f0, f1, zone="A", st="ok"):
    return [obs(f, tid, zone, st=st) for f in range(f0, f1 + 1)]


def close(a, b):
    return a is not None and b is not None and abs(a - b) <= 1e-9


def run_stats(rows, zone="A", w0=0, w1=9, **kw):
    # 合成测试显式传入 frame_valid=None（已验证全部帧有效断言，留痕）；
    # 不使用缺参默认（frame_valid 为必填关键字参数，见 §11 哨兵反例）
    kw.setdefault("frame_valid", None)
    kw.setdefault("session_id", "sess-d7-synthetic")
    kw.setdefault("roi_version", "roi-d7-synthetic")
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


def class_of(r, tid):
    for e in r["excluded"]:
        if e["track_id"] == tid:
            return e["detail"].get("diagnostic_class")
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
    check("§2 离场者排除（no_window_end_presence，short_lost 诊断）",
          sample_of(r, 2) is None
          and reason_of(r, 2) == "no_window_end_presence"
          and class_of(r, 2) == "short_lost")
    check("§2 跨区者排除（窗末在 B，crossed_or_outside 诊断）",
          sample_of(r, 3) is None
          and reason_of(r, 3) == "no_window_end_presence"
          and class_of(r, 3) == "crossed_or_outside")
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

    # == 3 短时丢失/超时失活/estimated 排除 ==================================
    rows = in_zone(1, 0, 8)                     # 末帧 9 丢失（lost=1）
    r = run_stats(rows, "A", min_samples=1)
    check("§3 短时丢失（lost=1）无窗末在场证据 → 排除（short_lost）",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence"
          and class_of(r, 1) == "short_lost")
    rows = in_zone(1, 0, 3)                     # lost=6 > lost 5 且 > timeout 4
    r = run_stats(rows, "A", min_samples=1, timeout_frames=4)
    check("§3 超时失活（lost=6 > timeout 4）→ 排除（inactive 诊断）",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence"
          and class_of(r, 1) == "inactive")
    rows = in_zone(1, 0, 3)
    r = run_stats(rows, "A", min_samples=1)       # lost=6 ≤ 10 → timeout
    check("§3 长时未活跃（lost=6 ≤ timeout 10）→ timeout 诊断",
          class_of(r, 1) == "timeout")
    rows = in_zone(1, 0, 2)                       # lost=7 ≤ 10 → timeout
    r = run_stats(rows, "A", min_samples=1)
    check("§3 更久未活跃（lost=7 ≤ 10）→ timeout 诊断",
          class_of(r, 1) == "timeout")
    rows = in_zone(1, 0, 2)
    r = run_stats(rows, "A", min_samples=1, lost_frames=2, timeout_frames=3)
    check("§3 失活超过 timeout（lost=7 > 3）→ inactive 诊断",
          class_of(r, 1) == "inactive")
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
          and s["entry_basis"] == "appearance" and s["true_entry_known"] is False,
          str(s))

    # == 6 同窗去重、跨窗持续、重叠窗口与跨窗连续前缀（P0.1） =============
    rows = []
    for tid in (1, 2, 3, 4, 5):
        rows += in_zone(tid, 0, 9)
    r = run_stats(rows, "A", min_samples=1)
    check("§6 同窗去重：5 轨迹各一样本，n_persons=5",
          r["n_persons"] == 5 and len(r["samples"]) == 5)
    # 跨窗持续：0–19 全程在区，逐窗消费截至窗末的可靠连续前缀
    rows = in_zone(1, 0, 19)
    w1 = run_stats(rows, "A", 0, 9, min_samples=1)
    w2 = run_stats(rows, "A", 10, 19, min_samples=1)
    check("§6 跨窗驻留者每窗分别统计（[0,9] 0.9；[10,19] 1.9 history_truncated）",
          w1["n_persons"] == 1 and w2["n_persons"] == 1
          and close(sample_of(w1, 1)["lower_bound_s"], 0.9)
          and close(sample_of(w2, 1)["lower_bound_s"], 1.9)
          and sample_of(w1, 1)["entry_basis"] == "window_start"
          and sample_of(w2, 1)["entry_basis"] == "history_truncated"
          and sample_of(w2, 1)["true_entry_known"] is False,
          str(sample_of(w2, 1)))
    # 复审手算验收（P0.1）：10 FPS 连续在 A 区第 0–19 帧
    #   窗口[0,9]：0.9s；窗口[5,14]：1.4s；窗口[10,19]：1.9s
    rA_09 = run_stats(rows, "A", 0, 9, min_samples=1)
    rA_514 = run_stats(rows, "A", 5, 14, min_samples=1)
    rA_1019 = run_stats(rows, "A", 10, 19, min_samples=1)
    check("§6 P0.1 手算验收：[0,9]→0.9，[5,14]→1.4，[10,19]→1.9"
          "（修正原重叠窗口 0.9 错误预期）",
          close(sample_of(rA_09, 1)["lower_bound_s"], 0.9)
          and close(sample_of(rA_514, 1)["lower_bound_s"], 1.4)
          and close(sample_of(rA_1019, 1)["lower_bound_s"], 1.9),
          str((sample_of(rA_09, 1)["lower_bound_s"],
               sample_of(rA_514, 1)["lower_bound_s"],
               sample_of(rA_1019, 1)["lower_bound_s"])))
    # 相同窗末、不同窗口起点：相同可靠历史前缀与合格覆盖 → 单轨迹下界一致
    r_end19_a = run_stats(rows, "A", 0, 19, min_samples=1)
    r_end19_b = run_stats(rows, "A", 10, 19, min_samples=1)
    check("§6 相同窗末不同起点（[0,19] vs [10,19]）单轨迹下界一致 1.9",
          close(sample_of(r_end19_a, 1)["lower_bound_s"], 1.9)
          and sample_of(r_end19_a, 1)["lower_bound_s"]
          == sample_of(r_end19_b, 1)["lower_bound_s"])
    # 长期驻留 vs 新进入：同一窗末 [10,19]，t1 自第 0 帧起，t2 第 12 帧出现
    rows_mix = in_zone(1, 0, 19) + in_zone(2, 12, 19)
    r_mix = run_stats(rows_mix, "A", 10, 19, min_samples=1)
    check("§6 同窗末下界区分长期驻留（1.9，history_truncated）与新进入"
          "（0.7，appearance）",
          close(sample_of(r_mix, 1)["lower_bound_s"], 1.9)
          and sample_of(r_mix, 1)["entry_basis"] == "history_truncated"
          and sample_of(r_mix, 1)["n_history_frames"] == 10
          and close(sample_of(r_mix, 2)["lower_bound_s"], 0.7)
          and sample_of(r_mix, 2)["entry_basis"] == "appearance",
          str((sample_of(r_mix, 1), sample_of(r_mix, 2))))
    # 窗口开始前存在缺帧/坏时间戳/跨区 → 前缀自断点后重新起算（不下钻拼合）
    fv_gap = set(range(0, 4)) | set(range(5, 20))   # 帧 4 无效
    r_pre = run_stats(rows, "A", 10, 19, min_samples=1, frame_valid=fv_gap)
    check("§6 窗首前缺帧（帧 4 无效）→ 前缀自帧 5 起算 1.4（reappearance）",
          close(sample_of(r_pre, 1)["lower_bound_s"], 1.4)
          and sample_of(r_pre, 1)["entry_basis"] == "reappearance_latest_prefix",
          str(sample_of(r_pre, 1)))
    rows_badts = [obs(f, 1, "A", st="bad_ts") if f == 3 else obs(f, 1, "A")
                  for f in range(20)]
    r_pre = run_stats(rows_badts, "A", 10, 19, min_samples=1)
    check("§6 窗首前坏时间戳（帧 3 bad_ts）→ 前缀自帧 4 起算 1.5（reappearance）",
          close(sample_of(r_pre, 1)["lower_bound_s"], 1.5)
          and sample_of(r_pre, 1)["entry_basis"] == "reappearance_latest_prefix",
          str(sample_of(r_pre, 1)))
    rows_cross = in_zone(1, 0, 9, zone="B") + in_zone(1, 10, 19)
    r_pre = run_stats(rows_cross, "A", 10, 19, min_samples=1)
    check("§6 窗首前跨区（0–9 在 B）→ A 区前缀自帧 10 起算 0.9（observed_cross）",
          close(sample_of(r_pre, 1)["lower_bound_s"], 0.9)
          and sample_of(r_pre, 1)["entry_basis"] == "observed_cross",
          str(sample_of(r_pre, 1)))
    # 相邻时间戳非严格递增 → 断段（不依赖 ts_status 与端点差）
    rows_plateau = [obs(f, 1, "A", ts=(0.5 if f in (4, 5) else f * DT))
                    for f in range(20)]
    r_pre = run_stats(rows_plateau, "A", 10, 19, min_samples=1)
    check("§6 窗首前相邻时间戳平台（ts4=ts5）→ 前缀自帧 5 起算 1.4",
          close(sample_of(r_pre, 1)["lower_bound_s"], 1.4)
          and sample_of(r_pre, 1)["run_start_frame"] == 5,
          str(sample_of(r_pre, 1)))
    # 单轨迹单调性：同一连续段内窗末推进下界不减
    check("§6 单轨迹同一连续段内单调不减（[0,9]0.9 → [0,14]1.4 → [0,19]1.9）",
          close(sample_of(run_stats(rows, "A", 0, 14, min_samples=1), 1)
                ["lower_bound_s"], 1.4)
          and close(sample_of(r_end19_a, 1)["lower_bound_s"], 1.9))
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

    # == 7 真实零值、无可靠样本、样本不足、低覆盖与覆盖门控 ================
    rows = [obs(9, 1, "A")] + [obs(9, 2, "A")] + [obs(9, 3, "A")]
    r = run_stats(rows, "A", min_samples=3)
    check("§7 单次可靠观测 → 0.0 秒真实观测下界（非 None）",
          r["n_persons"] == 3 and r["median_lower_bound_s"] is not None
          and r["median_lower_bound_s"] == 0.0,
          str(r["median_lower_bound_s"]))
    rows = [obs(f, 1, "__outside__") for f in range(10)]
    r = run_stats(rows, "A", min_samples=1)
    check("§7 无可靠窗末样本（仅区外观测）→ no_reliable_sample，中位 None，"
          "no_in_zone_prefix 区分（不宣称真实物理空场）",
          r["quality_state"] == "no_reliable_sample" and r["n_persons"] == 0
          and r["median_lower_bound_s"] is None
          and "no_in_zone_prefix" in r["quality_detail"])
    rows = in_zone(1, 0, 8)   # 有区内前缀但窗末无在场证据 → 非物理空场
    r = run_stats(rows, "A", min_samples=1)
    check("§7 窗末不可用（有前缀无窗末在场）→ no_reliable_sample，"
          "no_reliable_window_end_presence 区分",
          r["quality_state"] == "no_reliable_sample"
          and "no_reliable_window_end_presence" in r["quality_detail"],
          str(r["quality_detail"]))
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
    # 覆盖门控使用未舍入比例：8/10 = 0.8 恰等于 coverage_min → 不判低覆盖
    fv8 = set(range(10)) - {2, 3}          # 帧 2/3 无效，窗末帧 9 有效
    r = run_stats(rows, "A", min_samples=1, frame_valid=fv8, coverage_min=0.8)
    check("§7 覆盖门控未舍入：8/10 恰等 coverage_min 0.8 → 通过门控",
          r["quality_state"] == "ok"
          and close(r["median_lower_bound_s"], 0.5),
          str((r["quality_state"], r["median_lower_bound_s"], r["coverage"])))
    # 无效末帧：帧 9 未知（集合未列出）→ 不消费窗末观测
    rows = in_zone(1, 0, 9)
    r = run_stats(rows, "A", min_samples=1, frame_valid=set(range(9)))
    check("§7 无效末帧（集合语义未知帧无效）→ 排除（no_window_end_presence）",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence")
    expect_error(lambda: d7.dwell_online_stats([], "A", 0, 9, -1.0,
                                               frame_valid=None),
                 "§7 非法 fps（负）→ ValueError")
    expect_error(lambda: d7.dwell_online_stats([], "A", 0, 9, float("nan"),
                                               frame_valid=None),
                 "§7 非法 fps（NaN）→ ValueError")
    # 缺帧（窗内中段缺帧）：不拼接、不补时间
    fv = {f: f != 5 for f in range(10)}
    r = run_stats(rows, "A", min_samples=1, frame_valid=fv)
    s = sample_of(r, 1)
    check("§7 缺帧：可靠前缀截断到最新连续段（lower=0.3，6→9 帧）",
          s is not None and close(s["lower_bound_s"], 0.3)
          and s["entry_basis"] == "reappearance_latest_prefix",
          str(s))

    # == 8 异常时间戳/重复身份/质量标志/非法输入 ===========================
    rows = in_zone(1, 0, 4) + [obs(5, 1, "A", st="bad_ts")] + in_zone(1, 6, 9)
    r = run_stats(rows, "A", min_samples=1)
    s = sample_of(r, 1)
    check("§8 段内异常 ts：可靠前缀自最新 ok 连续段起算（lower=0.3）",
          s is not None and close(s["lower_bound_s"], 0.3),
          str(s))
    dup = in_zone(1, 0, 9) + [obs(9, 1, "A")]
    expect_error(lambda: run_stats(dup, "A", min_samples=1),
                 "§8 同帧重复身份 → ValueError")
    dup_cross = in_zone(1, 0, 9) + [obs(9, 1, "B")]
    expect_error(lambda: run_stats(dup_cross, "B", min_samples=1),
                 "§8 跨区同帧身份冲突 → ValueError（禁止覆盖 zone_at_frame）")
    # 身份唯一性先于质量过滤：ambiguous/无效帧冲突不被过滤掩盖
    dup_amb = [obs(5, 1, "A"), obs(5, 1, "A", amb=1)]
    expect_error(lambda: run_stats(dup_amb, "A", min_samples=1),
                 "§8 正常行与 ambiguous 行同帧冲突不被过滤掩盖 → ValueError")
    dup_inv = [obs(5, 1, "A"), obs(5, 1, "A")]
    expect_error(lambda: run_stats(dup_inv, "A", min_samples=1,
                                   frame_valid=set()),
                 "§8 无效帧同帧重复不被过滤掩盖 → ValueError")
    # 空观测行结构化拒绝（不产生 IndexError）
    expect_error(lambda: run_stats([[]], "A", min_samples=1),
                 "§8 空观测行（[]）→ ValueError")
    expect_error(lambda: run_stats([()], "A", min_samples=1),
                 "§8 空观测行（()）→ ValueError")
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
    expect_error(lambda: run_stats([obs(1, 1, tr=2)], "A", 0, 9),
                 "§8 truncated=2 非法标志 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1, amb="1")], "A", 0, 9),
                 "§8 ambiguous=\"1\" 非法标志 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1, ts=float("inf"))], "A", 0, 9),
                 "§8 非有限 timestamp（inf）→ ValueError")
    expect_error(lambda: run_stats([obs(1, 1, ts=10 ** 400)], "A", 0, 9),
                 "§8 超大整数 timestamp 溢出 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1, ts=1.0)], "A", 0, 9,
                                   session_id=123),
                 "§8 session_id 非字符串 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1, ts=1.0)], "A", 0, 9,
                                   roi_version=1.5),
                 "§8 roi_version 非字符串 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1), obs(2, 1)], "A", 0, 9,
                                   min_samples=0),
                 "§8 min_samples=0 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9, coverage_min=1.5),
                 "§8 coverage_min>1 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9, coverage_min=10 ** 400),
                 "§8 coverage_min 超大整数 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9, frame_valid=[1, 2]),
                 "§8 frame_valid 类型非法 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9,
                                   frame_valid={0: True, 5: "bad"}),
                 "§8 frame_valid 消费域值非布尔 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "A", 0, 9, frame_valid={-1: True}),
                 "§8 frame_valid 负键 → ValueError")
    expect_error(lambda: run_stats([obs(1, 1)], "  ", 0, 9),
                 "§8 空白 zone → ValueError")
    expect_error(lambda: run_stats([["x", 0.1, 1, "A", 0, 0, None, None,
                                     0, 0, "ok"]], "A", 0, 9),
                 "§8 帧号不可识别（非整数）→ ValueError（合同违约）")
    expect_error(lambda: d7.dwell_online_stats([], "A", 0, 9, 1e-320,
                                               frame_valid=None),
                 "§8 极小 fps 致帧区间右端非有限 → ValueError")
    # 超大帧号：消费域内单帧窗口可统计；消费域外未来行不校验不消费
    r = run_stats([obs(10 ** 12, 1)], "A", 10 ** 12, 10 ** 12, min_samples=1)
    check("§8 超大 frame_id 单帧窗口 → 0.0 秒真实下界，不物化帧区间",
          r["n_persons"] == 1 and r["median_lower_bound_s"] == 0.0
          and r["coverage"]["window_frames"] == 1,
          str((r["n_persons"], r["coverage"])))

    # == 8b 质量标志行为（truncated 保守排除/断段；ambiguous 断段排除） ===
    rows = in_zone(1, 0, 9)
    rows[9][8] = 1                  # 窗末观测 truncated → 位置不可靠，排除
    r = run_stats(rows, "A", min_samples=1)
    check("§8b 窗末 truncated → 保守排除（no_window_end_presence），计数留痕",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence"
          and r["ignored"]["truncated_obs_rows"] == 1,
          str((reason_of(r, 1), r["ignored"])))
    rows = in_zone(1, 0, 9)
    rows[4][8] = 1                  # 段内 truncated → 断段重算
    r = run_stats(rows, "A", min_samples=1)
    s = sample_of(r, 1)
    check("§8b 段内 truncated → 断段（lower=0.4，5→9 帧，reappearance）",
          s is not None and close(s["lower_bound_s"], 0.4)
          and s["run_start_frame"] == 5
          and r["ignored"]["truncated_obs_rows"] == 1,
          str((s, r["ignored"])))
    rows = in_zone(1, 0, 9)
    rows[4][9] = 1                  # 帧 4 ambiguous → 断段
    r = run_stats(rows, "A", min_samples=1)
    s = sample_of(r, 1)
    check("§8b 段内 ambiguous → 区域归属不可靠，断段重算（lower=0.4，5→9）"
          "并计数留痕",
          s is not None and close(s["lower_bound_s"], 0.4)
          and s["run_start_frame"] == 5
          and r["ignored"]["ambiguous_zone_rows"] == 1,
          str((s, r["ignored"])))
    rows = in_zone(1, 0, 9)
    rows[9][9] = 1                  # 窗末 ambiguous → 无在场证据
    r = run_stats(rows, "A", min_samples=1)
    check("§8b 窗末 ambiguous → 无可靠在场证据，排除（no_window_end_presence）",
          sample_of(r, 1) is None
          and reason_of(r, 1) == "no_window_end_presence")
    rows = in_zone(1, 0, 4, zone="B")
    rows[4][9] = 1                  # 跨界证据帧 ambiguous
    rows += in_zone(1, 5, 9)
    r = run_stats(rows, "A", min_samples=1)
    check("§8b ambiguous 行不作跨界证据（observed_cross 证据须可靠）"
          " → appearance",
          sample_of(r, 1) is not None
          and sample_of(r, 1)["entry_basis"] == "appearance",
          str(sample_of(r, 1)))
    # 坏时间戳观测不作跨界证据：bad_ts 不标记 observed_cross
    rows = [obs(4, 1, "B", st="bad_ts")] + in_zone(1, 5, 9)
    r = run_stats(rows, "A", min_samples=1)
    check("§8b 坏时间戳不作跨界证据（bad_ts 不标记 observed_cross）"
          " → appearance",
          sample_of(r, 1) is not None
          and sample_of(r, 1)["entry_basis"] == "appearance",
          str(sample_of(r, 1)))

    # == 9 前缀因果性：相同历史前缀、不同未来 → 历史窗口输出一致 ==========
    hist = in_zone(1, 0, 9) + in_zone(2, 3, 9)
    fut_leave = hist + in_zone(1, 10, 15) + in_zone(2, 10, 15)
    fut_stay = hist + in_zone(1, 10, 19) + in_zone(2, 10, 19)
    fut_gap = hist + in_zone(1, 13, 19) + in_zone(2, 13, 19)
    # 未来畸形行：可识别帧号 > 窗末 → 整体跳过，不做其余校验
    fut_bad = hist + [
        [12, -1.0, 1, "A", 0, 0, None, None, 0, 0, "ok"],      # 负 ts
        [13, 0.3, 1, "A", 0, 0],                                # 缺列
        [14, 1.4, 1, "A", 0, 0, None, None, 0, 0, "ok"],
        [14, 1.4, 1, "A", 0, 0, None, None, 0, 0, "ok"],       # 未来重复观测
        [15, 1.5, 1, "A", 0, 0, None, None, 0, 0, "weird"],     # 异常 ts_status
        [16, 10 ** 400, 1, "A", 0, 0, None, None, 0, 0, "ok"],  # 超大 ts
    ]
    r_hist = run_stats(hist, "A", 0, 9, min_samples=1)
    outs = {k: run_stats(v, "A", 0, 9, min_samples=1)
            for k, v in (("leave", fut_leave), ("stay", fut_stay),
                         ("gap", fut_gap), ("bad", fut_bad))}
    check("§9 相同前缀不同未来（离开/停留/缺口/未来畸形行）历史窗口"
          "完整输出逐项一致",
          all(outs[k] == r_hist for k in outs),
          str({k: outs[k]["median_lower_bound_s"] for k in outs}))
    # 未来 frame_valid 异常条目不校验、不改变历史结果
    r_fv = run_stats(hist, "A", 0, 9, min_samples=1,
                     frame_valid={f: True for f in range(10)} | {20: "bad"})
    r_fv_ref = run_stats(hist, "A", 0, 9, min_samples=1,
                         frame_valid={f: True for f in range(10)})
    check("§9 未来 frame_valid 异常条目 → 忽略，历史结果不变",
          r_fv == r_fv_ref)
    # 输入顺序无关性：行序打乱 → 完整输出一致
    shuffled = fut_stay[::-1]
    r_shuf = run_stats(shuffled, "A", 0, 9, min_samples=1)
    check("§9 输入行序打乱 → 历史窗口输出一致", r_shuf == r_hist)
    # 完整段口径对比（附录 D.2）：enter=10s（帧 100），exit=40s（帧 400）；
    # 窗口末帧 299（t=29.9s）：完整段 30s 依赖未来 → 在线下界 19.9s
    rows = in_zone(1, 100, 299)
    rows_full = rows + in_zone(1, 300, 399) \
        + [obs(400, 1, "__outside__")]
    r_online = run_stats(rows, "A", 0, 299, min_samples=1)
    r_future = run_stats(rows_full, "A", 0, 299, min_samples=1)
    s_online = sample_of(r_online, 1)
    check("§9 在线口径：截至窗末未离开 → 下界 19.9s（非完整段 30s，"
          "手算保持不变）",
          s_online is not None and close(s_online["lower_bound_s"], 19.9),
          str(s_online))
    check("§9 未来 exit 观测不改变历史窗口完整输出",
          r_future == r_online)
    # lost 且窗末无在场证据（附录 D.2 第二分支）：帧 249 后丢失
    rows_lost = in_zone(1, 100, 249)
    r_lost = run_stats(rows_lost, "A", 0, 299, min_samples=1)
    check("§9 窗末前丢失且无在场证据 → 排除样本、仅诊断（inactive）",
          sample_of(r_lost, 1) is None
          and reason_of(r_lost, 1) == "no_window_end_presence"
          and class_of(r_lost, 1) == "inactive")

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
        check("§10 M1 实际产出观测产物（obs_rows 非空，列序对齐，"
              "truncated/ambiguous 标志为 0/1）",
              len(obs_rows) > 0
              and all(len(r) == len(zm.OBSERVATION_HEADER)
                      for r in obs_rows)
              and all(r[8] in (0, 1) and r[9] in (0, 1) for r in obs_rows))
        rA = d7.dwell_online_stats(
            obs_rows, "A", 0, 19, FPS, frame_valid=None, min_samples=1,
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
            obs_rows, "B", 0, 19, FPS, frame_valid=None, min_samples=1,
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

    # == 11 绑定门控、frame_valid 哨兵与数值闭包（终审检查点 B） ============
    r = run_stats(in_zone(1, 0, 9), "A", min_samples=1, session_id=None)
    check("§11 绑定缺失（session_id=None）→ binding_missing，中位 None",
          r["quality_state"] == "binding_missing"
          and r["median_lower_bound_s"] is None)
    r = run_stats(in_zone(1, 0, 9), "A", min_samples=1, roi_version=None)
    check("§11 绑定缺失（roi_version=None）→ binding_missing，中位 None",
          r["quality_state"] == "binding_missing"
          and r["median_lower_bound_s"] is None)
    r = run_stats(in_zone(1, 0, 9), "A", min_samples=1, roi_version="")
    check("§11 绑定缺失（roi_version 空串）→ binding_missing",
          r["quality_state"] == "binding_missing")
    r = run_stats(in_zone(1, 0, 9), "A", min_samples=1, session_id="   ")
    check("§11 绑定缺失（session_id 空白）→ binding_missing",
          r["quality_state"] == "binding_missing")
    r = run_stats(in_zone(1, 0, 9), "A", min_samples=1)
    check("§11 双绑定齐全 → 非 binding_missing，中位输出",
          r["quality_state"] == "ok" and r["median_lower_bound_s"] is not None)
    # frame_valid 必填哨兵：遗漏参数不得自动等同全有效
    expect_error(lambda: d7.dwell_online_stats(
        [obs(1, 1)], "A", 0, 9, FPS, min_samples=1,
        session_id="s", roi_version="r"),
        "§11 frame_valid 缺参（独立哨兵）→ ValueError，不等同全有效")
    # 窗口端点与 fps 的数值闭包：超大整数结构化拒绝（不泄漏 OverflowError）
    expect_error(lambda: d7.dwell_online_stats(
        [], "A", 0, 10 ** 400, FPS, frame_valid=None),
        "§11 超大窗口端点（10**400）→ ValueError，不泄漏 OverflowError")
    expect_error(lambda: d7.dwell_online_stats(
        [], "A", 0, 9, 10 ** 400, frame_valid=None),
        "§11 超大整数 fps（10**400）→ ValueError，不泄漏 OverflowError")
    r = d7.dwell_online_stats([], "A", 0, 0, 1e308, frame_valid=None,
                              session_id="s", roi_version="r")
    check("§11 窗口端点保留未舍入正值（1e-308 不被展示舍入清零）",
          r["window"]["t_end_exclusive_s"] == 1e-308
          and r["window"]["t_end_exclusive_s"] > 0,
          str(r["window"]["t_end_exclusive_s"]))
    # 数值闭包：保留未舍入统计值，小数位数控制归展示层
    # 正时长不得因展示精度变成真实零值
    rows = [obs(0, 1, "A", ts=0.0), obs(1, 1, "A", ts=4e-7)]
    r = run_stats(rows, "A", 0, 1, min_samples=1)
    s = sample_of(r, 1)
    check("§11 正时长不因展示精度变零（4e-7 保持 > 0）",
          s is not None and s["lower_bound_s"] == 4e-7
          and s["lower_bound_s"] > 0,
          str(s))
    # 舍入不得增大保守下界：0.9999999995 保持原值（展示层再取舍入）
    rows = [obs(f, 1, "A", ts=0.9999999995 * f / 9.0) for f in range(10)]
    r = run_stats(rows, "A", 0, 9, min_samples=1)
    s = sample_of(r, 1)
    check("§11 未舍入原始值不增大下界（0.9999999995 保持 < 1.0）",
          s is not None and s["lower_bound_s"] == 0.9999999995
          and s["lower_bound_s"] < 1.0,
          str(s))
    # 偶数中位数稳定计算：大数样本不溢出为 inf（相邻帧构成连续前缀）
    rows = ([obs(8, 1, "A", ts=0.0), obs(9, 1, "A", ts=1e308)]
            + [obs(8, 2, "A", ts=0.0), obs(9, 2, "A", ts=1e308)])
    r = run_stats(rows, "A", 0, 9, min_samples=1)
    med_ok = (r["median_lower_bound_s"] == 1e308
              and math.isfinite(r["median_lower_bound_s"]))
    try:
        json.dumps(r, allow_nan=False)
        ser = True
    except ValueError:
        ser = False
    check("§11 偶数中位数稳定计算（[1e308,1e308] → 1e308，非 inf）",
          med_ok and ser,
          str(r["median_lower_bound_s"]))
    # 成功结果可通过 json.dumps(..., allow_nan=False)
    try:
        json.dumps(r, allow_nan=False)
        ser = True
    except ValueError:
        ser = False
    check("§11 输出 json 序列化闭包（allow_nan=False）", ser)

    # == 汇总 ===============================================================
    print(f"\n共 {len(FAILS)} 项失败" if FAILS else "\n全部通过")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
