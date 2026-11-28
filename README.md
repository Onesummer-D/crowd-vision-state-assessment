# 面向快速部署场景的人群视觉感知与状态评估系统

**Crowd Visual Perception and State Assessment System for Rapid Deployment Scenarios**

[![CI](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/workflows/ci.yml)
![Stage](https://img.shields.io/badge/stage-research%20prototype-blue)
![Target](https://img.shields.io/badge/target-RK3588-informational)

中央民族大学大学生创新训练项目。

本项目面向临时活动空间、公共通行区域等快速部署场景，研究单摄像头条件下的人群视觉感知、区域状态评估与边缘计算集成。系统以轻量人员检测和多目标跟踪为基础，结合地面标定、区域指标与数据质量门控，探索在本地离线环境下持续提供可解释的人群状态信息的方法。

> 当前为研究原型。算法开发集实验及 PC 侧模型转换已取得阶段性结果，真实设备性能、受控场景评价、CSI 效度与完整系统验收仍在推进。系统定位为辅助观察与管理研判，不用于自动人群控制或事故预测。

## 1. 研究方向

| 方向 | 研究问题 | 技术路线 |
| --- | --- | --- |
| RQ1 视觉感知 | 如何改善轻量模型在遮挡、低照度及场景域偏移下的表现 | YOLOv8n、CrowdHuman/COCO 数据适配、专项增强对照、混合训练、ByteTrack |
| RQ2 状态评估 | 如何将检测和轨迹转化为具有物理意义、可解释的区域状态 | 多边形 ROI、落脚点、地面单应性、动态指标、CSI 与质量门控 |
| RQ3 快速部署 | 如何在便携边缘设备上实现低依赖、可持续运行的感知与展示 | ONNX、RKNN、RK3588、本地存储、局域网 Web、设备与数据质量监测 |

预期形成三类成果：C1 人群感知及状态评估方法与验证报告；C2 便携式边缘感知节点；C3 本地人群状态展示与查询系统。

## 2. 系统架构

```mermaid
flowchart TD
    A["单摄像头 / 离线视频"] --> B["统一预处理与人员检测"]
    B --> C["NMS 后检测结果 dets"]
    C --> D["ByteTrack 有效身份轨迹 tracks"]
    A --> F["逐帧状态与采集元数据"]
    C --> E["区域人数与密度（目标口径）"]
    D --> G["速度、方向、流量与停留"]
    H["ROI 与地面标定"] --> E
    H --> G
    F --> I["数据质量门控"]
    E --> I
    G --> I
    I --> J["CSI 状态评估（规划中）"]
    I --> K["可用指标与异常状态"]
    J --> L["本地存储 / Web 展示（规划中）"]
    K --> L
```

检测数据与有效身份轨迹采用双数据源设计。人数和密度使用检测框口径，运动及事件指标使用有效轨迹口径，两套人数保留对照。该设计已开展区域级比较，正式消费实现及接口冻结仍待联合验收。

物理密度和绝对速度依赖与机位、分辨率及会话相匹配的真实标定。标定无效、帧缺失或指标可靠性不足时，系统应显式降级；不可用值与真实零值分别表达。

## 3. 阶段性研究结果

### 3.1 轻量检测与场景适配

下表来自固定 CrowdHuman dev200、COCO dev200 开发集及冻结低亮度遮挡子集（149 张）。P/R 与人数 MAE 采用项目约定的匹配口径；AP 使用项目固定开发集 COCOeval 协议。结果属于开发集对照，不是数据集完整官方排行榜成绩，也不代表独立测试集性能。

| 模型 | CH Recall | CH 遮挡 Recall | COCO Recall | COCO AP | COCO 人数 MAE | 低亮度遮挡 Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B0 原始基线 | 0.4633 | 0.3346 | 0.7427 | 0.4782 | 1.660 | 0.3482 |
| E0 常规微调 | 0.7980 | 0.7621 | 0.5936 | 0.2730 | 2.855 | 0.7400 |
| E2 遮挡增强 | 0.8012 | 0.7649 | 0.5720 | 0.2716 | 3.005 | 0.7394 |
| E1 暗光增强 | 0.7843 | 0.7434 | 0.5758 | 0.2768 | 2.570 | 0.7376 |
| E4-a 混合训练 | 0.7841 | 0.7431 | 0.6191 | 0.3302 | 2.435 | 0.7276 |

- 常规微调明显改善固定密集人群开发集上的召回，同时出现通用域性能回退。
- 当前 E1/E2 专项增强相对 E0 未观察到明确额外收益；结论限于本次配置、训练随机种子与开发集。
- E4-a 使用 3200 张 CrowdHuman 与 800 张 COCO 训练图像，在固定训练预算下改善微调组的通用域表现，保留较多目标域收益。其 COCO Recall 仍低于候选目标 0.7127。
- 当前首选部署候选为 E4-a，E0 为备选，B0 为原始对照；最终模型尚未冻结。独立测试集继续保留，待模型及评价协议冻结后使用。

证据：[五模型结果报告](code/records/E4a结果报告.md) · [指标主表](code/outputs/exp_e4a_master/master_metrics.csv) · [候选模型登记](code/records/候选模型登记.md)

### 3.2 区域指标与质量控制

已合并的区域指标 v0.2/v1 支持有效身份轨迹处理、多边形区域、原图落脚点、单应性转换、区域占用、驻留及进出事件分类，并提供标定与数据质量检查。

动态指标及统一生产端接口正在联合验收，包括时间窗口流量、物理速度、方向集中度、逆向比例、滞留增长与实时趋势。CSI 方法和阈值仍处于设计与验证阶段。

### 3.3 边缘推理转换

已建立 PyTorch、ONNXRuntime 与 RKNN-Toolkit2 的 PC 侧转换及对照流程。E4-a 的 1280 FP16 配置在 32 张固定开发图像上的记录如下：

| 对照 | 成功配对 | 最大置信度差 | 最大坐标误差 |
| --- | ---: | ---: | ---: |
| PyTorch ↔ ONNXRuntime | 663/663 | 0.00149 | 0.109 px |
| PyTorch ↔ RKNN 模拟器 | 663/663 | 0.06077 | 12.466 px |

结果表明 FP16 转换具有较高一致性，但严格完全等价判据未全部通过。640 FP16 保留为轻量备选，960 的 NMS 边界差异与当前 INT8 输出结构的量化失败均已留档。FP16 获准优先上板验证，最终输入尺寸、吞吐、功耗和运行稳定性需通过真实 RK3588 测量确定。

证据：[三端对照记录](code/records/rq3_rknn_三端对照记录.md) · [32 张最终对照报告](code/outputs/exp_rq3_real32/compare32_E4a_1280_final_report.json) · [模型制品登记](code/records/rq3_制品登记.md)

### 3.4 真实场景验证

极端密集、暗光与过曝并存的视频用于 P0 压力测试，保留感知能力边界及失败案例。由于无法可靠逐人计数，P0 全画面人工真值不可用，人数 MAE 不报告；累计检测数量不作为模型优劣的直接证据。

后续正式定量评价采用知情同意的受控采集，覆盖普通通行、局部聚集、双向通行、区域滞留、低照度和瓶颈通行六类场景。开发参考数据与独立验收数据分别管理。

## 4. 仓库结构

```text
.
├── README.md                项目介绍
├── handoff.md               开发交接与协作手册
├── PROGRESS.md              分阶段进度与历史记录
├── code/
│   ├── scripts/             训练、评价、转换、视频处理及区域指标
│   ├── configs/             实验配置
│   ├── tests/               合成、手算与回归测试
│   ├── records/             实验报告、制品与证据登记
│   └── outputs/             已归档的部分指标、清单和复现证据
├── data/
│   └── data_registry.csv    数据来源、用途及许可台账
├── docs/                    设计、规划与操作说明
└── .github/workflows/       自动化测试
```

原始数据集、受限视频、训练权重及大型模型制品不作为公共下载包提供。仓库中仅保留经审核的代码、配置及必要证据；历史产物与当前正式口径须区分。

## 5. 快速验证

当前仓库以 Python 研究脚本为主，尚未发布一键部署的完整应用。基础回归测试不需要 GPU 或原始数据集。

```bash
git clone https://github.com/Onesummer-D/crowd-vision-state-assessment.git
cd crowd-vision-state-assessment

# Python 3.11（与当前轻量 CI 一致）
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

python -m pip install numpy scipy opencv-python-headless onnx
python code/tests/test_occluded_matching.py
python code/tests/run_hand_cases.py
python code/tests/run_hand_cases_v1.py
python code/tests/test_prepare_finetune_data.py
python code/tests/test_rq3_preprocess.py
python code/tests/test_rq3_compare32_report.py
```

如需执行与 Ultralytics 的真实预处理 parity 专项测试，应在独立环境安装 `ultralytics==8.4.150`，并核对 [CI 工作流](.github/workflows/ci.yml)。部分测试无该依赖时只执行轻量子集。训练与 RKNN 工具链使用独立环境，具体依赖、数据位置、权重指纹和运行参数以实验记录为准。

- 检测与历史基线操作说明：[code/README.md](code/README.md)（包含历史口径，正式数值以最新候选模型登记和主表为准）。
- 数据隔离与评价：[微调实验设计](docs/微调实验设计.md)、[AP/mAP 口径](docs/APmAP口径与补齐计划.md)。
- 板端准备：[RKNN 环境记录](code/records/rq3_rknn_env_record.md)、[硬件开发流程](docs/开发流程_硬件线.md)。

## 6. 开发路线

| 阶段 | 目标 | 当前状态 |
| --- | --- | --- |
| I 软件固化与采购 | 训练对照、指标基础、PC 转换、采购闭环 | 算法与转换已有结果；动态指标、接口及采购继续推进 |
| II 板端集成 | 真实相机与 NPU、标定、离线 Web、30 分钟台架 | 板端准备中，实板证据待补 |
| III 受控验证 | 两轮独立采集、状态参考与 CSI 初校 | 采集方案已设计，待正式采集 |
| IV 中期冻结 | 冻结阶段成果与复核材料 | 待执行 |
| V 结项验证 | 外观域偏移、CSI 独立效度、续航与系统功能 | 待执行 |

详细阶段出口见 [阶段规划](docs/阶段规划.md)，实际任务和分支接续见 [handoff.md](handoff.md)。阶段允许并行，技术出口以验收证据为准。

## 7. 数据、许可与使用边界

研究使用 [COCO](https://cocodataset.org/)、[CrowdHuman](https://www.crowdhuman.org/) 和 [MOTChallenge](https://motchallenge.net/) 等数据资源。各数据集、图像、模型及第三方组件受各自许可和使用条款约束；引用或再分发前须自行核对。

项目优先在设备本地处理视频，受控采集须获得参与者知情同意，并明确访问、留存和公开展示范围。公开仓库的可见性不代表所有实验素材或衍生数据均获公开许可。当前仓库未声明统一开源许可证，代码及材料的再使用、分发以权利人授权和第三方条款为准。

## 8. 协作与引用

项目由中央民族大学信息工程学院学生团队开展。贡献与复现实验采用独立分支、固定配置、可核验产物和 CI 回归机制。研究结果应附实验范围、基线、评价口径与已知局限。

建议引用本项目时注明仓库地址、使用的 commit SHA、实验配置与访问日期。问题反馈可通过 GitHub Issues 提交；涉及受限数据或个人信息的内容请勿公开附传。

---

状态快照：2026-11-28。后续进度以当前 main、实验记录及实际验收结果为准。
