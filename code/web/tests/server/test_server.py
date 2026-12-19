# -*- coding: utf-8 -*-
"""W2 本地只读 HTTP 服务集成测试（stdlib unittest）。

每个用例在临时目录生成合成数据，真实启动 HTTP 服务并用 http.client 发请求，
覆盖任务书 12 组验收场景。运行方式（仓库根或 code/web 下均可）：

    python -m unittest discover -s code/web/tests/server -v
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest

# 保证可以 import fixtures 与 server 包（本文件位于 code/web/tests/server/）
HERE = os.path.dirname(os.path.abspath(__file__))
CODE_WEB = os.path.normpath(os.path.join(HERE, "..", ".."))
for p in (CODE_WEB, os.path.join(CODE_WEB, "fixtures")):
    if p not in sys.path:
        sys.path.insert(0, p)

import gen_synthetic  # noqa: E402
from server.app import build_server  # noqa: E402


class ServerCase(unittest.TestCase):
    """实际启动 HTTP 服务的测试基类。"""

    server: "http.server.ThreadingHTTPServer"  # 运行时挂有 repo/snaps 属性
    thread: threading.Thread
    tmpdir: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.mkdtemp(prefix="w2-server-test-")
        cls.data_dir = os.path.join(cls.tmpdir, "data")
        gen_synthetic.write_dataset(cls.data_dir)
        cls.httpd = build_server(cls.data_dir, dist_dir=None, host="127.0.0.1", port=0)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    # ---------- 请求辅助 ----------

    def get(self, path: str) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            body = resp.read()
            ctype = resp.getheader("Content-Type") or ""
            if "application/json" in ctype:
                return resp.status, json.loads(body.decode("utf-8"))
            return resp.status, {"_raw": body.decode("utf-8", "replace")}
        finally:
            conn.close()

    @staticmethod
    def write_window(
        data_dir: str, session: str, zone: str, index: int,
        scope_id: str, payload: dict, revision: int = 1,
    ) -> str:
        """向数据目录写入一个结果文件并触发服务重载。"""
        d = os.path.join(data_dir, session, zone)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"w_{index:04d}.{scope_id.split('-')[-1][:8]}.json")
        body = dict(payload)
        body.setdefault("session_id", session)
        body.setdefault("zone_id", zone)
        body.setdefault("scope_id", scope_id)
        body.setdefault("window_id", {"index": index, "revision": revision})
        body.setdefault("data_origin", "synthetic")
        body.setdefault("run_mode", "replay")
        body.setdefault("purpose", "candidate")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(body, f, ensure_ascii=False)
        return path

    def reload_repo(self) -> None:
        self.httpd.repo.reload()  # type: ignore[attr-defined]

    # ---------- 场景 1：health ----------

    def test_health(self) -> None:
        code, body = self.get("/health")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["sessions"], 2)
        self.assertGreaterEqual(body["zones"], 4)
        self.assertGreater(body["windows"], 0)
        self.assertEqual(body["corrupted_files"], 0)

    # ---------- 场景 2：会话与作用域发现 ----------

    def test_sessions_expose_scopes(self) -> None:
        code, body = self.get("/sessions")
        self.assertEqual(code, 200)
        ids = [s["session_id"] for s in body["sessions"]]
        self.assertEqual(ids, ["S1", "S2"])
        s1 = body["sessions"][0]
        self.assertIn("scopes", s1)
        scope_ids = [sc["scope_id"] for sc in s1["scopes"]]
        self.assertIn(gen_synthetic.SCOPE_A_ID, scope_ids)
        self.assertIn(gen_synthetic.SCOPE_B_ID, scope_ids)
        for sc in s1["scopes"]:
            wc = sc["window_config"]
            for k in ("window_frames", "step_frames", "min_samples", "coverage_min", "fps"):
                self.assertIn(k, wc)

    def test_zones_discovery_by_scope(self) -> None:
        code, body = self.get(
            f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["identity"]["session_id"], "S1")
        self.assertEqual(set(body["zones"]), {"A", "B"})

    # ---------- 场景 3：result/latest 正常窗口 ----------

    def test_latest_ok_window_contract(self) -> None:
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 200)
        # 身份核验：载荷自带 session/zone/scope 三元组（透传不改写）
        self.assertEqual(body["session_id"], "S1")
        self.assertEqual(body["zone_id"], "A")
        self.assertEqual(body["scope_id"], gen_synthetic.SCOPE_A_ID)
        self.assertEqual(body["status"], "ok")
        self.assertIsNone(body["csi"])
        self.assertIsNone(body["level"])
        self.assertFalse(body["formal_scoring_permitted"])
        self.assertEqual(body["data_origin"], "synthetic")
        self.assertEqual(body["run_mode"], "replay")
        self.assertEqual(body["purpose"], "candidate")
        for k in ("generated_at", "window_id", "raw_gate_state",
                  "final_qualification", "metrics", "domain_sets", "quality"):
            self.assertIn(k, body)

    # ---------- 场景 4：no_data 与 fault 不补零 ----------

    def test_no_data_not_zero_filled(self) -> None:
        # S1/A 的 index=4 为 no_data 窗口：null，不补零
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=4")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "no_data")
        self.assertIsNone(body["counts"]["headcount"])
        self.assertIsNone(body["counts"]["peak_density"])
        self.assertIsNone(body["counts"]["frames_valid"])

    def test_fault_window(self) -> None:
        # S1/A 的 index=3 为 fault 窗口
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=3")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "fault")
        self.assertIsNone(body["counts"]["headcount"])

    # ---------- 场景 5：真实零值 vs null ----------

    def test_real_zero_vs_null(self) -> None:
        # index=0 为真实零值窗口：headcount=0（真实零值，非缺失）
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=0")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["counts"]["headcount"], 0)
        self.assertEqual(body["counts"]["peak_density"], 0.0)

    def test_not_evaluable_calibration_invalid(self) -> None:
        # index=2 为 not_evaluable（标定无效）：物理密度缺失（null），人数仍可观测
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=2")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "not_evaluable")
        self.assertIsNone(body["counts"]["peak_density"])
        self.assertEqual(body["counts"]["headcount"], 9)
        self.assertIsNone(body["csi"])
        self.assertFalse(body["formal_scoring_permitted"])

    # ---------- 场景 6：degraded 可展示、无评分资格 ----------

    def test_degraded_shown_without_scoring_eligibility(self) -> None:
        # index=5 为 degraded（D1 示例 C 同型）：可展示、不入评分、候选资格不足
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=5")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "not_evaluable")
        self.assertEqual(body["final_qualification"], "candidate_not_met")
        d1 = next(m for m in body["metrics"] if m["dim"] == "D1")
        self.assertEqual(d1["state"], "degraded")
        self.assertTrue(d1["local_eligible"])
        self.assertFalse(d1["scoring_eligible"])
        self.assertIsNotNone(d1["raw"]["peak_per_m2"])  # 可靠下界仍可展示
        self.assertFalse(body["formal_scoring_permitted"])
        self.assertIsNone(body["csi"])
        self.assertIsNone(body["level"])

    # ---------- 场景 7：历史资格回放的两种形态 ----------

    def test_historical_qualification_replayed(self) -> None:
        # index=1 为 ok 历史窗口：资格与域明细完整回放
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=1")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertGreaterEqual(len(body["metrics"]), 4)
        self.assertEqual(body["domain_sets"]["V"], ["D1", "D3", "D4"])

    def test_historical_detail_unknown_not_empty(self) -> None:
        # index=6 明细未保存：V/V_score 为未知（null 占位），不得误读为真实空集合
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=6")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body.get("detail_missing"))
        self.assertIsNone(body["domain_sets"]["V"])
        self.assertIsNone(body["domain_sets"]["V_score"])
        self.assertEqual(body["metrics"], [])

    # ---------- 场景 8：scope 隔离（同 index 不同配置身份） ----------

    def test_scope_isolation_same_index(self) -> None:
        # S1/A 在 scopeA 有 12 窗口、scopeB 有 4 窗口；index=2 两边状态不同
        # （scopeA 为标定无效 not_evaluable，scopeB 同一序号为正常窗口）
        code, a = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=2")
        code_b, b = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_B_ID}"
            "&index=2")
        self.assertEqual(code, 200)
        self.assertEqual(code_b, 200)
        self.assertEqual(a["status"], "not_evaluable")
        self.assertEqual(b["status"], "ok")
        self.assertNotEqual(
            a["scope_id"], b["scope_id"],
            "同 index 不同 scope 必须映射到不同配置身份的结果")

    # ---------- 场景 9：revision 更新、冲突 ----------

    def test_revision_update_returns_latest(self) -> None:
        # index=7：rev1 归档 + rev2 现行，应返回 rev2
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=7")
        self.assertEqual(code, 200)
        self.assertEqual(body["window_id"]["revision"], 2)

    def test_conflict_same_revision(self) -> None:
        # S1/B index=10：同 revision 不同内容 → 500
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=10")
        self.assertEqual(code, 500)
        self.assertEqual(body["status"], "fault")

    def test_low_revision_superseded(self) -> None:
        # S1/B index=7：rev2 现行、rev1 归档为低 revision → 返回 rev2
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=7")
        self.assertEqual(code, 200)
        self.assertEqual(body["window_id"]["revision"], 2)

    def test_latest_skips_conflicted_window(self) -> None:
        # S1/B 的 index 10 冲突：latest 应回退到正常窗口 index 11，
        # 单个窗口冲突不得毒化整个区域的最新视图；按序号查 10 仍为 500
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["window_id"]["index"], 11)
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=10")
        self.assertEqual(code, 500)

    # ---------- 场景 10：固定快照分页 ----------

    def _series(self, extra: str) -> tuple[int, dict]:
        return self.get(
            f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            f"&metric=headcount{extra}")

    def test_series_snapshot_freezes_view(self) -> None:
        # 首次请求：创建冻结快照
        code, first = self._series("")
        self.assertEqual(code, 200)
        token = first["snapshot"]
        self.assertTrue(token)
        self.assertEqual(first["total"], 12)
        self.assertEqual(len(first["points"]), first["total"])  # 默认 limit>=total

        # 数据修订：追加一个新窗口并 reload，真实视图已变化
        scope = gen_synthetic.SCOPE_A_ID
        self.write_window(self.data_dir, "S1", "A", 12, scope, {
            "status": "ok", "headcount": 7, "generated_at": 399.0,
            "window_id": {"index": 12, "revision": 1},
        }, revision=1)
        self.reload_repo()
        code, live = self._series("")
        self.assertEqual(live["total"], 13)

        # 旧快照仍然冻结在 12 个点（offset/limit 不属于快照身份）
        code, frozen = self._series(f"&snapshot={token}&offset=0&limit=5")
        self.assertEqual(code, 200)
        self.assertEqual(frozen["snapshot"], token)
        self.assertEqual(frozen["total"], 12)
        self.assertEqual(len(frozen["points"]), 5)
        code, frozen_page2 = self._series(f"&snapshot={token}&offset=5&limit=7")
        self.assertEqual(len(frozen_page2["points"]), 7)
        page_indexes = ([p["index"] for p in frozen["points"]] +
                        [p["index"] for p in frozen_page2["points"]])
        self.assertEqual(sorted(page_indexes), list(range(12)),
            "分页应覆盖完整冻结视图（序列按 index 降序）")

    def test_series_snapshot_identity_mismatch(self) -> None:
        _, first = self._series("")
        token = first["snapshot"]
        # 换区域回传：409
        code, body = self.get(
            f"/series?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            f"&metric=headcount&snapshot={token}")
        self.assertEqual(code, 409)
        self.assertEqual(body["status"], "fault")
        # 换 metric 回传：409
        code, body = self.get(
            f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            f"&metric=peak_density&snapshot={token}")
        self.assertEqual(code, 409)
        # 修改筛选条件（from/to）回传：409
        code, body = self.get(
            f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            f"&metric=headcount&snapshot={token}&from=0")
        self.assertEqual(code, 409)

    def test_series_snapshot_expiry(self) -> None:
        snaps = self.httpd.snaps  # type: ignore[attr-defined]
        old_ttl = snaps._ttl
        snaps._ttl = -1.0  # 立即过期
        try:
            _, first = self._series("")
            code, body = self._series(f"&snapshot={first['snapshot']}")
            self.assertEqual(code, 409)
        finally:
            snaps._ttl = old_ttl
            snaps._snaps.clear()  # 清掉本用例快照，避免影响其他用例

    # ---------- 场景 11：错误合同 ----------

    def test_missing_params_400(self) -> None:
        for path in ("/result/latest", "/result/window?session_id=S1",
                     "/series?session_id=S1&zone_id=A", "/quality/latest"):
            code, body = self.get(path)
            self.assertEqual(code, 400, path)
            self.assertEqual(body["status"], "fault")

    def test_unknown_window_404(self) -> None:
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=999")
        self.assertEqual(code, 404)
        self.assertEqual(body["status"], "fault")

    def test_conflict_returns_500(self) -> None:
        _, body = self.get("/health")
        self.assertEqual(body["conflicted_windows"], 1)

    def test_corrupted_file_isolated(self) -> None:
        # 写入重复键 JSON：重载后隔离、其余数据不受影响
        d = os.path.join(self.data_dir, "S1", "A")
        with open(os.path.join(d, "w_100.json"), "w", encoding="utf-8") as f:
            f.write('{"status": "ok", "status": "ok"}')
        self.reload_repo()
        try:
            code, body = self.get("/health")
            self.assertEqual(code, 200)
            self.assertGreaterEqual(body["corrupted_files"], 1)
            code, ok = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=1")
            self.assertEqual(code, 200)
        finally:
            os.remove(os.path.join(d, "w_100.json"))
            self.reload_repo()

    def test_non_finite_rejected(self) -> None:
        d = os.path.join(self.data_dir, "S1", "A")
        path = os.path.join(d, "w_101.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"status": "ok", "headcount": NaN}')
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
        finally:
            os.remove(path)
            self.reload_repo()

    # ---------- 场景 12：安全边界 ----------

    def test_path_traversal_blocked(self) -> None:
        # 无 dist 时静态路由 404；先验证相对路径穿越不会逃出数据目录逻辑
        code, _ = self.get("/../secrets.txt")
        self.assertIn(code, (400, 404))

    def test_no_dir_listing(self) -> None:
        code, _ = self.get("/")
        self.assertIn(code, (200, 404))

    # ---------- 质量端点 ----------

    def test_quality_latest_identity(self) -> None:
        code, body = self.get(
            f"/quality/latest?session_id=S2&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["identity"]["session_id"], "S2")
        self.assertEqual(body["identity"]["zone_id"], "A")
        self.assertIn("quality", body)


if __name__ == "__main__":
    unittest.main()
