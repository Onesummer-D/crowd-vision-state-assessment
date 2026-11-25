# B0 固定开发集 COCOeval 协议 AP 评价（预训练 YOLOv8n，完整精度检出）

实验 ID：exp_20261125_b0_official_ap
日期：2026-11-24（数值 2026-11-25 按实际 CSV 复核更正，第三轮复审 3.1/3.2）
状态：✅ 完成（第三轮复审裁定：作为固定开发集上的 COCOeval 协议评价结果**有条件接受**）

## 方法与口径（第三轮复审更正命名）

- 模型：YOLOv8n COCO 预训练（未训练），推理 conf=0.001 收集全量候选（AP 计算需要全置信度区间）
- **检出框完整精度保存**（JSON，无 0.1px 舍入），消除历史 CSV 舍入口径差异
- 评测协议：pycocotools COCOeval bbox 协议（IoU 0.50:0.05:0.95，maxDets=100），
  结果统一命名为**"固定开发集上的 COCOeval 协议 AP 评价"**
  - COCO 侧：GT = instances_val2017.json 子集（固定 dev 200 张、person、剔除 iscrowd）——
    注意与完整官方评价设置存在区别（iscrowd 已剔除）
  - CrowdHuman 侧：GT 由 odgt fbox 构造 COCO 格式（剔除 ignore/非 person）后跑同一 COCOeval——
    **这不称为 CrowdHuman 官方评价协议的等价实现**（其原生评价还涉及漏检率与 ignore 区域等专门规则）；
    CrowdHuman 专用评价指标列入后续补齐计划（见 `docs/APmAP口径与补齐计划.md`）
- **范围声明**：固定 200 张子集结果属子集实验，不与全量排行榜混用

## 结果（以下数值与 ap_metrics_*.csv 完全一致）

| 数据集（dev 200 张） | mAP50-95 | AP50 | AP75 | AP_s | AP_m | AP_l | AR100 |
|---|---|---|---|---|---|---|---|
| COCO val2017 子集 | **0.4782** | 0.7339 | 0.5136 | 0.3280 | 0.6348 | 0.4810 | 0.6525 |
| CrowdHuman val 子集 | **0.2084** | 0.4645 | 0.1648 | 0.1402 | 0.1549 | 0.2650 | 0.3390 |

## 耗时口径说明（第三轮复审 3.2）

- 推理耗时以 CSV `time_mean_ms` 为准：COCO 侧 **265.5ms/图**、CrowdHuman 侧 **71.7ms/图**
  （端到端单图、imgsz=1280、RTX 5060、conf=0.001 全量候选收集）。
- 9 月基线报告中的 61.8ms / 51.2ms 为 conf=0.25 工作点单次前推口径，统计范围不同，不可直接比较；
  最终报告一律以实际实验 CSV 生成，禁止手动转抄。

## 与自定义口径的关系

- 自定义口径（conf≥0.25 固定阈值）：COCO recall=0.7427、CrowdHuman recall=0.4633——
  是工作点指标；AP 是全区间综合指标，两者互补，不互相替代。
- 后续每组微调实验（B0/E0/E2/E1/E3）均同时报：自定义 P/R/MAE（含遮挡分层）+ 本口径 AP。
- B0 的 AP 即微调对照的对外口径基线（COCOeval 协议）。

## 产物

- `gt_coco200.json` / `dets_coco200.json` / `ap_metrics_coco200.csv`
- `gt_crowdhuman200.json` / `dets_crowdhuman200.json` / `ap_metrics_crowdhuman200.csv`
- 复算入口：`scripts/official_ap_eval.py`（已参数化：--weights/--ids/--out，禁止覆盖本目录产物）
