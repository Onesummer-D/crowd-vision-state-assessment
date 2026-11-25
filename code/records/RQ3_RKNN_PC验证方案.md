# RQ3 RKNN 上板前 PC 验证方案

状态：APPROVED（第五轮最终复审）｜分支：`rq3/rknn-pc-validation`｜日期：2026-11-25

## 一、目标与边界

在不依赖 RK3588 实板（尚未采购）的前提下，完成上板前全部可在 PC 侧完成的验证：

1. ONNX 导出检查与输入输出契约固化；
2. RKNN-Toolkit2 转换（PC 侧，toolkit 支持 Windows/Linux x64）；
3. RKNN 模拟器（x86 模拟 NPU）推理验证；
4. 三端一致性：PyTorch ↔ ONNXRuntime ↔ RKNN 模拟器。

**不在本阶段**：实板部署、真实 NPU 时延/功耗测量（待板卡采购后另立阶段）。

## 二、工具链与版本约束

| 组件 | 版本 | 说明 |
|---|---|---|
| PyTorch / ultralytics | 与训练环境一致（venv 锁定） | 导出与一致性基准 |
| ONNX / ONNXRuntime | venv 已装 | PC 侧数值基准 |
| RKNN-Toolkit2 | 2.x（官方 pip，需 Python 3.8–3.11） | 本 venv 为 3.12，**须单独建 venv**，勿污染训练环境 |
| RKNN-Toolkit2 Lite | 板端运行时（后续阶段） | 本阶段不用 |

## 三、输入输出契约（以脚本实测为准）

- 导出规格：`imgsz=1280`，opset 17，`simplify=True`，静态 shape（`dynamic=False`）；
- 契约字段固化在 `outputs/exp_rq3_rknn_pc/rq3_onnx_baseline_report.json`：
  输入名/shape/dtype、输出名/shape、opset、节点数、文件 SHA-256；
- 九月遗留 `weights/yolov8n.onnx` 实测为 **1280 输入、opset 12**（与本阶段导出
  同尺寸但 opset 更低），仅作历史参照，**不作为上板输入**；
  上板统一以 E0/E1 导出的 1280 静态 ONNX（opset 17）为源；
- 一致性容差：mean_abs < 1e-4 且（max_abs < 1e-2 或 max_rel < 1e-3）——
  原始检测头输出含无界回归通道，float32 跨框架累积差异随幅值缩放，
  纯绝对阈值会误判（实测 mean≈2e-5、max_abs≈2e-3，E0/E1 均通过）。

## 四、执行步骤

1. ✅ `scripts/rq3_onnx_consistency.py`：E0/E1 确定性导出 + PyTorch↔ONNXRuntime
   数值一致性（固定种子 [0,1) 输入，mean<1e-4 且 max 绝对/相对双容差，理由见上）；
2. ⬜ 建隔离 venv（Python 3.10）安装 RKNN-Toolkit2，转换 E0 best ONNX → RKNN
   （`rknn.config(mean_values/std_values, target_platform='rk3588')`，
   `rknn.build(do_quantization=True/False 各一份)`）；
3. ⬜ RKNN 模拟器推理：同一固定种子输入，比较 RKNN 输出 vs ONNXRuntime 输出
   （量化版本允许容差放大，FP16 版本沿用 1e-3 量级，具体阈值转换时记录）；
4. ⬜ 对 dev200 抽 32 张跑检测链（模拟器），与 PyTorch 侧预测做 mAP50 级一致性抽查；
5. ⬜ 输出三端一致性报告 + 转换配置存档（rknn.config 参数、量化数据集说明）。

## 五、验收标准

- 三端一致性报告 PASS（数值容差内）；
- 契约文件入 `records/rq1_evidence/` 存档；
- 转换脚本与配置入库（不放权重本体）；
- 阻塞项（如实板时延）明确列入下一阶段计划。

## 六、风险

- RKNN-Toolkit2 对 YOLOv8 解码层支持：必要时按官方 yolov8 示例接入
  后处理（RKNN 仅导出到特征图，解码在 CPU 侧做，属预期内）；
- 量化精度损失：以 dev200 抽查兜底，超容差则回退 FP16 版本上板。
