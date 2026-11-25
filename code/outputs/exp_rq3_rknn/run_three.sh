#!/bin/bash
# RQ3 三模型 FP16 三端对照终跑（WSL 内执行）
set -u
export MAMBA_ROOT_PREFIX=~/micromamba
export TMPDIR=~/tmp
cd /mnt/d/Onesummer_D/Learning/Competitons/DaChuang/code || exit 1

run_one() {
  local name="$1" onnx="$2"; shift 2
  echo "=== $name ==="
  ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_convert.py \
      --onnx "$onnx" --model-name "$name" "$@" \
      > "outputs/exp_rq3_rknn/${name}_final_run.log" 2>&1
  echo "$name exit=$?"
  grep -a 'consistency' "outputs/exp_rq3_rknn/${name}_final_run.log" | tail -1
}

run_one B0 outputs/exp_rq3_rknn_pc/b0_1280.onnx --person-channel 0
run_one E0 outputs/exp_rq3_rknn_pc/e0_best_1280.onnx
run_one E4a outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx
