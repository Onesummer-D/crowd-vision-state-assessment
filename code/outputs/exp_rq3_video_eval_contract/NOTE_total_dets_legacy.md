# NOTE：exp_rq3_video_eval_contract 历史产物口径说明（2026-11-28 统筹裁定补充）

本目录为契约 v1.0 整改版全量推理产物（2026-11-27，`rq3_video_eval.py` 契约版，分支 `rq3/rq2-rq3-contract-fix`）。

自 2026-11-28 起：

1. 本目录仅作**历史对照**保留，不删除；正式生产端实现以 PR #13（契约 v1.1，`code/outputs/exp_rq3_video_eval_v1_1_sample/`）为准，PR #11 已被 PR #12/#13 取代。
2. **口径提醒**：本目录各 `summary_*.json` 中的 `total_dets` 来自**旧「跟踪返回框」口径**（ByteTrack `update` 返回框），**不是检测层口径，不再作为正式检测统计**。正式检测统计以 v1.1 dets 层（NMS 后、进入跟踪器前钩子捕获，原图坐标）为准。
3. 本目录轨迹行（tracks）与 v1.1 tracks 同为有效身份（track_id>=1）口径，可作历史对照参考。
