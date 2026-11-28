# RQ3 视频评价 v2 与 RQ3↔RQ2 接口联调记录（2026-11-27 最终收尾整改二、三）

## 一、视频评价 v2（整改二：dets/tracks 拆分 + frame_status）

按 2026-11-27 最终收尾复审第二节整改，重写 `scripts/rq3_video_eval.py`
（v1 产物已归档 `outputs/exp_rq3_video_eval_v1_trackreturn/`，旧统计口径
标注"track 返回框统计"，不再引用）。

**视频**：`data/raw/baseline_video_sample04.mp4`，3840×2160，元数据 1313 帧，
SHA-256 `08ce59bd6eadded491e0a6c25e77efa9c2ab4588f5bac66dd99ee87594c8db03`
（火把节授权视频，仅本地推理，不外传）。

**口径**：conf 0.25 / NMS IoU 0.7 / max_det 300 / imgsz 1280；ByteTrack
（ultralytics `model.track`，persist）；B0 额外按 COCO person 类别筛选；
权重加载前白名单 SHA-256 核验（B0/E0/E4a，INT8/960 不在列，核验失败即拒绝加载）。

**产物**（`outputs/exp_rq3_video_eval/`，每模型一个子目录）：
- `dets_<model>.csv`：NMS 后、进跟踪器前的全部检出（检测 MAE 口径）；
- `tracks_<model>.csv`：仅有效跟踪身份（track_id ≥ 0，-1 禁止入列），
  列 = RQ2 v1 接口字段（`frame_id,timestamp_s,track_id,x1,y1,x2,y2,conf,`
  `camera_id,image_width,image_height,coordinate_system`）；
- `count_curve_<model>.csv`：`frame_id,n_dets,n_tracked,ts` 双列计数曲线；
- 根目录 `frame_status.csv`：逐帧 valid/missing/invalid（本视频 11 帧读取
  失败记 missing），`count_points.json` + `count_points_worksheet.csv`
  保留原 10 个人工计数时点（推理前固定，未重新抽样）。

**三模型统计**（总帧 1313，详见 `run_summary.json` 与各 summary）：

| 模型 | 总检出 dets | 有效轨迹行 | 轨迹数 | 耗时/帧 | 疑似ID切换 |
|---|---|---|---|---|---|
| B0 | 4272 | 4142 | 245 | 28.1 ms | 0 |
| E0 | 14436 | 14434 | 513 | 36.6 ms | 3 |
| E4a | 10551 | 10546 | 424 | 23.8 ms | 2 |

- **检测 MAE 与跟踪 MAE 分开**：检测口径用 dets 列，跟踪口径用
  tracks（有效身份）列；v1 的旧计数 4272/14436/10551 实为 track 返回框
  口径，与 v2 的 dets 总量一致已复核（v1≈v2 dets），但 v2 起一律以
  dets/tracks 拆分口径为准。
- 人工计数（10 时点）待人工回填 `count_points_worksheet.csv` 后计算
  MAE——需要人看视频点数，属人工任务。

## 二、RQ3↔RQ2 接口联调（整改三）

以黄的 `zone_metrics_v1.py` 实际接口为准（源码核验；本地只读副本
`scripts/zone_metrics_v1.py`，**不入库、不上传**——联调后保留在本地
outputs 引用即可）。验证脚本 `scripts/rq3_rq2_joint_check.py`，产物
`outputs/exp_rq3_rq2_joint_check/`。

**硬性检查（全部 PASS）**：
- 无负 track_id；无重复 (frame_id, track_id)；
- 时间戳列名 `timestamp_s` 且非全零（v1 中 `timestamp_s` 缺失会被
  `r.get("timestamp_s", 0)` 吞零，必须显式提供）；
- 前 200 行 timestamp_s ≈ frame_id/fps（±0.5s 容差）；
- 元数据 camera_id / image_width / image_height / coordinate_system
  整列一致（coordinate_system="pixel_xy"，未伪造标定）。

**用例 1 合成轨迹**（双区凸多边形 + 跨区 + 缺口 + 全 missing 段）：
实际跑通 `compute()`，A 区 2 轨迹（跨区轨迹 1 + 轨迹 2）、B 区 1 轨迹
（跨区轨迹 1），区域归属正确；quality 字段全零（无丢弃、无坏时间戳、
无歧义分配）。`joint_synthetic.json`。

**用例 2 真实视频轨迹**（E4a tracks 前 300 帧切片 + 整幅单区）：
1825 行轨迹实际跑通 `compute()`，288 个身份进入指标，quality 全零。
`joint_real_video.json`。

**接口结论**：RQ3 v2 轨迹输出与 RQ2 v1 入口**实际兼容**，可交付黄直接
消费；未改动 zone_metrics_v1.py 本体。

---

# v3 整改（2026-11-28 最终交付核验：HOLD 整改二、三）

按 2026-11-28《RQ3 最终交付核验：HOLD》整改，`rq3_video_eval.py` 重写为 v3，
产物 `outputs/exp_rq3_video_eval_v3/`。

## 整改二：视频评价（六项全部执行）

1. **dets 真分离**：钩子捕获 `BYTETracker.update` 输入（NMS 后、进跟踪器
   前的 (N,6) xyxy+conf+cls，原图坐标）为 dets 层数据源；注意 ultralytics
   8.4.150 的 Boxes 须取 `.data` 才是 ndarray（`.numpy()` 会递归爆栈）。
2. **EOF 缺帧谜案**：独立逐帧解码验证本视频恰 1313 帧 = 元数据 1313；
   v2 所记 11 个"missing"（帧 1313–1323）全部是 EOF 后重复读取尝试，
   非视频缺帧。v3 判据：成功解码数达到元数据帧数后的读取失败 = 正常片尾
   停止，不计缺失；中段失败重试 3 次仍失败才记 missing。
3. **质量计数分列**（每模型 summary）：decoded_frames（实际成功解码，
   非循环次数）/ video_expected_frames（元数据）/ missing_frames /
   infer_fail_frames / eof_tail_read_attempts。本视频三模型均
   decoded 1313 = expected 1313、missing 0、推理失败 0、dets 捕获 1313/1313。
4. **每模型独立状态**：`frame_status_<model>.csv` 每模型一份；合并文件
   取最重语义（invalid > missing > valid），模型间不一致计数
   （本视频 0 处），不再 setdefault 吞状态。
5. **无效帧空值语义**：count_curve 对 missing/invalid 帧 n_dets/n_tracked
   输出空串（非 0），MAE 计算不得当真实零值。
6. **人工时点与指纹**：10 时点原样保留（count_points.json 不变）；
   视频 SHA-256 启动硬核验（08ce59bd…，变更即拒绝运行）。

v3 三模型统计（dets 为 NMS 后全检出，tracks 为有效身份行）：

| 模型 | dets 总数 | 轨迹行 | 轨迹数 | 耗时/帧 | 疑似ID切换 |
|---|---|---|---|---|---|
| B0 | 见 run_summary | 4142 | 245 | 21.5ms | 0 |
| E0 | 见 run_summary | 14434 | 513 | 22.2ms | 3 |
| E4a | 见 run_summary | 10546 | 424 | 22.4ms | 2 |

ID 切换候选口径与 v2 完全一致（80px/3 帧内短命新身份接续），0/3/2 复核吻合。

## 整改三：正式接口联调（契约 v1.0）

以黄 `rq2/rq2-rq3-track-contract` 分支（HEAD 34d002c1）的
`docs/RQ2_RQ3轨迹数据接口契约.md` v1.0 为准：
- tracks CSV 坐标系合法值改为 `image_px_top_left_y_down`（v2 的
  `pixel_xy` 已废弃，消费端轨迹/区域冲突校验会拒绝）；
- track_id ≥ 1（-1 哨兵/0 保留值生产端剔除，见 summary dropped_track_rows）；
- timestamp_s = frame_id/fps 全精度（fps=30.00738186164609，禁取整 30）；
- 消费端硬校验（缺 timestamp_s 列/负 track_id/负 frame_id 显式拒绝）
  本地以契约版 zone_metrics_v1.py 复核：合成用例 + 真实前 300 帧切片
  硬检查全 PASS；黄的 `test_rq2_rq3_contract.py` 10 例本地全 PASS。
- 交付样本：`outputs/exp_rq3_video_eval_v3/sample_delivery_e4a_first300/`
  （tracks_sample.csv 1825 行 + zones_sample.json + frame_status +
  summary + README），由黄独立运行消费端测试后回填契约 §七验收状态。

## 整改一：修复交付版本

根因：PR #9 合并（2026-11-27 20:40）早于最终整改推送（22:20），
4cd66599 未进入 main。修复：从最新 main（含 PR #3 的 RQ2 成果）
建 `rq3/pc-validation-final-fix` 分支，迁移全部整改 + 本记录 +
三端对照 final JSON + v3 运行统计 + 联调结果 + 交付样本，
单次 commit 推送，补充 PR 交付。
