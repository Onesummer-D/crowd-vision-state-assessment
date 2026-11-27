# RQ3 二阶段环境勘察记录（WSL2 / RKNN-Toolkit2）

日期：2026-11-26｜分支：`rq3/rknn-conversion-validation`（自 main `2580084b`）

## 一、勘察结论

| 项 | 结论 |
|---|---|
| WSL2 | **可用**：预装 Ubuntu 26.04.1 LTS（x86_64，WSL2），此前处于 Stopped 状态 |
| WSL 网络 | **可用**：pypi.org / github.com 均 200（仅有 localhost 代理提示警告，不影响） |
| 系统 Python | 3.14.4（apt 仅有 3.14）——**不满足** RKNN-Toolkit2 兼容范围 |
| RKNN-Toolkit2 兼容版本（PyPI 实查） | 2.5.0（最新），manylinux x86_64 wheel 覆盖 cp36–cp312 → **需 Python ≤3.12** |
| 方案 | micromamba（2.10.0，单二进制解包，apt 无 bzip2 时用 Python tarfile 解包）建隔离 env `rknn`，Python 3.12 + rknn-toolkit2==2.5.0 |

## 二、环境配置（可复现，2026-11-26 实测通过）

最终采用 **rknn-toolkit2==2.3.2**（环境名 `rknn232`；2.5.0 被上游 bug 否决，见第三节）：

```bash
# WSL Ubuntu 内
curl -sL https://micro.mamba.pm/api/micromamba/linux-64/latest -o /tmp/mm.tar.bz2
python3 -c "import tarfile; tarfile.open('/tmp/mm.tar.bz2','r:bz2').extract('bin/micromamba','/tmp/mmext',filter='data')"
cp /tmp/mmext/bin/micromamba ~/bin/micromamba && chmod +x ~/bin/micromamba
export MAMBA_ROOT_PREFIX=~/micromamba
~/bin/micromamba create -y -n rknn232 -c conda-forge python=3.12
# 关键 1：torch 依赖（>=1.13.1,<=2.2.0）先装 CPU 版，避免 pip 拉取 2.5 GB+ CUDA 包
~/bin/micromamba run -n rknn232 python -m pip install \
    --index-url https://download.pytorch.org/whl/cpu 'torch==2.2.0'
# 关键 2：/tmp 为 3.9G tmpfs 内存盘，大 wheel 解包必须换到磁盘
export TMPDIR=~/tmp && mkdir -p ~/tmp
# 关键 3：默认镜像源查不到 rknn-toolkit2（返回 versions: none），须指定官方源
# 关键 4：setuptools>=81 已移除 pkg_resources、onnx>=1.17 已移除 onnx.mapping
#        （rknn-toolkit2 2.3.2 两者都依赖），版本必须钉住
~/bin/micromamba run -n rknn232 python -m pip install \
    --index-url https://pypi.org/simple --no-cache-dir \
    rknn-toolkit2==2.3.2 'setuptools<81' 'onnx==1.16.1'
# 验证
~/bin/micromamba run -n rknn232 python -c 'from rknn.api import RKNN; print("ok")'
```

实测安装结果：rknn-toolkit2 2.3.2 + torch 2.2.0+cpu + numpy 1.26.4 + onnx 1.16.1 +
onnxruntime + opencv-python + setuptools 80.10.2，导入验证通过。

设计约束落实：

- **隔离**：rknn-toolkit2 只装在 WSL 内 micromamba env，Windows 训练 venv
  （Python 3.12 + torch/ultralytics）不装 rknn，满足"不污染训练环境"的既有约定；
- **版本实查**：2.5.0 为 PyPI 当前最新，wheel 明确支持 cp312，非凭记忆选版；
- Windows 侧机器无 WSL 时本方案不可行——本机已有 WSL2，无需启用替代路径。

## 三、已知边界

- **toolkit 版本选择（实测 + 上游依据）**：2.5.0 在 YOLOv8 导出图上触发
  `IndexError: _p_seperate_conv_rs_split`（build 阶段，与 simplify/config 无关），
  为上游已知 bug（airockchip/rknn-toolkit2#581，覆盖 rk3562–rk3588 全平台）；
  Ultralytics 官方 RKNN 导出同样钉住 `rknn-toolkit2>=2.3.2,<2.5`。
  **本项目采用 2.3.2**（WSL 环境 `rknn232`）；2.5.0 的失败日志已落盘
  `outputs/exp_rq3_rknn/E0_rknn_FAIL.json`。
- 2.3.2 上游另报告 Resize FP16 输出缺陷（2.5.0 修复）——本项目以三端一致性
  实测对照把关，若命中将在报告中明示。
- 模拟器（x86）与真实 RK3588 NPU **严格区分**：模拟器一致性与精度结果
  不能宣称等于板端结果；真实 NPU 验证待板卡采购到位（检查点 2026-12-05）；
- WSL 访问 Windows 盘经 /mnt/d（9P 协议），大图像批量推理较慢——一致性
  对照固定 8 张开发集图像，批量评价留待板端或原生 Linux；
- rknn-toolkit2 的 numpy/opencv 版本与训练 venv 可能不同，一致性对照以
  ONNXRuntime 为基准端，不受训练 venv 版本影响。

## 四、执行入口

`code/scripts/rq3_rknn_convert.py`（在 WSL 内对 /mnt/d 路径运行）：

```bash
cd /mnt/d/Onesummer_D/Learning/Competitons/DaChuang/code
~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_convert.py \
    --onnx outputs/exp_rq3_rknn_pc/e0_best_1280.onnx --model-name E0
```

顺序：E0 打通 → E4-a 导出 1280 ONNX（Windows venv 导出，指纹登记）
→ E4-a RKNN FP16 → 三端对照固化 → INT8（校准仅用训练来源图像）→
640/960/1280 输入配置矩阵。

## 五、API 行为实测补充（2026-11-26，INT8 两轮踩坑后补记）

以下均为 rknn-toolkit2 **2.3.2** 实测行为（WSL `rknn232` 环境）：

1. **`RKNN.inference` 无 `data_type` 参数**（签名仅
   `(inputs, data_format, inputs_pass_through, get_frame_id)`）。
   量化模型在模拟器上返回**原生 int8 原始值**（dtype float32 但值为 int8 档位），
   直接与 FP32 比对会产生检出全 0、max_abs 数百的假差异。
   首轮 INT8 FAIL（`E4a_rknn_int8_report.json` 初版）即此因，非真实量化劣化。
2. **`load_rknn` 加载的模型不支持模拟器推理**（报错要求 set target），
   模拟器对照必须在同进程内 `load_xxx` + `build` 后直接跑。
3. **INT8 反量化的正确路径是官方 `accuracy_analysis`**：
   - 输入为图像/npy 路径列表；**npy 必须是 NCHW float32**（报错信息明示
     expect 'nchw' like (1,3,H,W)），值域 0-255（config mean/std 归一化
     由工具链按契约施加，与 inference 喂 uint8 NHWC 等价）；
   - `simulator/npy/output0.npy` = 量化模型逐层运行结果，**已反量化回 float32**
     （`output0_int8.npy` 为原始 int8 档位值，`output0-rs.npy` 为中间 reshape
     形态，勿用）；`golden/npy/output0.npy` = 浮点模型同输入结果；
   - 多样本命名不确定，**每张图单独调用一次**（独立 output_dir）最稳；
   - 快照 I/O 落 /mnt/d（9P）很慢，output_dir 放 WSL 原生盘（~/tmp）可加速
     数倍；~/tmp 随 WSL 空闲回收，关键指标须即时落盘项目目录。
4. **per-tensor 激活量化的结构性风险**：检测头把框回归（0–imgsz）与分数
   （0–1）拼进同一张量时，统一 scale≈imgsz/127，分数通道量化步长远超值域
   → int8 全 0、检出全灭（E4-a INT8 实测证实，见三端对照记录第五节）。
   **该结论限定于当前输出结构、per-tensor 策略与实测尺度条件**：此条件下
   问题与校准集选择无关（scale 由值域跨度决定），但不排除更换输出结构/
   量化策略后改善；余弦误差（0.99985）对正比例不敏感，不能作通过依据。
   诊断证据：`outputs/exp_rq3_rknn/E4a_int8_quant_diagnostics.json`
   （per-tensor 步长 5.02、score 通道 n_unique=1 全 0、zp=0）。
