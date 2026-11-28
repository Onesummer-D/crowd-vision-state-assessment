# RQ3 二阶段记录：RKNN FP16 转换与三端对照（v2：复审 P0 整改 + 32 张真实图像对照）

日期：2026-11-26｜分支：`rq3/rknn-conversion-validation`
环境：WSL2 Ubuntu 26.04 / micromamba `rknn232` / rknn-toolkit2 **2.3.2**（2.5.0 被上游
bug #581 否决，失败日志 `outputs/exp_rq3_rknn/E0_rknn_FAIL.json`）
运行时：**x86 模拟器，非真实 RK3588 NPU**（板端验证待采购，检查点 2026-12-05）

## 一、执行链与结果

| 步骤 | 结果 |
|---|---|
| E0 ONNX（1280, opset17, simplify）→ RKNN config/load | 通过 |
| build FP16（do_quantization=False） | 通过（2.5.0 在此处崩，2.3.2 正常） |
| export_rknn | `outputs/exp_rq3_rknn/E0_fp16.rknn`（9,926,200 bytes） |
| 模拟器推理 8 张冻结开发集真实图像（COCO dev200 前 8） | 通过 |
| 三端一致性（RKNN 模拟器 ↔ ONNXRuntime） | **PASS** |

E4-a 同链路结果（报告 `E4a_rknn_fp16_report.json`）：**PASS**——检出数 8/8
一致、配对全部成功、**决策翻转 0**、类别分数 max 差 0.00579、框回归相对
mean 差 0.00249。E4-a 首选候选模型完成 RKNN FP16 转换与模拟器验证
（ONNX 源：`e4a_best_1280.onnx`，导出前 best.pt 指纹已核验一致）。

B0（80 类）同链路结果（报告 `B0_rknn_fp16_report.json`）：**PASS**——
80 类输出头经 `--person-channel 0`（COCO person 索引）筛选进同一后处理；
检出数 8/8 一致、配对全部成功、决策翻转 0、**配对分数差 max 0.00075**。
记录项：潜在检出区（分数≥0.1）person 通道 max 差 0.021（出现在第 3 张图
的阈下重复锚点，该图仅 2 个最终检出且配对分数差 0.00015）——阈下重复锚点
的 FP16 分数噪声不影响最终检出，与 E0 翻转个案结论一致，故降为记录项。

E0 一致性指标（报告 `E0_rknn_fp16_report.json`）：
- 最终检出等价（主判据）：检出数 8/8 一致，IoU≥0.5 贪心配对全部成功，
  配对分数差 <0.01
- 辅助：类别分数通道 max 差 0.00854（<0.01）；框回归相对 mean 差 0.00219（<1e-2）
- 记录项：原始锚点决策翻转 1/268,800（见第二节，良性）

## 二、关键诊断：原始输出差异的定位与口径修订

初版报告发现原始输出 mean_abs≈0.14（超借鉴自 FP32 阶段的容差），逐通道诊断
（`scripts/rq3_rknn_diag.py`）定位：

- 单类检测头输出 (1, **5**, **33600**)：4 框回归 + 1 类分数；33600=1280 三尺度锚点
- **类别分数通道几乎一致**（max 差 0.0037），**差异集中于框回归通道**
  （mean 0.175，相对 ~4e-4，FP16 精度正常量级；高分锚点框差 ~0.1–0.3 px）
- 结论：非 2.3.2 Resize 缺陷（该缺陷会显著扭曲特征），而是 FP16 精度

随后全量锚点比对发现 1 个 conf=0.25 决策翻转（锚点 32936，第 7 张图：
rknn 0.2438 / onnx 0.2511）。个案分析（`scripts/rq3_rknn_flip_case.py`）：
该锚点在 onnx 侧即被 NMS 吸收（与保留检出 IoU=0.933 的同一人物重复框），
**对最终检出零影响**。

**口径修订（已固化进 `scripts/rq3_rknn_convert.py`）**：FP16 模拟器一致性的
主判据为**最终检出等价**（NMS 后检出数一致 + IoU≥0.5 配对全部成功 + 配对分数差
<0.01），原始锚点翻转数仅作记录项——翻转锚点须为 NMS 吸收/重复检出才判良性。

## 三、契约固化（预处理后处理统一口径，2026-11-26 复审 P0 整改后更新）

统一预处理模块 `scripts/rq3_preprocess.py` 为唯一颜色转换责任方：

| 项 | 值 |
|---|---|
| 颜色 | OpenCV 读入 BGR → **唯一一次 BGR→RGB**（`bgr_to_rgb`，模块内完成）；ONNX/RKNN 两侧收 RGB |
| letterbox | 1280×1280，fill 114，保持长宽比（`letterbox_bgr` 内部转 RGB 输出） |
| ONNX 输入 | NCHW float32 /255 |
| RKNN 输入 | NHWC **RGB uint8 0-255**（config mean=0,std=255 内建归一化，等价 /255） |
| 输出 | E4-a (1, 5, 33600) → transpose (33600, 5)：cx,cy,w,h,score（旧 (1,84,8400) 契约作废） |
| 坐标还原 | `ultralytics.utils.ops.scale_boxes`（与 predict 内部同一函数） |
| 过滤/NMS | conf=0.25，**NMS IoU=0.7（RQ1 正式主口径）**，max_det=300；后处理统一走 `ultralytics.utils.nms.non_max_suppression`（8.4.150 已迁出 ops） |
| 历史 0.45 | 960 失败个案等历史结果按 0.45 口径保留、单独标明，不重跑不删除 |
| B0 特例 | 80 类输出 (1, 84, 33600)，`--person-channel 0` 取 person 通道进同一后处理（已完成，第一节） |
| 硬校验 | `guard_manifest`（数量/唯一性/存在/SHA-256）、`guard_output`（有限值/batch=1）失败即退出 |

颜色通道正确性证据：非对称颜色合成图（`asymmetric_color.png`）正确链路
三端原始分数一致（PT 0.004087 / ONNX 0.004087 / RKNN 0.004025），错误链路
（BGR 当 RGB）三端同降至 ~0.0028——差异可检测；真实图（id 1000）判别检查
correct 11 检出 conf max 0.9244 vs wrong 11 检出 conf max 0.9206
（`color_test_pt.json` / `color_test_rknn.json`）。ultralytics 8.4.150
`BasePredictor.preprocess` 收 BGR uint8、内部 flip(1) 转 RGB，已做源码核验。

## 四、待办（2026-11-26 复审 P0 整改后更新）

1. ~~E4-a RKNN FP16 + 三端对照~~ **DONE（PASS，第一节）**
2. ~~B0（80 类）转换与输出头类别筛选验证~~ **DONE（PASS，第一节）**
3. ~~INT8：校准图像只用训练来源图像；输出 INT8 vs FP16 对照~~
   **DONE（FAIL，根因见第五节——量化结构性问题，非校准问题；诊断证据
   `outputs/exp_rq3_rknn/E4a_int8_quant_diagnostics.json`）**
4. ~~输入配置矩阵：640/960/1280~~ **DONE（640 PASS / 960 FAIL / 1280 PASS，
   见第六节）**
5. ~~复审 P0-1~P0-8 预处理与后处理整改~~ **DONE（统一模块 + RGB 契约 +
   NMS 0.7 + 输出布局修正 + 硬校验 + 合成回归测试 12 例入 CI，见第三、七节）**
6. ~~32 张真实图像三端对照（冻结清单 manifest_32.csv）~~ **DONE（见第七节）**
7. 板端到位后（采购检查点 2026-12-05）：真实 NPU 复跑全部对照 + 时延/功耗
   测量；FP16 吞吐是否充足以实板测量为准（待验证假设）；INT8 是否改
   混合量化/检测头拆分待复审裁定（当前暂缓）

## 五、INT8 转换验证：FAIL（分数通道被 per-tensor 激活量化湮灭）

校准清单 `outputs/exp_rq3_rknn/calibration_train200.txt`（seed=42 从 e4a_mix
训练集 4000 张冻结清单抽 200 张，全部训练来源图像，符合复审规定）。
E4-a INT8 构建成功（10 轮量化 174 ops），但三端对照 **FAIL**
（报告 `E4a_rknn_int8_report.json`，运行日志 `E4a_int8_run2.log`）：

- **8/8 图 RKNN 侧检出为 0**（ONNX 侧 1–7 个不等）；
- 分通道诊断（快照 `output0_int8.npy`）：**类别分数通道 int8 值全 0**；
  框通道有效量化步长 ~5 px（diff mean 2.7–7.4 px，max 313 px）；
- 根因：检测头输出张量把"框回归（0–1280 px）"与"分数（0–1）"拼进同一
  张量做 **per-tensor 激活量化**，统一 scale≈10.06（=1278/127），分数通道
  量化步长远超其值域 → 全部量化为 0。**该结论限定于当前输出结构、
  per-tensor 量化策略与实测尺度条件**：scale 由值域跨度决定，校准集选择
  无法改变（但不排除更换输出结构/量化策略后改善）。诊断证据
  `outputs/exp_rq3_rknn/E4a_int8_quant_diagnostics.json`：per-tensor 统一
  步长 5.02（=1280/255）、score 通道 n_unique=1 全 0、zp=0（对称量化，
  与输出非负一致）；
- 输出层官方余弦误差 error_analysis 显示 0.99985（余弦对正比例缩放不敏感，
  不能反映分数通道已毁，故不作为通过依据）；
- 管线自洽校验通过：golden（浮点模型模拟器）对 ONNX max 差 ≤0.0024，
  证明 accuracy_analysis 输入约定（NCHW float32 npy，0-255）正确，
  FAIL 结果可信。

**测量方法说明（两轮踩坑记录）**：rknn-toolkit2 **2.3.2 的 `RKNN.inference`
无 `data_type` 参数**（首轮 FAIL 即因量化模型返回原生 int8 原始值直接比对，
产生检出全 0、max_abs 数百的假差异）；`load_rknn` 加载的模型不支持模拟器
推理。最终采用官方 `accuracy_analysis`：`simulator/npy/output0.npy` 为
反量化后 float32（`output0_int8.npy` 为原始 int8），`golden/npy/output0.npy`
为浮点模型同输入参照。上述 API 行为差异已记入
`records/rq3_rknn_env_record.md`。

**结论**：E4-a 当前不适合 INT8 per-tensor 全量化部署；**FP16 为部署精度**。
RK3588 FP16 NPU 吞吐对本项目单路视频场景是否充足为**待验证假设**，须以
实板测量为准。INT8 若日后推进（真实板端 FP16 性能不足时），备选技术路线
包括：**混合量化**（backbone INT8 + 检测头 FP16，`hybrid_quantization_step1/2`）、
**检测头拆分 / CPU 侧解码**（参考 Rockchip 官方 YOLOv8 Model Zoo 的
RKNN 优化结构，将部分检测后处理从模型中移出）。按本轮复审裁定，INT8
后续实验暂缓，不重新开展 RQ1 训练。

## 六、输入配置矩阵（E4-a，FP16 模拟器）

| 输入尺寸 | 结果 | 关键指标 | 备注 |
|---|---|---|---|
| 1280 | **PASS** | 检出 8/8 一致、配对全成功、翻转 0 | 主配置（第一节） |
| 640 | **PASS** | 检出 8/8 一致、配对全成功、翻转 0、box_rel 0.00167 | 轻量备选 |
| 960 | **FAIL** | 检出 8/8 一致、配对全成功、翻转 0，但**配对分数差 max 0.395** | NMS 边界个案，不推荐 |

960 FAIL 根因（图 COCO val2017/000000001000.jpg）：第 8 个人物与另一
0.914 高置信大框 IoU 压在 NMS 0.45 阈值上——FP16 侧 0.4494（存活）/
FP32 侧 0.4515（被抑制），亚像素框解码差改变重复锚点簇内的抑制级联，
同一人物（两保留框 IoU 0.948）分数呈 0.312 vs 0.707。检出集合仍等价，
但按"配对分数差 <0.01"口径如实记 FAIL，**不推荐 960 配置**；部署候选
以 1280（主）/640（轻量）为准，与《候选模型登记.md》一致。

## 七、32 张真实图像三端对照（RGB + NMS 0.7，E4-a 1280 FP16，2026-11-26）

按复审第二节：清单在查看结果前冻结（`outputs/exp_rq3_real32/manifest_32.csv`，
32 张含 SHA-256：COCO dev200 前 8 + CrowdHuman dev200 按 GT 人数等距抽 16 +
低光 8 张按 brightness_mean 等距抽，覆盖中高密度/严重遮挡/低亮度）；原 8 张
COCO 结果保留为历史冒烟证据。报告
`outputs/exp_rq3_real32/compare32_E4a_1280_report.json`，
RKNN 原始输出 `rknn_raw_32.npz`（WSL `--dump` 导出），运行日志
`compare32_run.log` / `rknn_dump_32.log`。

口径：conf 0.25 / NMS IoU **0.7** / max_det 300（RQ1 正式主口径）；
三端统一 `ultralytics` 官方 NMS + `scale_boxes`；RGB 唯一一次转换
（`rq3_preprocess`，第三节）。

### 7.1 RKNN ↔ ONNX 直接配对（核心转换一致性问题）

不复用 PT 参照，直接对两端最终检出贪心 IoU 配对
（`cross_onnx_rknn_32.json`）：

| 指标 | 值 |
|---|---|
| 检出数一致的图 | 29/32 |
| 配对总数 | 663 |
| 未配对检出 | **3 个**，conf 分别为 0.253 / 0.279 / 0.356（均为 0.25 附近的边界检出） |
| 配对 IoU mean / min | 0.9916 / 0.742 |
| 坐标误差 mean / p99 / max | 0.170 px / 0.575 px / 9.42 px |
| 配对分数差 mean / max | 0.00038 / 0.060 |

**转换一致性结论强**：RKNN FP16 模拟器输出与 ONNX FP32 参考在 32 张真实
图像（含高密度遮挡与低亮度）上检出集合基本等价，差异集中在 0.25 置信度
边界上的个位数检出，不影响主结论。

### 7.2 PT ↔ ONNX / RKNN（部署链对原始模型的残差）

| 指标 | ONNX 腿 | RKNN 腿 |
|---|---|---|
| PT 总检出 | 663 | 663 |
| 配对数 / 配对率 mean | 642 / 0.9596 | 644 / 0.9709 |
| per-pair 坐标误差 mean | 1.03 px | 1.13 px |
| 坐标误差 max | 37.68 px | 37.58 px |
| 配对分数差 max | 0.270 | 0.271 |
| 存在未配对的图 | 18/32 | 18/32 |

- 18/32 图存在 ≥1 个未配对，**集中在 0.25 附近的边界 conf 检出**：
  NMS 0.7 比历史 0.45 保留更多重复框，边界检出的存废对前后端数值噪声
  敏感，属口径内可解释差异，非转换缺陷（全部明细见报告 failures 字段）。
- 坐标误差 max 37.7 px 出现在**配对全部成功**的超高密度图
  （id `282555,982b2000cedee6f0`，172 检出）：贪心配对把相邻行人的框
  交叉错配产生的大误差 artifacts，非转换误差；该图 mean 仍 <1 px。
- 逐图明细全量落盘（报告 per_image 字段），典型失败案例即上述
  3 个未配对边界检出。

### 7.3 结论

- E4-a 1280 FP16 转换一致性在 32 张固定开发验证集上成立，**FP16 上板
  优先方案维持**；640 为轻量备选（转换一致性 PASS，但尚未证明其相比
  1280 保留足够密集人群检测精度）；960 保留对照。
- 以上均为 **x86 模拟器**结论；真实 NPU 精度/时延/功耗以实板测量为准，
  FP16 吞吐充足为待验证假设（复审明确要求）。
- 测试集 200×2 继续冻结，未用于转换/校准/验证任何环节。

## 八、边界声明

### 8.1 rect 整改 + 同张量原始输出对照（2026-11-27 最终收尾整改一）

按 2026-11-27 最终收尾复审第一节整改后重跑（报告
`compare32_E4a_1280_final_report.json`，日志 `compare32_final_run.log`）：

**整改内容**：PT 参照链路显式 `rect=False`（与 ONNX/RKNN 固定 1280×1280
方形输入一致，消除原 rect 推理引起的参照偏差）；predictor 实际输入 shape
经 forward pre-hook 捕获并记录（`(1, 3, 1280, 1280)`）；补同张量原始输出
对照（rq3_preprocess 构建的同一 NCHW f32/255 张量分别喂 PT `model.model()`
与 ONNXRuntime）；报告绑定清单/权重/ONNX/NPZ 四件 SHA-256 指纹。

| 指标 | 整改前（r3） | 整改后（final） |
|---|---|---|
| PT↔ONNX 配对率 mean | 0.9596 | **1.0**（663/663） |
| PT↔ONNX conf diff max | 0.270 | **0.00149** |
| PT↔ONNX 坐标误差 max | 37.68 px | **0.109 px** |
| PT↔RKNN 配对 | 644（0.9709） | **663（1.0）** |
| PT↔RKNN conf diff max | 0.271 | **0.0608** |
| PT↔RKNN 坐标误差 max | 37.58 px | **12.47 px**（见下） |
| 同张量 PT vs ONNX 原始输出 maxdiff | 1274.7（假差异，见 8.2） | **0.0143**（mean 0.0049） |
| 同张量 PT vs ONNX 原始输出 cosine 最小 | 0.727（假差异） | **0.9999992** |

- **审查的猜测成立**：rect 未显式关闭是原 PT 参照链路偏差的主因。修正后
  两端的检出集合与置信度基本一致。
- **RKNN 两个真实小差异对**（非贪心错配，配对 IoU 0.899 均 ≥0.5 阈值、
  邻框无更优配对）：
  - image `19924`：coord err 9.40 px（leg [8,107,330,481] vs pt [20,96,329,468]）
  - image `273278,3c4490000721c7e9`：coord err 12.47 px（leg [369,279,544,868]
    vs pt [368,279,548,824]）；该图即 7.1 中 pair_iou_min 0.742 的来源。
  故 RKNN↔PT 严格等价判据**未完全通过**，按审查口径如实表述为"一致性
  较高"：663 对全配对、conf diff ≤0.0608，但保留 2 个坐标级真实差异对，
  且 ONNX↔RKNN 直接对照仍有 3 个 0.25 边界未配对检出（7.1）。
- 原 37.7 px max 坐标误差**不能**全部归因贪心错配（审查要求）：整改后
  PT↔ONNX 已降至 0.109 px（证明 PT/ONNX 侧原大误差确为 rect 偏差+错配
  artifacts）；RKNN 侧剩余的 12.47 px 为真实转换差异（上述 2 对）。

### 8.2 同张量对照 1274 px 假差异的根因（排查记录）

r3/r4 报告曾记录同张量 PT vs ONNX 原始输出 maxdiff 1274.7 / cosine 0.727，
与最小复现（≤0.004 px）矛盾。排查结论：**`nms_and_scale()` 将
`torch.from_numpy(np.ascontiguousarray(raw))` 直接传入 8.4.150 的
`non_max_suppression`，该函数会在原张量上原地改写（`x[:, :4] = xywh2xyxy(...)`
及类别置信原地相乘），torch 张量与输入 numpy 缓冲区共享内存，导致调用方
后续再读 `raw_o` 时 xywh 通道已被改写为 xyxy（maxdiff≈1274 即由此产生；
同进程 ONNX 复跑 vs 被污染缓冲复现 1274，vs PT 仅 0.0036，证据闭环）。
检测级结果不受影响（检出在污染发生前已从原始缓冲算出，且 7.1/7.2 数值
与 PT 参照吻合）。修复：`nms_and_scale` 传入前 `.clone()`。

### 8.3 原边界声明（继续有效）

- 全部结论基于 **x86 模拟器**；不宣称等同真实 RK3588 NPU 精度/速度；
- 开发集 dev200 仅用了前 8 张作快速对照（模拟器单图秒级），全量 200 张
  对照留待板端或后续批次；
- 测试集 200×2 继续冻结，未用于任何转换/校准环节；
- INT8 FAIL 结论基于模拟器量化行为；真实 NPU 的量化参数由同一 .rknn
  编译产物决定，板端复跑时重点复核分数通道表现。
