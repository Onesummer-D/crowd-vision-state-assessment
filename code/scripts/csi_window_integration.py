# -*- coding: utf-8 -*-
"""CSI 候选窗口集成入口（M1→M2→M4→M3 同源窗口候选链路，Draft 独立实施）。

职责（handoff v3.11 授权 P0.1–P0.3 + v3.12 复审整改 A/B，2026-12-18）：
- 建立 **实际** 集成入口：rq2_joint_consume（M1 双源 + M2 接线）→
  csi_window_adapter（M4 指标状态）→ csi_quality_gate（M4 门控）→
  csi_inmv（M3 候选归一化），全部调用真实模块，不手拼结果字典；
- **同源窗口绑定**（整改 A1）：session_id、zone_id、
  identity.window.index == 请求 window_index（严格整数，拒绝 bool/字符串/
  越界）、窗口边界与实际动态/占用窗口一一对应（占用窗口边界一致、
  目标区域真实存在）、fps 与时间基、ROI 与标定版本、动态/占用/帧状态/
  轨迹同一物理输入前缀 SHA-256（**必需输入指纹完整**，不能只核验调用方
  提供的部分指纹）、统一窗口配置（csi_rules.normalize_window_config
  规范化）、归一化参考版本 + **参考配置内容摘要**（reference_config_
  digest，同版本不同内容显式拒绝）；身份缺失、不一致、旧快照误用、
  时间基冲突一律保守拒绝（结构化 rejection_reasons），不降级出数；
- **可信构造入口**（整改 A2，trusted_consume）：严格验证
  源文件 → 实际加载（正式严格模式，**禁止 allow_defaults** 历史兼容
  路径伪造有效帧；frame_status 必须实际存在且非空）→ 实际联合消费 →
  读取/计算期间输入一致性（前置/后置 SHA-256 对账）→ joint.meta 指纹
  完整对账（必需文件缺失不得跳过；可选标定文件缺失的保守语义 = 生效
  标定为 None，identity.calibration_version 必须为 None）→ 结构对账
  （会话/fps/帧数/per_frame 完整性唯一性/窗口一一对应）→ 打可信
  印记（_trusted_consume：joint 实际消费内容摘要 + 集成版本）。
  integrate_window 只消费带可信印记且摘要核验通过的 joint——防止原
  meta 下替换动态、占用或 D1 窗口结果；**不以调用方同时自报内容和哈希
  作为同源证明**（受信任调用边界，不宣称能验证任意外部伪造字典）；
- **D7 候选接线**（整改 A3/B3）：allow_d7_candidate=True（显式候选
  debug 入口，**仅严格布尔**，字符串/整数显式拒绝）时，以
  csi_dwell_online.dwell_online_stats（PR #25 已验收核心统计模块，只读
  消费、不修改）重算目标窗在线停留下界，共享统一窗口配置的
  min_samples/coverage_min；D7 前缀与联合消费结果做**截至窗末完整前缀**
  逐帧对账（帧身份完整且唯一、帧状态一致、无效帧不得存在区域计数、
  有效帧区域轨迹人数一致、缺失帧显式拒绝；same_source_prefix_mismatch
  拒绝消费），保留既有未来因果性约束（不要求不同未来全文件哈希相同）；
  adapter 侧另核验 D7 统计结果关键绑定字段/配置/样本/覆盖率/质量/
  非负有限中位。M3 侧经 evaluate_scores d7_candidate=True（严格布尔）
  走 score_d7 显式秒单位 L/U 正向映射。**普通入口（allow_d7_candidate
  =False）D7 保持保守 pending/missing**；
- **D4 参考作用域绑定**（整改 B1）：当前窗口口径由集成模块依据实际
  消费区域构造（space=实际区域、caliber=person_median_mps、phase 经
  M2 可信配置复核——M2 标记 phase_missing 视为未知），不接受与参考
  作用域（区域/阶段/用途/统计口径）不匹配的消费；缺失或不匹配时 D4
  **保守 missing**（不拒绝整窗）；测试中的合成准入证据与会签必须明确
  标注隔离，不得冒充真实会签或实际采集结果；
- **D6 单向准入证据**（整改 B2）：M2 适用且主方向生效不单独证明
  单向通行；domain_context["D6"] 必须携带显式单向准入证据并绑定
  session/zone/ROI/方向版本（与实际生效主方向版本一致）及配置留痕；
  未知、双向、错绑证据一律保守丢弃（D6 保守 missing）；
- **最终资格复核**（整改 B4）：V_score ⊆ V ⊆ A、critical ⊆ A、关键域
  必须全部进入 V_score、|V_score| ≥ min_valid_domains（当前候选门槛
  =4，**本批集成硬性下限，gating_params 不得降低**，低于 4 显式
  ValueError）、归一化参考无效域已退出 V_score 后重新核对最终资格、
  degraded 不自动获得资格；**明确区分原始门控状态（output_state/
  raw_gate_state）与归一化后最终资格**——raw computable 不得误称
  最终可评估；保留完整门控、D7 在线回声、参考配置版本与内容摘要快照；
  只输出候选单域分值/集合/资格判断与解释依据，**不产生 CSI/level**；
- 所有入口恒：csi = None、level = None、formal_scoring_permitted =
  False；candidate_only = True。

不实施 M5/M6/M7；不冻结参数；不修改已验收 D7 核心统计、动态/占用
生产端、RQ3 冻结契约或 Web。

用法（仓库根目录）：
    python code/tests/test_csi_window_integration.py
"""
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm               # noqa: E402  只读对接 M1 观测导出
import csi_rules as cr                   # noqa: E402
import csi_window_adapter as wa          # noqa: E402
import csi_quality_gate as m4            # noqa: E402
import csi_inmv as m3                    # noqa: E402
import csi_dwell_online as d7mod         # noqa: E402  PR #25 已验收统计
import rq2_joint_consume as rj           # noqa: E402  双源联合消费

INTEGRATION_VERSION = "csi-window-integration-v0.4"
# 现行冻结离线契约时间基（docs/RQ2_RQ3轨迹数据接口契约 v1.2.2：
# timestamp_s = frame_index / fps，固定帧率）；其余时间基声明一律拒绝
FIXED_FPS_TIME_BASE = "fixed_fps_offline_contract"
# 当前候选最终资格门槛（min_valid_domains 候选值，未冻结；本批集成
# 硬性下限，gating_params 不得降低，低于该值显式 ValueError）
CANDIDATE_MIN_VALID_DOMAINS = 4
_IDENTITY_KEYS = ("session_id", "zone_id", "window", "fps", "time_base",
                  "roi_version", "calibration_version",
                  "input_fingerprints", "window_config",
                  "reference_config_version", "reference_config_digest")
# 联合消费必需输入（指纹完整、文件缺失不得跳过）；count_curve.csv 与
# 可选标定 calib.json 为"登记即须存在且一致"的可选输入
_REQUIRED_INPUTS = ("dets.csv", "tracks.csv", "frame_status.csv",
                    "run_summary.json", "zones.json")
TRUSTED_STAMP_KEY = "_trusted_consume"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_digest(obj):
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def reference_config_digest(references):
    """参考配置内容摘要（整改 A2/B1）：同一 config_version 不同配置内容
    （参考界/D4 作用域等）给出不同摘要；identity 绑定须与实际注入
    references 完全一致，否则显式拒绝（同版本替换内容不可冒充）。"""
    return _json_digest(references)


def _joint_digest(joint):
    """joint 实际消费内容摘要：覆盖集成入口消费的全部负载（meta/
    per_frame/windows/dynamic_digest/v1_track_segments）。构造后替换
    动态/占用/D1 窗口结果、篡改帧状态或 per_frame 均导致摘要不符。"""
    payload = {k: joint.get(k) for k in
               ("meta", "per_frame", "windows", "dynamic_digest",
                "v1_track_segments")}
    return _json_digest(payload)


def _canonical_loaded_payload(loaded):
    """loaded 实际解析载荷的 JSON 规范形式（可信构造时实际内容）：
    轨迹、帧状态、ROI 几何、标定、运行元数据、解析元数据。zone/calib
    为对象，按显式属性清单取字段（polygon 顶点逐点列化）。"""
    zones = [{"name": z.name, "zone_type": z.zone_type,
              "bottleneck": bool(z.bottleneck),
              "polygon": [list(p) for p in z.polygon]}
             for z in (loaded.get("zones") or [])]
    calib = loaded.get("calib")
    calib_c = None
    if calib is not None:
        calib_c = {k: getattr(calib, k) for k in
                   ("version", "camera_id", "source", "image_size",
                    "homography", "direction", "coordinate_system",
                    "gcp", "verification", "valid", "invalid_reason",
                    "session")}
    frame_status = loaded.get("frame_status") or {}
    return {"run_meta": loaded.get("run_meta"),
            "det_meta": loaded.get("det_meta"),
            "track_meta": loaded.get("track_meta"),
            "tracks": loaded.get("tracks"),
            "frame_status": sorted(frame_status.items()),
            "zones": zones,
            "zones_meta": loaded.get("zones_meta"),
            "calib": calib_c}


def loaded_payload_digest(loaded):
    """loaded 实际解析载荷规范指纹（收尾 A2）：同一次真实计算的输入
    与输出一致——消费前重算并与可信构造时指纹对账，内存替换 tracks/
    标定/ROI/帧状态（含同区域同人数仅 track_id 变化）即不符拒绝。"""
    return _json_digest(_canonical_loaded_payload(loaded))


def direction_config_digest(joint, zone):
    """实际生效主方向配置内容摘要（收尾 B2-D6）：绑定主方向向量与
    版本；同方向版本不同配置（向量被替换）不得复用旧单向准入证据。"""
    md = (joint.get("meta") or {}).get("main_direction_config") or {}
    payload = {"effective": (md.get("effective") or {}).get(zone),
               "version": (md.get("versions") or {}).get(zone)}
    return _json_digest(payload)


def _is_str(v):
    return isinstance(v, str) and bool(v.strip())


def _reject(identity_echo, reasons):
    """保守拒绝：结构化原因，不出任何数值/资格。

    M7-P0.5 留痕补丁：adapter 尚未执行，两快照均为 null（禁止伪造空
    指标快照）。"""
    return {"integration_state": "rejected",
            "rejection_reasons": list(reasons),
            "identity_echo": identity_echo,
            "indicator_states_snapshot": None,
            "adapter_meta": None,
            "candidate_only": True,
            "formal_scoring_permitted": False,
            "csi": None, "level": None}


def _check_joint_loaded_structure(loaded, joint):
    """joint ↔ loaded 结构对账（可信构造内部 + 消费前复核）：
    会话/fps/帧数一致、per_frame 帧身份完整且唯一、占用窗口与动态窗口
    一一对应。非法 → ValueError（显式拒绝，不静默）。"""
    meta = joint.get("meta") or {}
    run = loaded.get("run_meta") or {}
    if meta.get("session_id") != run.get("session_id"):
        raise ValueError("joint ↔ loaded 结构对账失败：session_id 不一致"
                         f"（{meta.get('session_id')!r} vs "
                         f"{run.get('session_id')!r}）")
    if meta.get("fps") != run.get("fps") or meta.get("n_frames") != \
            run.get("n_frames"):
        raise ValueError("joint ↔ loaded 结构对账失败：fps/n_frames 不一致")
    pf = joint.get("per_frame") or []
    n = run.get("n_frames")
    ids = [e.get("frame_id") for e in pf]
    if len(ids) != n or len(set(ids)) != n or ids != list(range(n)):
        raise ValueError("joint ↔ loaded 结构对账失败：per_frame 帧身份"
                         "不完整或存在重复/乱序（须恰好覆盖 0..n_frames-1）")
    if not _windows_aligned(joint):
        raise ValueError("joint ↔ loaded 结构对账失败：占用窗口与动态窗口"
                         "未一一对应（边界不一致或数量不等）")


def _windows_aligned(joint):
    """动态与占用窗口边界一致、窗口一一对应。"""
    dyn = (joint.get("dynamic_digest") or {}).get("windows") or []
    wins = joint.get("windows") or []
    if len(wins) != len(dyn):
        return False
    return all((w.get("frame_start"), w.get("frame_end"))
               == (d.get("frame_start"), d.get("frame_end"))
               for w, d in zip(wins, dyn))


def trusted_consume(model_dir, *, zones_path=None, calib_path=None,
                    coverage_min=0.8, window_frames=300, step_frames=300,
                    zone_cfgs=None, min_samples=None):
    """可信构造入口（整改 A2）：源文件 → 实际加载（正式严格模式，
    禁止 allow_defaults 伪造有效帧，frame_status 必须实际存在且非空）→
    实际联合消费 → 读取/计算期间输入一致性（前置/后置 SHA-256 对账）→
    joint.meta 输入指纹完整对账（必需文件缺失不得跳过；可选标定缺失的
    保守语义 = 生效标定 None，identity 须绑定 None）→ joint ↔ loaded
    结构对账 → 打可信印记（_trusted_consume：实际消费内容摘要 + 集成
    版本）。返回 (loaded, joint)；joint 供 integrate_window 消费。

    integrate_window 拒绝无印记或印记摘要不符的 joint——防止原 meta 下
    替换动态、占用或 D1 窗口结果；本入口不依赖调用方自报内容/哈希，
    全部指纹由本模块内部对实际文件重算（受信任调用边界，不宣称能验证
    任意外部伪造字典）。

    收尾 A1/A2：前置指纹在**实际解析之前**计算（固定输入快照），读取
    与计算期间输入一致性经前置/后置对账保证；可信印记同时绑定 **loaded
    实际解析载荷规范指纹**（tracks/帧状态/ROI 几何/标定/运行元数据）与
    **实际使用的 zone_cfgs 配置快照及摘要**（D4 阶段/用途、D6 方向
    配置绑定的可信来源），确保同一次真实计算的输入与输出一致（不要求
    对抗恶意同进程调用者，不使用密码学签名）。"""
    model_dir = Path(model_dir)
    # ---- 收尾 A1：实际解析之前的前置指纹（固定输入快照）--------------
    zones_file = Path(zones_path) if zones_path else model_dir / "zones.json"
    if calib_path:
        calib_file = Path(calib_path)
    elif (model_dir / "calib.json").exists():
        calib_file = model_dir / "calib.json"
    else:
        calib_file = None
    pre_files = {"dets.csv": model_dir / "dets.csv",
                 "tracks.csv": model_dir / "tracks.csv",
                 "frame_status.csv": model_dir / "frame_status.csv",
                 "run_summary.json": model_dir / "run_summary.json",
                 "count_curve.csv": model_dir / "count_curve.csv",
                 "zones.json": zones_file}
    if calib_file is not None:
        pre_files["calib.json"] = calib_file
    missing = [k for k in _REQUIRED_INPUTS if not pre_files[k].exists()]
    if missing:
        raise ValueError(f"必需输入文件缺失 {missing}（不得直接跳过/伪造）")
    pre = {k: _sha256(p) for k, p in pre_files.items() if p.exists()}

    loaded = rj.load_model_dir(model_dir, zones_path, calib_path,
                               allow_defaults=False)
    if loaded.get("allow_defaults"):
        raise ValueError("trusted_consume 禁止 allow_defaults 历史兼容路径"
                         "（伪造有效帧风险，不作候选集成构造来源）")
    if not loaded.get("frame_status"):
        raise ValueError("trusted_consume 要求 frame_status 实际存在且非空"
                         "（禁止默认全部 valid 的兼容语义进入候选集成）")
    files = {k: p for k, p in (loaded.get("input_files") or {}).items() if p}
    missing = [k for k in _REQUIRED_INPUTS
               if k not in files or not Path(files[k]).exists()]
    if missing:
        raise ValueError(f"必需输入文件缺失 {missing}（不得直接跳过/伪造）")
    joint = rj.joint_consume(loaded, coverage_min=coverage_min,
                             window_frames=window_frames,
                             step_frames=step_frames,
                             zone_cfgs=zone_cfgs, min_samples=min_samples)
    # ---- 读取/计算期间输入一致性：后置指纹与前置固定快照对账 ----------
    post = {k: _sha256(p) for k, p in files.items()}
    if set(post) != set(pre) or any(pre[k] != post[k] for k in post):
        raise ValueError("输入文件在读取/计算期间被修改（前置固定快照与"
                         "后置指纹不一致），拒绝构造")
    declared = (joint.get("meta") or {}).get("input_files") or {}
    for k, h in post.items():
        if declared.get(k) != h:
            raise ValueError(f"joint.meta 输入指纹与实算不符：{k}"
                             "（联合消费结果不可信）")
    _check_joint_loaded_structure(loaded, joint)
    joint[TRUSTED_STAMP_KEY] = {
        "digest": _joint_digest(joint),
        "integration_version": INTEGRATION_VERSION,
        "loaded_payload_digest": loaded_payload_digest(loaded),
        "zone_cfgs_snapshot": copy.deepcopy(zone_cfgs) if zone_cfgs
        else {},
        "zone_cfgs_digest": _json_digest(zone_cfgs or {})}
    return loaded, joint


def verify_loaded_joint_binding(loaded, joint):
    """绑定 joint 结果与 loaded 输入（整改 A2，消费前复核）：逐文件
    重算 SHA-256 与 joint.meta.input_files 完整对账——
    - 必需输入（_REQUIRED_INPUTS）缺失登记/文件缺失/指纹不符 → 拒绝，
      **不得跳过**（不能只核验调用方提供的部分指纹）；
    - 可选输入（count_curve.csv/标定）登记即须存在且一致；可选标定文件
      缺失的保守语义 = 生效标定为 None（identity.calibration_version 须
      绑定 None），登记后文件被移除一律拒绝；
    - allow_defaults 历史兼容路径（伪造有效帧）一律拒绝。
    返回不一致原因列表（空 = 绑定成立）。"""
    reasons = []
    if loaded.get("allow_defaults"):
        reasons.append("allow_defaults_path_forbidden: allow_defaults 历史"
                       "兼容路径不得进入候选集成（伪造有效帧风险），拒绝")
    if not loaded.get("frame_status"):
        reasons.append("frame_status_empty: frame_status 缺失或为空（禁止"
                       "默认全部 valid 的兼容语义），拒绝")
    declared = (joint.get("meta") or {}).get("input_files") or {}
    files = loaded.get("input_files") or {}
    # loaded 内存载荷一致性：会话/fps/帧数须与 joint.meta 实际消费
    # 结果一致（防止 loaded 对象被替换或内存字段篡改后冒充同源输入）
    run = loaded.get("run_meta") or {}
    jmeta = joint.get("meta") or {}
    if jmeta.get("session_id") != run.get("session_id"):
        reasons.append("loaded_joint_binding_mismatch: loaded 会话标识与 "
                       "joint.meta 实际消费会话不符（loaded 内存载荷被替换"
                       "或篡改），拒绝消费")
    if jmeta.get("fps") != run.get("fps") or jmeta.get("n_frames") != \
            run.get("n_frames"):
        reasons.append("loaded_joint_binding_mismatch: loaded fps/n_frames"
                       " 与 joint.meta 不符（loaded 内存载荷被替换或篡"
                       "改），拒绝消费")
    for name in _REQUIRED_INPUTS:
        path = files.get(name)
        if not path:
            reasons.append(f"required_input_missing: {name} 未登记输入文件"
                           "（必需输入不得缺失），拒绝")
            continue
        if not Path(path).exists():
            reasons.append(f"input_file_missing: {name} 文件缺失（构造后"
                           "被移除/替换），拒绝")
            continue
        actual = _sha256(path)
        if declared.get(name) != actual:
            reasons.append(f"loaded_joint_binding_mismatch: {name} 实际"
                           f" SHA-256 与 joint.meta 登记不符（旧快照/错配"
                           f" 结果冒充或 loaded 被替换），拒绝消费")
    for name, path in files.items():
        if name in _REQUIRED_INPUTS:
            continue
        if not path:
            reasons.append(f"input_registered_empty: {name} 登记为空路径，"
                           "拒绝")
            continue
        if not Path(path).exists():
            reasons.append(f"input_file_missing: {name}（可选输入）登记后"
                           "文件缺失，拒绝")
            continue
        actual = _sha256(path)
        if declared.get(name) != actual:
            reasons.append(f"loaded_joint_binding_mismatch: {name}（可选"
                           f"输入）实际 SHA-256 与 joint.meta 登记不符，"
                           "拒绝消费")
    # ---- 收尾 A4：完整文件清单双向一致——joint.meta 已登记（含可选
    # calib/count_curve）不得从 loaded 清单删除后绕过核验 ---------------
    for name in declared:
        if name not in files:
            reasons.append(f"registered_input_removed_from_loaded: "
                           f"joint.meta 登记的 {name} 已从 loaded 输入清单"
                           "删除（双向一致不得绕过），拒绝")
    return reasons


def _verify_trusted_stamp(joint):
    """可信印记核验（整改 A2 + 收尾 A2）：joint 必须经 trusted_consume
    实际构造，且消费内容摘要与印记一致（构造后替换动态/占用/D1 窗口
    结果或 per_frame/帧状态均导致摘要不符）。不以调用方自报内容和
    哈希作为同源证明（无印记/摘要不符一律拒绝）。"""
    st = joint.get(TRUSTED_STAMP_KEY)
    if not isinstance(st, dict):
        return ["untrusted_joint: joint 缺少可信构造印记（须经"
                "csi_window_integration.trusted_consume 实际构造；禁止调用"
                "方同时自报内容与哈希冒充同源），拒绝消费"]
    if st.get("integration_version") != INTEGRATION_VERSION:
        return [f"trusted_stamp_version_mismatch: 印记集成版本 "
                f"{st.get('integration_version')!r} 与现行 "
                f"{INTEGRATION_VERSION!r} 不符，拒绝消费"]
    if st.get("digest") != _joint_digest(joint):
        return ["trusted_digest_mismatch: joint 实际内容（动态/占用/D1 "
                "窗口结果、per_frame/帧状态）与可信印记不符——构造后结果"
                "被替换，拒绝消费"]
    # ---- 终审 A：zone_cfgs 快照摘要一致性（消费前核对）------------
    snap = st.get("zone_cfgs_snapshot")
    if not isinstance(snap, dict):
        return ["trusted_stamp_zone_cfgs_invalid: 可信印记 zone_cfgs 快照"
                "缺失或非字典（结构无效），拒绝消费"]
    zdig = st.get("zone_cfgs_digest")
    if not _is_str(zdig):
        return ["trusted_stamp_zone_cfgs_digest_missing: 可信印记缺 "
                "zone_cfgs 摘要，拒绝消费"]
    if _json_digest(snap) != zdig:
        return ["trusted_stamp_zone_cfgs_digest_mismatch: zone_cfgs 快照与"
                "摘要不符——快照阶段/用途被替换而摘要未更新，拒绝消费"]
    return []


def _verify_loaded_payload(loaded, joint):
    """收尾 A2：loaded 实际解析载荷与可信构造时冻结的规范指纹对账
    （tracks/帧状态/ROI 几何/标定/运行元数据）——内存替换实际载荷
    （含同区域同人数仅 track_id 变化）即不符拒绝；不得使修改后的
    输入与旧 joint 混合消费。v0.3 起印记强制携带该摘要。"""
    st = joint.get(TRUSTED_STAMP_KEY)
    exp = st.get("loaded_payload_digest") if isinstance(st, dict) else None
    if not _is_str(exp):
        return ["trusted_stamp_incomplete: 可信印记缺 loaded 实际解析载荷"
                "摘要（v0.3 以下旧印记不得进入候选消费），拒绝"]
    try:
        actual = loaded_payload_digest(loaded)
    except (TypeError, ValueError) as e:
        return [f"loaded_payload_unserializable: loaded 实际载荷无法规范"
                f"序列化（{e}），拒绝消费"]
    if actual != exp:
        return ["loaded_payload_mismatch: loaded 实际解析载荷（tracks/标定/"
                "ROI/帧状态）与可信构造时冻结快照不符（内存载荷被替换，"
                "含同区域同人数仅 track_id 变化），拒绝消费"]
    return []


def _verify_identity(joint, zone, window_index, identity, references):
    """同源身份逐项核验（整改 A1/A2）。返回 (ok, reasons, echo)。

    A1：identity.window.index 必须严格等于请求 window_index（合法 W1
    身份不得消费 W2 请求）；窗口边界与实际动态窗口一致；请求索引类型
    严格整数（拒绝 bool/字符串）、非负、合法范围在 integrate_window
    前置核验。A2：必需输入指纹完整（不能只核验调用方提供的部分指纹）；
    reference_config_digest 将参考版本与实际注入配置内容绑定（同版本
    不同内容显式拒绝）。"""
    reasons = []
    echo = {"zone_id": zone, "window_index": window_index,
            "identity": identity}
    if not isinstance(identity, dict):
        return False, ["identity_missing: 身份绑定须为字典（显式注入，禁止"
                       "仅凭调用方自报字符串宣称同源）"], echo
    missing = [k for k in _IDENTITY_KEYS if k not in identity]
    if missing:
        reasons.append(f"identity_incomplete: 缺失绑定项 {missing}")
        return False, reasons, echo
    meta = joint.get("meta") or {}
    dyn_windows = (joint.get("dynamic_digest") or {}).get("windows") or []

    # 1) session_id
    if not _is_str(identity["session_id"]):
        reasons.append("identity_invalid: session_id 须为非空字符串")
    elif identity["session_id"] != meta.get("session_id"):
        reasons.append("identity_mismatch: session_id 与实际联合消费结果"
                       f"不符（声明 {identity['session_id']!r} vs 实际 "
                       f"{meta.get('session_id')!r}），禁止跨会话消费")

    # 2) zone_id（与实际消费区域一致；区域实际存在性在 integrate_window
    #    依据 loaded 真实 ROI 前置核验）
    if not _is_str(identity["zone_id"]):
        reasons.append("identity_invalid: zone_id 须为非空字符串")
    elif identity["zone_id"] != zone:
        reasons.append("identity_mismatch: zone_id 与请求消费区域不符，"
                       "禁止跨区域消费")

    # 3) window_id 与实际窗口边界（index 必须等于请求窗口索引）
    win = identity["window"]
    if not isinstance(win, dict) or not isinstance(
            win.get("index"), int) or isinstance(win.get("index"), bool):
        reasons.append("identity_invalid: window.index 须为整数（拒绝 "
                       "bool/字符串等非法类型）")
    elif not (0 <= win["index"] < len(dyn_windows)):
        reasons.append(f"identity_mismatch: window.index 超出实际窗口范围"
                       f"（0..{len(dyn_windows) - 1}），禁止错窗消费")
    else:
        if win["index"] != window_index:
            reasons.append(f"identity_mismatch: identity.window.index="
                           f"{win['index']} 与请求消费窗口 {window_index} "
                           "不符（合法 W1 身份不得消费 W2 请求），拒绝")
        actual = dyn_windows[win["index"]]
        if (win.get("frame_start"), win.get("frame_end")) != (
                actual.get("frame_start"), actual.get("frame_end")):
            reasons.append("identity_mismatch: 声明窗口边界与实际动态窗口"
                           f"不符（声明 [{win.get('frame_start')},"
                           f"{win.get('frame_end')}] vs 实际 "
                           f"[{actual.get('frame_start')},"
                           f"{actual.get('frame_end')}]），禁止错窗消费")

    # 4) fps 与时间基（整数不做 float 转换——超大整数不触发
    #    OverflowError，按精确数值比较明确拒绝）
    fps = identity["fps"]
    if isinstance(fps, bool) or not isinstance(fps, (int, float)):
        reasons.append("identity_invalid: fps 须为正有限数（拒绝布尔/非法"
                       "类型）")
    elif isinstance(fps, float) and not math.isfinite(fps):
        reasons.append("identity_invalid: fps 须为正有限数（NaN/Inf 拒绝）")
    elif fps <= 0:
        reasons.append("identity_invalid: fps 须为正数")
    elif fps != meta.get("fps"):
        reasons.append("identity_mismatch: fps 与实际联合消费结果不符"
                       f"（声明 {fps!r} vs 实际 {meta.get('fps')!r}），"
                       "时间基冲突，拒绝消费")
    if identity["time_base"] != FIXED_FPS_TIME_BASE:
        reasons.append(f"time_base_conflict: 声明时间基 "
                       f"{identity['time_base']!r} 与现行冻结固定帧率离线"
                       f"契约 {FIXED_FPS_TIME_BASE!r} 不符，拒绝消费"
                       "（禁止直接混用/互相推断时间基）")

    # 5) ROI 与标定版本（可选标定文件缺失的保守语义：生效标定 None，
    #    identity.calibration_version 必须绑定 None）
    if not _is_str(identity["roi_version"]):
        reasons.append("identity_invalid: roi_version 须为非空字符串")
    elif identity["roi_version"] != meta.get("roi_version"):
        reasons.append("identity_mismatch: roi_version（ROI 文件内容指纹）"
                       "与实际不符，禁止旧 ROI/旧快照误用")
    if identity["calibration_version"] != meta.get("calibration", {}) \
            .get("version"):
        reasons.append("identity_mismatch: calibration_version 与实际生效"
                       "标定不符（可选标定缺失时须绑定 None），禁止错"
                       "标定消费")

    # 6) 同源输入指纹（动态/占用/帧状态/轨迹同一物理输入前缀）：
    #    必需输入指纹必须完整（不能只核验调用方提供的部分指纹）
    fp = identity["input_fingerprints"]
    if not isinstance(fp, dict) or not fp:
        reasons.append("identity_invalid: input_fingerprints 须为非空"
                       "字典（SHA-256 逐文件核验）")
    else:
        missing_fp = [k for k in _REQUIRED_INPUTS if k not in fp]
        if missing_fp:
            reasons.append(f"identity_incomplete: input_fingerprints 缺少"
                           f"必需输入指纹 {missing_fp}（不能只核验调用方"
                           "提供的部分指纹），拒绝")
        declared_files = meta.get("input_files") or {}
        # 收尾 A4：identity 指纹须覆盖 joint.meta 登记的全部输入（含
        # 可选 calib/count_curve，不得删除后绕过核验）
        uncovered = [k for k in declared_files if k not in fp]
        if uncovered:
            reasons.append(f"identity_incomplete: input_fingerprints 未覆"
                           f"盖登记输入 {uncovered}（完整清单双向一致），"
                           "拒绝")
        for name, digest in fp.items():
            if not _is_str(digest):
                reasons.append(f"identity_invalid: input_fingerprints"
                               f"[{name!r}] 非指纹字符串")
            elif declared_files.get(name) != digest:
                reasons.append(f"identity_mismatch: input_fingerprints 输入"
                               f"指纹不符（{name}）：同标签不同载荷或旧快照"
                               "误用，拒绝消费")

    # 7) 统一窗口配置（与实际联合消费配置一致，同一实际参数驱动）
    try:
        wc = cr.normalize_window_config(identity["window_config"])
    except ValueError as e:
        reasons.append(f"window_config_invalid: {e}")
        wc = None
    if wc is not None:
        actual_wc = meta.get("window_config") or {}
        if (wc["window_frames"], wc["step_frames"],
                wc["coverage_min"], wc["min_samples"]) != (
                actual_wc.get("window_frames"),
                actual_wc.get("step_frames"),
                actual_wc.get("coverage_min_candidate"),
                actual_wc.get("min_samples_candidate")):
            reasons.append("window_config_mismatch: 声明窗口配置与实际"
                           "联合消费配置不一致（统一窗口配置必须由同一"
                           "实际参数驱动），拒绝消费")

    # 8) 归一化参考版本 + 参考配置内容摘要（版本与实际注入 references
    #    内容及作用域绑定；同版本不同内容显式拒绝）
    if not _is_str(identity["reference_config_version"]):
        reasons.append("identity_invalid: reference_config_version 须为非空"
                       "字符串（参考版本显式留痕，禁止旧参考误用）")
    elif references is not None and isinstance(references, dict) \
            and identity["reference_config_version"] != references.get(
                "config_version"):
        reasons.append("reference_version_mismatch: 身份绑定参考版本与"
                       "实际注入 references 不一致（旧参考误用），拒绝")
    if not _is_str(identity["reference_config_digest"]):
        reasons.append("identity_invalid: reference_config_digest 须为非"
                       "空摘要字符串（参考版本与配置内容绑定）")
    elif references is not None and isinstance(references, dict):
        actual_digest = reference_config_digest(references)
        if identity["reference_config_digest"] != actual_digest:
            reasons.append("reference_digest_mismatch: 身份绑定参考摘要与"
                           "实际注入 references 内容不符（同参考版本不同"
                           "配置内容/旧参考误用），拒绝消费")
    return not reasons, reasons, echo


def build_default_identity(joint, loaded, zone, window_index, window_config,
                           reference_config_version, references=None):
    """由实际 loaded/joint 生成**正确**身份绑定（参考实现/测试助手）。

    调用方仍须显式传入并负责语义真实性；核验失败即拒绝。提供
    references 时同时生成 reference_config_digest（参考版本与配置内容
    绑定）。"""
    meta = joint["meta"]
    w = joint["dynamic_digest"]["windows"][window_index]
    fps = meta["fps"]
    return {"session_id": meta.get("session_id"), "zone_id": zone,
            "window": {"index": window_index,
                       "frame_start": w["frame_start"],
                       "frame_end": w["frame_end"]},
            "fps": fps, "time_base": FIXED_FPS_TIME_BASE,
            "roi_version": meta["roi_version"],
            "calibration_version": meta.get("calibration", {})
                .get("version"),
            "input_fingerprints": {k: v for k, v in
                                   (meta.get("input_files") or {}).items()
                                   if v},
            "window_config": dict(window_config),
            "reference_config_version": reference_config_version,
            "reference_config_digest":
                reference_config_digest(references) if isinstance(
                    references, dict) else None}


def _d7_prefix(joint, loaded, zone, fs, fe):
    """D7 同源输入完整可靠前缀（整改 A3）：以同一 loaded 输入经 M1
    （zone_metrics_v1.compute）重算观测导出，并与联合消费 per_frame 做
    **截至窗末（0..fe）完整前缀**逐帧对账：

    - 帧身份完整且唯一（per_frame 不得缺帧/重复帧）；
    - 帧状态一致（无效帧不得携带区域轨迹计数；有效帧区域轨迹人数与
      M1 重算一致）；
    - 帧缺失（截至窗末缺口）显式拒绝。

    保留既有未来因果性约束：仅核验 ≤ 窗末的前缀，不要求不同未来视频
    的全文件哈希相同。任一不符 → same_source_prefix_mismatch，拒绝
    消费。返回 (obs_rows, reasons)。"""
    reasons = []
    run_meta = loaded["run_meta"]
    zones = loaded["zones"]
    frame_status = loaded["frame_status"] or {}
    v1 = zm.compute(loaded["tracks"], zones, run_meta["fps"],
                    n_frames=run_meta["n_frames"],
                    frame_status=frame_status,
                    calibration=loaded["calib"],
                    zones_meta=loaded["zones_meta"],
                    track_meta=loaded["track_meta"])
    obs_rows = v1[5]
    counts = {}
    header_zone = zm.OBSERVATION_HEADER.index("zone")
    for row in obs_rows:
        # 收尾 A5：帧状态严格查表——缺失不得默认 VALID（None 按无效跳过）
        if frame_status.get(row[0]) != zm.VALID:
            continue
        if row[header_zone] == zone:
            counts[row[0]] = counts.get(row[0], 0) + 1
    # 完整前缀核验：帧身份、状态、区域归属、缺失与重复
    entries = {}
    for entry in joint.get("per_frame") or []:
        f = entry.get("frame_id")
        if f in entries:
            reasons.append(f"same_source_prefix_mismatch: 帧 {f} 在联合消费"
                           " per_frame 中重复出现（帧身份不唯一），D7 前缀"
                           "非同源，拒绝消费")
            break
        entries[f] = entry
    if not reasons:
        for f in range(0, fe + 1):
            e = entries.get(f)
            if e is None:
                reasons.append(f"same_source_prefix_mismatch: 截至窗末帧 "
                               f"{f} 在联合消费 per_frame 中缺失，D7 前缀"
                               "不完整，拒绝消费")
                break
            expected = frame_status.get(f)
            if expected is None:
                reasons.append(f"same_source_prefix_mismatch: 帧 {f} "
                               "frame_status 缺失（缺失帧状态不得默认 "
                               "VALID），D7 前缀不可信，拒绝消费")
                break
            if e.get("status") != expected:
                reasons.append(f"same_source_prefix_mismatch: 帧 {f} 状态错"
                               f"配（联合消费 {e.get('status')!r} vs 实际 "
                               f"{expected!r}），D7 前缀非同源，拒绝消费")
                break
            actual = (e.get("track_ref") or {}).get(zone)
            if expected != zm.VALID:
                if actual is not None:
                    reasons.append(f"same_source_prefix_mismatch: 无效帧 "
                                   f"{f} 携带区域 {zone} 轨迹计数 "
                                   f"{actual!r}（无效帧不得有区域归属），"
                                   "拒绝消费")
                    break
            elif actual != counts.get(f, 0):
                reasons.append(f"same_source_prefix_mismatch: 帧 {f} 区域 "
                               f"{zone} 轨迹人数对账不符（M1 重算 "
                               f"{counts.get(f, 0)} vs 联合消费 {actual}），"
                               "D7 前缀非同源，拒绝消费")
                break
    return obs_rows, reasons


def _resolve_d6_context(app, domain_context, identity, zone, joint):
    """D6 单向通道适用 + 准入证据（整改 B2）：domain_context 提供时，
    必须——

    1) M2 侧 D6 适用且主方向已实际生效（既有复核）；
    2) 携带显式**单向通行准入证据**（admission），并绑定会话/区域/ROI/
       方向版本（与实际生效主方向版本一致）及非空留痕。

    M2 适用且主方向生效不能单独证明单向通行；未知、双向、错区/错会话/
    错 ROI/错方向版本的证据一律保守丢弃（D6 归一化按 direction_not_
    admitted 缺失），并留痕。返回 (ctx_or_None, note)。"""
    ctx = (domain_context or {}).get("D6")
    if ctx is None:
        return None, "未提供 D6 上下文（D6 不参与候选评分）"
    applicable = set(app.get("applicable") or [])
    if "D6" not in applicable or not app.get("main_direction_effective"):
        return None, ("D6 上下文已丢弃：M2 侧无单向 corridor 适用与主方向"
                      "生效证据（D6 必须具有实际单向通道适用证据，禁止"
                      "凭上下文字符串放行）")
    problems = []
    adm = (ctx or {}).get("admission") if isinstance(ctx, dict) else None
    if not isinstance(adm, dict):
        problems.append("单向准入证据缺失（admission 须显式提供并绑定 "
                        "session/zone/ROI/方向版本）")
    else:
        if adm.get("session_id") != identity["session_id"]:
            problems.append("准入会话绑定不符（错会话证据不得用于本窗口）")
        if adm.get("zone_id") != zone:
            problems.append("准入区域绑定不符（错区证据保守丢弃）")
        if adm.get("roi_version") != identity["roi_version"]:
            problems.append("准入 ROI 版本绑定不符")
        md_ver = ((joint.get("meta") or {}).get(
            "main_direction_config") or {}).get("versions", {}).get(zone)
        if md_ver is None or adm.get("direction_version") != md_ver:
            problems.append("准入主方向版本与实际生效版本不符（未知/错绑"
                            "方向证据保守丢弃）")
        # 收尾 B2：额外绑定实际主方向配置内容摘要（向量+版本）——同方向
        # 版本不同配置不得复用旧单向准入证据
        if adm.get("direction_digest") != direction_config_digest(joint,
                                                                  zone):
            problems.append("准入主方向配置内容摘要与实际生效配置不符"
                            "（同版本不同配置不得复用旧单向证据）")
        if not _is_str(adm.get("evidence")):
            problems.append("单向准入证据留痕为空（不得凭空白断言放行）")
    if problems:
        return None, ("D6 上下文已丢弃：单向通行准入证据不足或错绑（"
                      + "；".join(problems) + "）；未知/双向/错区证据保守"
                      "missing")
    return {"D6": ctx}, ("D6 上下文经 M2 适用/主方向生效/单向准入证据绑定"
                         "复核（会话/区域/ROI/方向版本一致）")


def _build_d4_scope(joint, zone):
    """D4 当前窗口口径（整改 B1 + 收尾 B）：全部取自可信构造时冻结的
    实际 zone_cfgs 快照（stage 印记）——
    - space = 实际消费区域（他区作用域不得套用）；
    - caliber = person_median_mps（固定）；
    - phase = 快照中该区域**实际 activity_phase**（不得仅凭 phase_
      missing 检查接受调用方自报阶段；非法/缺失 → 保守 missing）；
    - purpose = 快照中该区域显式候选用途准入配置
      （d4_purpose_admission：basis ∈ 正常通行/正常排队/稳定观演 +
      版本 + 非空证据留痕；无可靠映射不擅造，缺失/非法 → 保守 missing）。
    调用方 current_scopes 不再参与 D4 口径构造（不得经静默重写恢复
    资格）。返回 None 表示 D4 保守 missing（不拒绝整窗）。"""
    st = (joint.get(TRUSTED_STAMP_KEY) or {}).get("zone_cfgs_snapshot")
    zc = (st or {}).get(zone) if isinstance(st, dict) else None
    if not isinstance(zc, dict):
        return None
    phase = zc.get("activity_phase")
    if not _is_str(phase) or phase not in cr.ACTIVITY_PHASES:
        return None
    adm = zc.get("d4_purpose_admission")
    if not isinstance(adm, dict) or adm.get("basis") not in m3.D4_SEMANTICS \
            or not _is_str(adm.get("version")) \
            or not _is_str(adm.get("evidence")):
        return None
    return {"caliber": m3.D4_CALIBER, "space": zone,
            "phase": phase, "purpose": adm["basis"]}


def integrate_window(*, joint, loaded, zone, window_index, identity,
                     references, current_scopes=None,
                     domain_context=None, allow_d7_candidate=False,
                     gating_params=None):
    """单区域单窗口候选集成入口（身份核验 → adapter → M4 → M3 → 资格
    复核）。所有出口恒 csi/level=None、formal_scoring_permitted=False。

    joint/loaded：须经 trusted_consume 实际构造（joint 带可信印记；
    loaded 为同次构造输出）；zone/window_index：请求消费的目标区域与
    窗口（索引严格整数，拒绝 bool/字符串）；identity：显式身份绑定
    （见 _IDENTITY_KEYS，含参考配置内容摘要）；references：M3 参考
    配置（config_version + bounds + D4 阶段参考，显式注入，禁止内置/
    冻结真实参数）；current_scopes：兼容保留但**不再参与 D4 口径构造**
    （D4 阶段/用途一律取自可信构造冻结的 zone_cfgs 快照，调用方 scope
    错误不得经静默重写恢复资格）；allow_d7_candidate：显式候选 debug
    开关（**仅严格布尔**，默认 False，D7 保守 pending）；gating_params：
    附加门控参数（min_valid_domains 不得低于当前候选门槛 4，窗口/样本
    参数强制取统一窗口配置）。
    """
    echo = {"zone_id": zone, "window_index": window_index,
            "identity": identity}

    # ---- 0) 请求参数严格类型核验（显式拒绝，不静默）--------------------
    if isinstance(window_index, bool) or not isinstance(window_index, int):
        raise ValueError(f"window_index 须为严格整数（拒绝 bool/字符串等"
                         f"非法类型），实际 {window_index!r}")
    if not isinstance(allow_d7_candidate, bool):
        raise ValueError("allow_d7_candidate 候选开关仅严格布尔 True/False"
                         f"有效（拒绝字符串/整数等非法类型），实际 "
                         f"{allow_d7_candidate!r}")
    if not isinstance(joint, dict) or not isinstance(loaded, dict):
        raise ValueError("joint/loaded 须为 trusted_consume 构造输出"
                         "（字典）")

    # ---- 1) loaded ↔ joint 物理绑定 + 可信印记 + 身份核验（保守拒绝）----
    bind_reasons = verify_loaded_joint_binding(loaded, joint)
    stamp_reasons = _verify_trusted_stamp(joint)
    payload_reasons = _verify_loaded_payload(loaded, joint)
    ok, id_reasons, _ = _verify_identity(joint, zone, window_index,
                                         identity, references)
    reasons = bind_reasons + stamp_reasons + payload_reasons + id_reasons
    if not _is_str(references.get("config_version") if isinstance(
            references, dict) else None):
        reasons.append("reference_config_invalid: references.config_version"
                       " 须为非空字符串（归一化参考版本显式注入）")
    else:
        ident_ver = identity.get("reference_config_version") \
            if isinstance(identity, dict) else None
        if ident_ver != references["config_version"]:
            reasons.append("reference_version_mismatch: 身份绑定参考版本"
                           "与实际注入 references 不一致（旧参考误用），"
                           "拒绝")

    # ---- A1：目标区域实际存在、请求窗口合法范围、窗口一一对应 ----------
    zone_names = [z.name for z in (loaded.get("zones") or [])]
    if zone not in zone_names:
        reasons.append(f"zone_not_found: 目标区域 {zone!r} 不在实际 ROI "
                       f"区域 {zone_names} 中，禁止消费不存在的区域")
    dyn_windows = (joint.get("dynamic_digest") or {}).get("windows") or []
    if not (0 <= window_index < len(dyn_windows)):
        reasons.append(f"window_index_out_of_range: 请求窗口 {window_index}"
                       f" 超出实际窗口范围（0..{len(dyn_windows) - 1}）")
    elif not _windows_aligned(joint):
        reasons.append("window_alignment_mismatch: 占用窗口与动态窗口未"
                       "一一对应（边界不一致），拒绝消费")
    if reasons:
        return _reject(echo, reasons)

    meta = joint["meta"]
    dyn_win = dyn_windows[window_index]
    fs, fe = dyn_win["frame_start"], dyn_win["frame_end"]
    wc = cr.normalize_window_config(identity["window_config"])
    gp = {"coverage_min": wc["coverage_min"],
          "min_samples": wc["min_samples"]}
    gp.update({k: v for k, v in (gating_params or {}).items()
               if k not in gp})
    params = cr.validate_params(gp)
    if params["min_valid_domains"] < CANDIDATE_MIN_VALID_DOMAINS:
        raise ValueError("min_valid_domains 当前候选门槛为 "
                         f"{CANDIDATE_MIN_VALID_DOMAINS}（本批集成硬性下限，"
                         f"不得降低），实际请求 {params['min_valid_domains']}")
    app = (meta.get("csi_applicability") or {}).get(zone) or {}

    # ---- M2 侧结构不可用（缺区域配置/非法配置）保守输出 ---------------
    if app.get("region_config_missing"):
        return {"integration_state": "integrated",
                "output_state": "unavailable",
                "raw_gate_state": "unavailable",
                "reason": "region_config_missing（M2 侧区域配置缺失，该域"
                          "不可评估）",
                "identity_echo": echo, "window_config": wc,
                "applicable": [], "critical": [],
                "raw_valid_set": [], "V_score": [],
                "scores": None, "gating": None,
                "d7_online": None,
                "indicator_states_snapshot": None,
                "adapter_meta": None,
                "reference_config": {
                    "config_version": references["config_version"],
                    "digest": reference_config_digest(references)},
                "final_qualification": {
                    "candidate_scoring_eligible": False,
                    "reasons": ["region_config_missing"]},
                "candidate_only": True,
                "formal_scoring_permitted": False,
                "csi": None, "level": None}
    if app.get("config_invalid"):
        return {"integration_state": "integrated",
                "output_state": "fault",
                "raw_gate_state": "fault",
                "reason": "config_invalid: " + "; ".join(
                    app["config_invalid"]),
                "identity_echo": echo, "window_config": wc,
                "applicable": [], "critical": [],
                "raw_valid_set": [], "V_score": [],
                "scores": None, "gating": None, "d7_online": None,
                "indicator_states_snapshot": None,
                "adapter_meta": None,
                "reference_config": {
                    "config_version": references["config_version"],
                    "digest": reference_config_digest(references)},
                "final_qualification": {
                    "candidate_scoring_eligible": False,
                    "reasons": ["config_invalid"]},
                "candidate_only": True,
                "formal_scoring_permitted": False,
                "csi": None, "level": None}

    # ---- D7 候选接线（显式 debug 入口；完整前缀同源对账 + 共享配置）----
    d7_stats = None
    d7_note = "D7 候选接线未开启（默认入口：保守 pending/missing）"
    if allow_d7_candidate:
        obs_rows, d7_reasons = _d7_prefix(joint, loaded, zone, fs, fe)
        if d7_reasons:
            return _reject(echo, d7_reasons)
        valid_frames = {f for f, s in (loaded["frame_status"] or {}).items()
                        if s == zm.VALID}
        d7_stats = d7mod.dwell_online_stats(
            obs_rows, zone, fs, fe, meta["fps"],
            frame_valid=valid_frames,
            min_samples=wc["min_samples"],
            coverage_min=wc["coverage_min"],
            session_id=identity["session_id"],
            roi_version=identity["roi_version"])
        # 绑定回声核验：D7 统计身份与窗口身份一致；统计 fps 与实际
        # 联合消费 fps 一致；打入可信窗口标记（frame_start/frame_end），
        # 供 adapter 核验统计结果与目标窗口一致（旧窗结果不得误用）
        b = d7_stats["bindings"]
        if b["zone"] != zone or b["session_id"] != identity["session_id"] \
                or b["roi_version"] != identity["roi_version"]:
            return _reject(echo, ["d7_binding_mismatch: 在线统计身份与"
                                  "窗口身份绑定不一致，拒绝消费"])
        if d7_stats["config_snapshot"].get("fps") != meta["fps"]:
            return _reject(echo, ["d7_fps_mismatch: D7 在线统计 fps 与"
                                  "实际联合消费 fps 不符，拒绝消费"])
        d7_stats = dict(d7_stats)
        d7_stats["_trusted_window"] = {"frame_start": fs,
                                        "frame_end": fe}
        d7_note = ("D7 候选接线：csi_dwell_online 只读消费，质量状态="
                   + str(d7_stats["quality_state"]))

    # ---- adapter（M4 指标状态）→ M4 门控 → M3 候选归一化 -------------
    wd = (joint["windows"][window_index].get("window_density") or {})
    wd = wd.get(zone)
    built = wa.build_indicator_states(
        zone, app, dyn_win, wd, joint["v1_track_segments"],
        session_id=meta.get("session_id"),
        main_direction_version=(meta.get("main_direction_config") or {})
        .get("versions", {}).get(zone),
        gating_params=gp, window_config=wc,
        d7_candidate=d7_stats)
    gating = m4.evaluate_gating(app, built["indicator_states"], gp)
    # B1/收尾 B：D4 当前窗口口径全部由可信构造冻结的 zone_cfgs 快照
    # 构造（实际消费区域/实际阶段/显式候选用途准入）；缺失/不匹配时
    # D4 保守 missing——score_d4 按 scope 不符拒绝；调用方 scope 不参与
    d4_scope = _build_d4_scope(joint, zone)
    scopes = {"D4": d4_scope}
    d6_ctx, d6_note = _resolve_d6_context(app, domain_context, identity,
                                          zone, joint)
    scores = m3.evaluate_scores(
        gating, indicator_states=built["indicator_states"],
        references=references, current_scopes=scopes,
        domain_context=d6_ctx,
        d7_candidate=allow_d7_candidate)

    # ---- 最终资格复核（只判定候选资格，不产出 CSI/level）--------------
    crit = list(gating.get("critical") or [])
    v_score = list(scores.get("V_score") or [])
    raw_state = gating.get("output_state")
    qual_reasons = []
    if raw_state == "fault":
        qual_reasons.append("raw_gate_fault: M4 优先级 A 故障，无候选资格")
    else:
        missing_crit = sorted(set(crit) - set(v_score))
        if missing_crit:
            qual_reasons.append("critical_domain_missing_in_V_score: "
                                + ",".join(missing_crit)
                                + "（关键域缺失禁止获得候选综合评分资格）")
        if len(v_score) < params["min_valid_domains"]:
            qual_reasons.append(
                f"insufficient_valid_domains: |V_score|={len(v_score)}"
                f" < min_valid_domains={params['min_valid_domains']}"
                "（当前候选门槛 4，未冻结）")
        if raw_state not in ("computable", "partial"):
            qual_reasons.append(f"raw_gate_state_not_scorable: {raw_state}"
                                f"（{gating.get('reason')}）")
    eligible = not qual_reasons

    return {"integration_state": "integrated",
            "output_state": raw_state,
            "raw_gate_state": raw_state,
            "identity_echo": echo,
            "window_config": wc,
            "window": {"frame_start": fs, "frame_end": fe,
                       "index": window_index},
            "time_base": FIXED_FPS_TIME_BASE,
            "applicable": gating.get("applicable"),
            "critical": crit,
            "raw_valid_set": scores.get("raw_valid_set") or [],
            "V_score": v_score,
            "scores": scores,
            "gating": gating,
            "d7_online": built["meta"].get("d7_online"),
            "d7_note": d7_note,
            "d6_note": d6_note,
            # ---- M7-P0.5 留痕补丁：同一次实际 adapter 执行的两快照 ----
            # （独立深拷贝，与输入 joint/loaded 及输出其余字段隔离；
            # 不重算、不再次运行 adapter/M4/M3/任何指标计算）
            "indicator_states_snapshot": copy.deepcopy(
                built["indicator_states"]),
            "adapter_meta": copy.deepcopy(built["meta"]),
            "reference_config": {
                "config_version": references["config_version"],
                "digest": reference_config_digest(references)},
            "final_qualification": {
                "candidate_scoring_eligible": eligible,
                "reasons": qual_reasons,
                "min_valid_domains": params["min_valid_domains"],
                "note": "output_state/raw_gate_state 为 M4 原始门控状态，"
                        "不得直接解释为归一化后最终可评估（raw computable "
                        "≠ 最终可评估）；V_score ⊆ V ⊆ A 且 critical ⊆ A "
                        "经 M3/M4 保证并复核；归一化参考无效域已退出 "
                        "V_score 后重新核对；degraded 不自动获得资格；仅候"
                        "选单域分值与资格判断，M5 聚合/M6 等级未实施"},
            "candidate_only": True,
            "formal_scoring_permitted": False,
            "csi": None, "level": None,
            "integration_version": INTEGRATION_VERSION,
            "rules_config_version": cr.RULES_CONFIG_VERSION}
