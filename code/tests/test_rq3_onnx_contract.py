# -*- coding: utf-8 -*-
"""RQ3 ONNX 契约合成测试（E4-a/RQ3 复审 三.3）。

核验点（合成，无需权重/GPU）：
- 合法小图通过 ONNX checker 且 describe_onnx 契约字段齐备；
- describe_onnx 对缺失文件硬失败；
- guard_outputs：shape 不一致 / NaN / Inf 一律 SystemExit；
- guard_outputs：合法同 shape 有限输出放行。

运行：.venv/Scripts/python.exe tests/test_rq3_onnx_contract.py
（CI aug-tests job 已装 onnx）
"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from rq3_onnx_consistency import describe_onnx, guard_outputs  # noqa: E402


def _make_tiny_onnx(path):
    import onnx
    from onnx import helper, TensorProto
    node = helper.make_node("Relu", ["x"], ["y"])
    graph = helper.make_graph(
        [node], "g",
        [helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 3, 8, 8])],
        [helper.make_tensor_value_info("y", TensorProto.FLOAT, [1, 3, 8, 8])])
    m = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 8
    onnx.checker.check_model(m)
    onnx.save(m, str(path))
    return path


class TestDescribeOnnx(unittest.TestCase):
    def test_contract_fields(self):
        with tempfile.TemporaryDirectory() as td:
            p = _make_tiny_onnx(Path(td) / "tiny.onnx")
            d = describe_onnx(p)
        for k in ("ir_version", "opset", "inputs", "outputs",
                  "n_nodes", "file_sha256"):
            self.assertIn(k, d)
        self.assertEqual(d["inputs"][0]["name"], "x")
        self.assertEqual(d["inputs"][0]["shape"], [1, 3, 8, 8])
        self.assertEqual(d["outputs"][0]["name"], "y")
        self.assertEqual(len(d["file_sha256"]), 64)

    def test_missing_file_hard_fail(self):
        with self.assertRaises(Exception):
            describe_onnx(Path("/nonexistent/none.onnx"))


class TestGuardOutputs(unittest.TestCase):
    def test_shape_mismatch_rejected(self):
        a = np.zeros((1, 5, 10), dtype=np.float32)
        b = np.zeros((1, 5, 11), dtype=np.float32)
        with self.assertRaises(SystemExit):
            guard_outputs(a, b)

    def test_nan_rejected(self):
        a = np.zeros((1, 5), dtype=np.float32)
        b = a.copy()
        b[0, 0] = np.nan
        with self.assertRaises(SystemExit):
            guard_outputs(a, b)

    def test_inf_rejected(self):
        a = np.zeros((1, 5), dtype=np.float32)
        b = a.copy()
        b[0, 1] = np.inf
        with self.assertRaises(SystemExit):
            guard_outputs(a, b)

    def test_valid_passes(self):
        a = np.random.default_rng(0).random((1, 5, 10)).astype(np.float32)
        guard_outputs(a, a.copy())  # 不抛即通过


if __name__ == "__main__":
    unittest.main(verbosity=2)
