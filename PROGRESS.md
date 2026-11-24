# 项目进度（阶段制，替代月度）

最后更新：2026-11-24（邓童心）
当前状态：**第二轮复审 ACCEPT WITH SCOPE——微调数据准备已批准并完成大部分；正式训练待启动申请批准**。
复审基线 HEAD：377cb3c5（本轮数据准备提交见文末）。

总规划见 [docs/阶段规划.md](docs/阶段规划.md)（五阶段 v3，当前处于阶段一）。

## 一、9 月 CV 基线与审查整改

见前版 PROGRESS（遮挡口径修复、基线 0.3346、zone_metrics v0.1、11 手算用例、
双基准政策、五阶段规划 v2 均已完成并通过二轮复审 ACCEPT）。

## 二、微调数据准备（第二轮复审指令一，本轮完成）

1. **数据清单与隔离**（✅）：训练集 CrowdHuman train 抽样 4000 张（seed=42，
   `outputs/exp_rq1_data_prep/train_ids_crowdhuman.csv`）；独立测试集 COCO/CrowdHuman 各 200 张
   （seed=1，与 dev 零交集）；`isolation_report.txt` 结论 **PASS**（四清单互不相交）。
2. **标注转换脚本**（✅ 就绪）：`scripts/prepare_finetune_data.py`（odgt→YOLO 标签，
   ignore/非 person 剔除、越界框处理、sha256 清单）；待训练图像解压后一键生成。
3. **B0 官方 AP 评测链路**（✅ 完成，`outputs/exp_20261125_b0_official_ap/`）：
   - COCO dev 200：mAP50-95=**0.4782**，AP50=0.7339，AP75=0.5142
   - CrowdHuman dev 200：mAP50-95=**0.2084**，AP50=0.4645，AP75=0.1653
   - 完整精度检出（无 0.1px 舍入）；子集实验范围声明在案。
4. **低照度评价集设计**（✅ 冻结）：`docs/低照度评价集设计.md`——逐人框标注才可报
   目标级 P/R/AP；来源 A（CrowdHuman 暗光子集，框级 GT 现成）主评价 E1。
5. **各组训练配置**（✅ 冻结）：`docs/微调实验配置.md`——B0→E0→E2→E1 顺序，
   通用超参一致，算力估算单组 20–30h（RTX 5060）。
6. **CI 校验入口**（⏳ 待创建）：设计为 `.github/workflows/ci.yml`——手算用例（stdlib）+
   匹配单测（numpy/scipy），无需 GPU 与原始数据。内容已定稿，但自动推送通道无法写入
   `.github/` 路径，**需网页端手动创建**（Actions → New workflow，粘贴 ci.yml 内容，
   模板见本仓库 issue 或向邓索取）。

## 三、阻塞项与状态

- **训练图像下载中**：`CrowdHuman_train01.zip`（2.97GB）经 hf-mirror 后台下载，
  速度约 45KB/s，预计 ~18 小时；完成后跑 `prepare_finetune_data.py labels` 生成标签。
- **正式训练**：未启动。待图像就绪 + 审查批准训练启动申请后执行 E0/E2。
- zone_metrics v0.2 三个边界问题（A→B→A 合并、无效轨迹污染、全窗口无效输出 0）
  已记入黄的任务（二轮复审裁定 ADJUST，不阻塞 RQ1/硬件）。

## 四、待办（按优先级）

1. 【陈+夏】硬件采购下单（时间检查点 2026-12-05，见阶段规划 v3）
2. 【黄】10 时点独立人工计数（完成后重算 MAE，不简单签署 195.3）
3. 【邓】观看 6 个 ByteTrack 失败案例并签认
4. 【邓】RKNN PC 侧工具链 + 输入输出契约验证（与陈）
5. 【黄】zone_metrics v0.2 + CSI 公式对照申报书完善
6. 【黄+夏】Web 后端（黄）/ 前端（夏）离线原型
7. 【夏+黄】火把节视频授权核查（完成前限制相关素材提交外部 AI 服务）

## 五、复现入口

见 [code/README.md](code/README.md) 与 [docs/实验产物清单.md](docs/实验产物清单.md)。
新增：`scripts/prepare_finetune_data.py`、`scripts/make_test_split.py`、
`scripts/official_ap_eval.py`。
