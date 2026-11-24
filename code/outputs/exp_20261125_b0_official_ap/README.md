# B0 官方 AP 评测（预训练 YOLOv8n，完整精度检出）

实验 ID：exp_20261125_b0_official_ap
日期：2026-11-24
状态：✅ 完成（第二轮复审指令 一.3/一.4）

## 方法与口径

- 模型：YOLOv8n COCO 预训练（未训练），推理 conf=0.001 收集全量候选（AP 计算需要全置信度区间）
- **检出框完整精度保存**（JSON，无 0.1px 舍入），消除历史 CSV 舍入口径差异
- 评测协议：pycocotools COCOeval 标准 bbox 协议（IoU 0.50:0.05:0.95，maxDets=100）
  - COCO 侧：GT = instances_val2017.json 子集（固定 dev 200 张、person、剔除 crowd）
  - CrowdHuman 侧：GT 由 odgt fbox 构造 COCO 格式（剔除 ignore/非 person），
    同一 COCOeval 协议等价实现（官方工具不可用，记录在案）
- **范围声明**：固定 200 张子集结果属子集实验，不与全量排行榜混用

## 结果

| 数据集（dev 200 张） | mAP50-95 | AP50 | AP75 | AP_s | AP_m | AP_l | AR100 |
|---|---|---|---|---|---|---|---|
| COCO val2017 子集 | **0.4782** | 0.7339 | 0.5142 | 0.3283 | 0.6352 | 0.4812 | 0.6520 |
| CrowdHuman val 子集 | **0.2084** | 0.4645 | 0.1653 | 0.1396 | 0.1547 | 0.2646 | 0.3393 |

## 与自定义口径的关系

- 自定义口径（conf≥0.25 固定阈值）：COCO recall=0.7427、CrowdHuman recall=0.4633——
  是工作点指标；AP 是全区间综合指标，两者互补，不互相替代。
- 后续每组微调实验（B0/E0/E2/E1/E3）均同时报：自定义 P/R/MAE（含遮挡分层）+ 本口径 AP。
- B0 的 AP 即微调对照的官方口径基线。

## 产物

- `gt_coco200.json` / `dets_coco200.json` / `ap_metrics_coco200.csv`
- `gt_crowdhuman200.json` / `dets_crowdhuman200.json` / `ap_metrics_crowdhuman200.csv`
- 推理耗时：COCO 侧约 61.8ms/图、CrowdHuman 侧约 51.2ms/图（见 CSV，与 9 月基线一致量级）
