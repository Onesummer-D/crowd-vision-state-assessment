# RQ3 模型制品登记（源权重 / ONNX / RKNN 完整 SHA-256）

日期：2026-11-26｜分支：`rq3/rknn-conversion-validation`
机器值：`code/outputs/exp_rq3_rknn/artifact_sha256.json`（脚本重算入口见
`scripts/rq3_rknn_convert.py --manifest` 与 `rq3_ref_compare32.py`）。
管理规则（复审指令四）：**Git 只保留源码、配置、报告、校验值与登记**；
模型本体（.pt/.onnx/.rknn）走授权制品存储，不入干净交付分支；失败模型
明确标记不可部署。

## 制品状态总表

| 制品 | 用途 | 状态 | 说明 |
|---|---|---|---|
| E4-a 1280 FP16（onnx/rknn） | **部署首选** | ✅ 获准上板验证 | 32 张三端对照转换一致性强（见三端对照记录第七节、8.1）；板端实测通过后转"可部署" |
| E4-a 640 FP16（onnx/rknn） | 轻量备选 | ✅ 获准上板验证（备选） | 转换一致性 PASS；密集人群精度保留未证明；同上板验证流程 |
| E0 1280 FP16（onnx/rknn） | 失败回退 | ✅ 获准上板验证（回退） | 候选登记回退机制触发时启用；同上板验证流程 |
| B0 1280 FP16（onnx/rknn） | 对照基线通道 | ✅ 仅对照 | 80 类输出头，板端需 person 通道筛选 |
| E1 1280（pt/onnx） | 历史对照 | ⛔ 不部署 | 存档 |
| E4-a 960 FP16（onnx/rknn） | 输入尺寸对照 | ⚠️ 不推荐 | NMS 边界个案 FAIL（历史 0.45 口径），保留对照不重跑 |
| E4-a 1280 INT8（rknn） | 量化探索 | ❌ **不可部署** | 8/8 图检出消失；分数通道 per-tensor 量化湮灭（诊断证据 `outputs/exp_rq3_rknn/E4a_int8_quant_diagnostics.json`）；禁止部署入口自动选用 |

> 状态口径（2026-11-27 最终收尾整改四.3）："获准上板验证"= 模拟器链路
> 证据齐备、允许上实板做精度/时延/功耗验证，**不等于**已证实板端可部署；
> 唯一例外 INT8 保持"不可部署"。部署入口模型加载执行白名单 + SHA-256 核验
> （`WEIGHT_WHITELIST`，见 `scripts/rq3_video_eval.py` 与报告指纹绑定），
> INT8/960 不在白名单、禁止自动加载。

## SHA-256 全链条

### E4-a（首选，1280 FP16）

- 源权重 `outputs/exp_e4a_formal_yolov8n_sgd_b8_mix/weights/best.pt`
  （6,353,002 B）`5340c3a92709417aee548d0d683fe054c9cd091efebe765e9e64f6813f2075af`
- ONNX `outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx`（12,770,023 B）
  `365b6ac62412b2532cadf75909c6e1711f73e4ac2941b3029e0631e9f7e7804f`
- RKNN `outputs/exp_rq3_rknn/E4a_fp16.rknn`（9,926,200 B）
  `826e818fa2bbf39dab5ca5fbb108a2edcd90479df90add6f41bfa5d47e2a93ed`

### E4-a 640 FP16（轻量备选）

- ONNX `outputs/exp_rq3_rknn_pc/e4a_best_640.onnx`（12,265,750 B）
  `7765454f170636349791eefc38ae4d35e37f8ff4d45b5de3f39f32d464898b1f`
- RKNN `outputs/exp_rq3_rknn/E4a_640_fp16.rknn`（7,905,525 B）
  `08b5fdb8f52f09c00cebbf7c736cf5caae72d1130099cd9427682ae261c3fb10`

### E0（回退，1280 FP16）

- 源权重 `outputs/exp_e0_formal_yolov8n_sgd_b8/weights/best.pt`（6,353,002 B）
  `1d7b94f91880af42db74cd2bab114541951fdb260aaf0ade30a2b3864ab2a6a9`
- ONNX `outputs/exp_rq3_rknn_pc/e0_best_1280.onnx`（12,770,036 B）
  `5614a6e69a4ae770dd8775b59953f159e85a37d34a2c2cc6615b948d0c8a46e7`
- RKNN `outputs/exp_rq3_rknn/E0_fp16.rknn`（9,926,200 B）
  `027cbd2c00052cb7c49f113663e8ee21cec74998f59e03b93ac8ae44e07b6ad3`

### B0（对照基线，1280 FP16）

- 源权重 `weights/yolov8n.pt`（6,549,796 B）
  `f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36`
- ONNX `outputs/exp_rq3_rknn_pc/b0_1280.onnx`（13,355,377 B）
  `5b379f84e2d402317f79e0e9bacf36395b1f1a436dbadb098a3d03af6c18d96a`
- RKNN `outputs/exp_rq3_rknn/B0_fp16.rknn`（10,234,617 B）
  `4ddcba499b83b9ffe2fe2fccee2c77931219d6c9bb68e1756272e3af5418de2d`

### E4-a 960 FP16（对照，不推荐）

- ONNX `outputs/exp_rq3_rknn_pc/e4a_best_960.onnx`（12,475,789 B）
  `b7783ce45ad3a6516aa3fc36e8d17c666339a46bd96c2ed0ede142e2f85ff7fe`
- RKNN `outputs/exp_rq3_rknn/E4a_960_fp16.rknn`（8,612,854 B）
  `a536cfb5792652ebba72d9f0725cb9cf269aca4cd58537643a04abcb3592cc43`

### E4-a 1280 INT8（❌ 不可部署）

- ONNX 同源 `e4a_best_1280.onnx`（SHA 同上）
- RKNN `outputs/exp_rq3_rknn/E4a_int8.rknn`（6,236,370 B）
  `a2b1f4bb32382883ea201537d7a7504ed88c3b4406ccfb4106e68b6330215284`

### E1（历史对照，不部署）

- 源权重 `outputs/exp_e1_formal_yolov8n_sgd_b8_lowlight/weights/best.pt`
  （6,353,002 B）`057f310e1388ac2ada44c9898adddfc30a2d32c5933c93d082306ef74922ebb1`
- ONNX `outputs/exp_rq3_rknn_pc/e1_best_1280.onnx`（12,770,036 B）
  `db032f60d50745b6f67c57931a594a7a3d45a1637e25a5fad5862983c40b9ecf`

## 转换参数与工具链

- ONNX 导出：opset 17 + simplify，1280 letterbox（fill 114），单类输出头
  （E4-a/E0/E1）/ 80 类（B0）；导出报告 `*_onnx_export_report.json`
- RKNN 转换：rknn-toolkit2 **2.3.2**（WSL2 Ubuntu micromamba `rknn232`，
  Python 3.12；2.5.0 因上游 bug #581 否决），target rk3588，
  `do_quantization=False`（FP16）
- INT8：per-tensor 激活量化，10 轮量化 174 ops，校准清单
  `calibration_train200.txt`（seed=42，200 张全部训练来源图像）
- PC 侧训练/推理 venv：Windows `.venv`，torch 2.11.0+cu128，
  ultralytics **8.4.150**，onnxruntime 1.30.0
- 板端运行时（待实板核验）：RKNPU2 / rknn-toolkit2 2.3.2 对应 librknnrt
