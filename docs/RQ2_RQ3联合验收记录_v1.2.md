# RQ2-RQ3 轨迹接口联合验收记录（契约 v1.2 / 生产端 v1.2.1）

| 项 | 值 |
|---|---|
| 记录状态 | **PENDING（黄尚未独立验收 v1.2，本记录不代替签认）** |
| 记录日期 | 2026-11-28（PR #16 二轮复审整改后） |
| 契约版本 | docs/RQ2_RQ3轨迹数据接口契约.md **v1.2（含 v1.2.1 二轮整改记录）** |
| 生产端 | `rq3_video_eval v1.2.1`，分支 `rq3/video-eval-contract-v1.1`，PR #16 |
| 消费端 | 黄的 `zone_metrics_v1.py` / `zone_metrics_dynamic.py`（PR #10 分支，零改动） |
| 样本 | `code/outputs/exp_rq3_video_eval_v1_2_sample/`（授权视频 sample04，SHA-256 `08ce59bd…c8db03`，1313 帧 @ 30.00738186164609fps） |

## 一、版本指纹

| 项 | 生产端 | 消费端 |
|---|---|---|
| HEAD | PR #16 最新（见 PR 页面；交付时 `9f8a958f` 之后为二轮整改新 HEAD） | PR #10 分支 `1d54ffca` |
| Tree | 以 PR #16 页面为准 | `1d54ffca` 对应 Tree 见 PR #10 |
| Base | `rq2/zone-metrics-v1-dynamic` @ `1d54ffca`（显式确认，非自动重定基；PR #10 合并 main 后须再次确认并人工 rebase） | main @ `4346339c`（二轮裁定基线） |

样本 manifest 指纹：`delivery_manifest.json`（24 文件逐条 SHA-256）；
视频完整 SHA-256 `08ce59bd6eadded491e0a6c25e77efa9c2ab4588f5bac66dd99ee87594c8db03`
与 `code/records/video_source_registry.json` 登记一致。

## 二、逐项检查

| # | 检查项 | 生产端结果（邓侧） | 消费端结果（黄侧） | 状态 |
|---|---|---|---|---|
| 1 | 三模型全片计数（1313 帧，与 main v3 口径一致） | B0 5715/4142、E0 18162/14434、E4a 13633/10546；解码 1313/1313，missing 0 / 推理失败 0 / 钩子未触发 0 / 重复触发 0 | 独立复算一致（二轮复审确认） | ✅ |
| 2 | 时间戳：dets/tracks/count_curve 逐帧 == frame_id/fps 全精度 | 生产端自检 + 独立校验器 v1.3 正式模式 0 ERROR（三模型目录） | 待黄核验 | PENDING |
| 3 | 身份轨迹：仅 track_id≥1；未关联检出保留 dets 层 | 自检 + 校验器通过；unassigned_dets 为算术差（非关联证明） | 待黄核验 | PENDING |
| 4 | 帧状态：完整覆盖、失败帧空值语义、合并禁默认 valid | 独立校验器 v1.3：失败帧空值合法/残留行拒绝/范围外拒绝/覆盖缺口硬失败；合并逻辑单测通过 | 待黄核验 | PENDING |
| 5 | 钩子完整性：对账、零检出区分、重复触发、触发后异常 | 互斥计数对账（15 组测试 + 真实冒烟 48 帧通过） | 不直接消费 | ✅（生产端侧） |
| 6 | 区域人数（检测层 vs 轨迹层分列） | 两套人数分别保留于 dets/tracks 与 count_curve | v1.1 样本已实测（§4.7.1）；**v1.2 样本待黄重跑对比** | PENDING |
| 7 | 速度/方向/流量/停留/质量门控消费 | zones.json（验证用途）已附各模型目录 | **待黄执行** `rq2_real_consumption_test.py <model_dir>` | PENDING |
| 8 | 未标定：物理指标全 None，无虚构标定 | 校验器硬拒绝未标定物理指标；样本物理指标全 None | v1.1 样本已验证；v1.2 待黄确认 | PENDING |
| 9 | rect/输入形状留证（板端等价性边界） | v1.2.1 起 run_summary 记录 input_shapes_observed / rect；**P0 视频结果不宣称固定 1280 方形板端等价** | 板端线待 RK3588 到货实测 | PENDING（板端前置） |
| 10 | 双数据源对比证据 → CSI 输入口径 | 待黄产出 | **待黄产出并回填契约 §七** | PENDING |
| 11 | E0/E4a 大文件完整 SHA-256 本地核验 | 远端独立核验 B0 一致（二轮确认）；E0/E4a 审查接口未返回正文 | **待黄本地核验** | PENDING |

## 三、双方实际运行结果

- **生产端（邓侧，2026-11-28）**：`test_rq3_video_eval_v11.py` 15 组全绿
  （含 RQ3_REAL_SMOKE=1 真实视频 48 帧冒烟，v1.2.1）；缺陷注入 33 项全部
  检出；`test_rq3_track_contract_format.py` 22 例全绿；
  `rq3_track_contract_check.py` v1.3 正式模式对样本 b0/e0/e4a 均
  0 ERROR；`test_rq2_rq3_contract.py` 16 例全绿；
  `run_hand_cases_dynamic.py` 全量通过。CI 10 job 全绿。
- **消费端（黄侧）**：v1.1 样本消费测试与区域级双数据源对照已完成
  （契约 §4.6.1/§4.7.1）；**v1.2 样本独立消费、异常数据验收与 §七
  回填待黄执行**。

## 四、未验证项目与边界

1. GT=UNAVAILABLE / MAE=N/A：火把节人工计数已取消；定量评价待受控采集数据。
2. CSI 最终输入口径与质量阈值：未冻结，双数据源实际消费完成不宣布。
3. 板端等价性与真实相机采集时间戳：待 RK3588 集成线实测。
4. 公开共享范围：manifest 的"团队仓库共享"授权与公开发布范围的区分，
   待负责人及夏、黄确认；确认前不新增公开真实样本，未来公开版本以
   source_id + 文件名 + SHA-256 替代绝对本地路径。
5. 正常样本未因校验器整改重跑（二轮裁定）；既有 v1.2 样本在新语义下
   0 ERROR 通过，产物无需变更。

## 五、签认

| 角色 | 姓名 | 签认 | 日期 |
|---|---|---|---|
| RQ3 生产端 | 邓 | 已提交（PR #16，待 CI/合并纪律） | 2026-11-28 |
| RQ2 消费端 | 黄 | **PENDING（v1.2 独立消费与 §七回填后签认）** | — |
| 负责人 | — | PENDING（公开共享范围确认） | — |
