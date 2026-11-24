# 项目进度（阶段制，替代月度）

最后更新：2026-11-25（邓童心）
当前状态：**第三轮复审 ADJUST WITH PARTIAL APPROVAL → P0 整改进行中（分支 rq1/finetune-readiness）**。
正式训练（E0/E2/E1）继续 HOLD；E0 五项证据齐备后提交训练启动申请。

总规划见 [docs/阶段规划.md](docs/阶段规划.md)（五阶段 v3，当前处于阶段一）。

## 一、9 月 CV 基线与审查整改

见前版 PROGRESS（遮挡口径修复、基线 0.3346、zone_metrics v0.1、11 手算用例、
双基准政策、五阶段规划 v2 均已完成并通过二轮复审 ACCEPT）。

## 二、微调数据准备（第二轮复审指令一，已完成）

1. **数据清单与隔离**（✅）：训练集 CrowdHuman train 抽样 4000 张（seed=42）；
   独立测试集 COCO/CrowdHuman 各 200 张（seed=1，与 dev 零交集）；
   隔离报告强化版（第三轮整改）：缺清单报 NOT_READY、五份清单 SHA-256 留痕、
   dev 清单副本入 exp_rq1_data_prep 供独立核验。结论 **PASS**（三清单互不相交，
   低照度评价集待生成后补查）。
2. **数据准备脚本整改**（✅ 第三轮 P0）：`prepare_finetune_data.py` 重写——
   修复 relative_to 路径错误；Ultralytics 标准结构 `datasets/crowdhuman_finetune/
   {images,labels}/{train,val}` + dataset.yaml（硬链接，不复制数据）；验证集闭环
   （dev 200 同时生成 val 图像与标签）；缺失图像/重复 ID/无标注一律硬失败 exit 2，
   `--allow-partial` 仅供管道验证；转换统计入 labels_stats.json + 抽查可视化 vis/。
   **Ultralytics 加载器实读通过**（train 1278/1278、val 200/200，0 corrupt）。
3. **训练图像分布核查**（✅）：4000 张 = train01 1278 + train02 1383 + train03 1339
   （`scripts/check_zip_coverage.py` 用 HTTP Range 读 zip 中央目录，不下载本体）。
   train01 ✅ 已下载解压（5000 张）；train02/03 后台下载中（镜像限速，预计数小时）。
4. **B0 固定开发集 COCOeval 协议 AP 评价**（✅ 口径按第三轮裁定更名）：
   - COCO dev 200：mAP50-95=**0.4782**，AP50=0.7339，AP75=0.5136（以 CSV 为准）
   - CrowdHuman dev 200：mAP50-95=**0.2084**，AP50=0.4645，AP75=0.1648
   - 耗时：COCO 265.5ms / CrowdHuman 71.7ms 每图（conf=0.001 全量候选，与 9 月
     conf=0.25 口径不同不可直接比较）；README/PROGRESS 手填数值已按 CSV 更正。
   - 评测脚本参数化（--weights/--ids/--out/--force），历史产物目录默认拒绝覆盖。
5. **E2 遮挡增强整改**（✅ 机制验证）：实测 ultralytics 8.4.150 `copy_paste` 对纯框
   标注**不生效**（segments 空 → drawContours 空转；探针 copypaste_probe.json：
   cp=0.3 与 cp=0 实例增量无差异）。改用 `scripts/occlusion_aug.py` 受控局部遮挡
   （p=0.5、1–4 块、70% 贴人、可见<30% 删框并计数）；探针：触发率 0.5（16/32）、
   贴人 26 次、删框 3，增强前后样本在 `e2_occlusion_probe/before_after/`（本地）。
6. **合成测试**（✅ 13 例，stdlib only）：`tests/test_prepare_finetune_data.py`
   覆盖标注转换、重复 ID、缺失图像、零人图、隔离 NOT_READY 判定。

## 三、第四轮复审整改（2026-11-25，PR #1 追加提交）

- **下载提速（批准试验）**：单连接 55KB/s / 8 连接并行约 890KB/s（16 倍）；官方源直连不通。
  自研 `scripts/parallel_fetch.py`（Range 分段 + 断点续传 + 块校验）后台下载 train02/03 中。
- **E0 冒烟测试（批准执行）✅**：128 张独立 smoke 清单（seed=20251125）+ 完整 dev 200；
  1 epoch / batch=16 / imgsz=1280，全程约 249s：标签加载 128/128 零 corrupt、loss 正常、
  验证链路通、best/last 权重保存 ✅；稳态约 3.5s/it → **7500 steps 约 7–8h/组**；
  峰值显存 8.38GB（触发共享内存回退）→ 正式实验建议 batch=8。
  产物 `outputs/exp_e0_smoke/`（本地，已 gitignore）；`verify --mode smoke` PASS。
  注意：ultralytics 8.4.150 会把 yolov8n.pt 名称重定向到 yolo26n.pt 并尝试联网下载
  （本机 github 直连不通），冒烟入口 `scripts/train_smoke.py` 用中性文件名绕过。
- **verify 整改（复审 3.1）**：分 smoke/formal 模式——目录 ID 集合 vs 冻结清单完全一致
  （无缺/无残留/无重复）、加载器实读一致、强制清缓存；formal 模式强制 N_TRAIN=4000；
  build_split 写入前清理残留文件并计数。
- **E2 整改（复审 3.2/3.3）✅**：bbox 格式自适应（默认 xywh+归一化已实测确认）；
  遮挡并集面积（像素掩码，重叠块不重复计）；图像复制防污染（探针 before 零污染）；
  固定种子 + 计数器；新增 12 例几何合成测试；**训练链 1 epoch 验证 PASS**
  （触发率 0.508 / 删框 4 / workers=0 计数审计，`outputs/exp_e2_chain_check/`）。
- **工程**：新增 `.gitignore`（datasets/权重/cache/冒烟产物不入库）；
  CI matching-tests job 追加遮挡几何测试。

## 四、阻塞项与状态

- **train02/03 并行下载中**（约 890KB/s，预计共 1.5–2h）；完成后解压到 Images_train，
  重跑 `prepare_finetune_data.py labels`（硬失败，应得 4000/4000）+ `verify --mode formal`。
- **正式训练**：未启动（HOLD）。E0 五项证据已齐四项；待 4000 张完整性 formal 校验通过后
  由邓提交训练启动申请（batch 建议 8）。
- zone_metrics v0.2 为黄玥主责，不阻塞 RQ1。

## 五、待办（按优先级）

1. 【陈+夏】硬件采购下单（时间检查点 2026-12-05）
2. 【邓】train02/03 完成后：重跑 labels（硬失败）→ E0 冒烟测试 → 提交训练启动申请
3. 【黄】10 时点独立人工计数（完成后重算 MAE，不简单签署 195.3）
4. 【邓】观看 6 个 ByteTrack 失败案例并签认
5. 【邓】RKNN PC 侧工具链 + 输入输出契约验证（与陈）
6. 【黄】zone_metrics v0.2 + CSI 公式对照申报书完善
7. 【黄+夏】Web 后端（黄）/ 前端（夏）离线原型
8. 【夏+黄】火把节视频授权核查（完成前限制相关素材提交外部 AI 服务）

## 六、复现入口

见 [code/README.md](code/README.md) 与 [docs/实验产物清单.md](docs/实验产物清单.md)。
新增：`scripts/check_zip_coverage.py`、`scripts/occlusion_aug.py`、
`scripts/probe_copypaste.py`、`tests/test_prepare_finetune_data.py`。
数据准备校验命令：`scripts/prepare_finetune_data.py labels|verify`（verify 需 ultralytics）。
