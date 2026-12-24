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
        drop: tuple[str, ...] = (),
    ) -> str:
        """向数据目录写入一个结果文件并触发服务重载。

        载荷必须满足 W2 输入边界与配置身份核验：以生成器 base_window 为底、
        调用方字段覆盖（默认 scope A / 配置 A，身份取自内容而非路径）。
        drop：合并后真正删除顶层字段，用于“字段缺失即拒”反例（合并语义下
        调用方 del 会被 base 回填，必须由写盘方移除）。
        """
        d = os.path.join(data_dir, session, zone)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"w_{index:04d}.{scope_id.split('-')[-1][:8]}.json")
        base = gen_synthetic.base_window(
            session, zone, scope_id, index, revision,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1",
        )
        base["counts"].update({"headcount": 7, "area_m2": 120.0, "frames_valid": 291,
                               "peak_headcount": 9, "peak_density": 0.075})
        base.setdefault("domain_sets", {"A": [], "V": [], "V_score": [], "critical": []})
        body = {**base, **payload}
        for k in drop:
            body.pop(k, None)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(body, f, ensure_ascii=False)
        return path

    def reload_repo(self) -> None:
        self.httpd.repo.reload()  # type: ignore[attr-defined]

    def setUp(self) -> None:
        # 用例间隔离：写删文件产生的进程内修订水位状态不得跨用例污染
        # （水位设计为进程内持久；每个用例从干净水位重新开始）
        self.httpd.repo.reset_watermark()  # type: ignore[attr-defined]
        self.reload_repo()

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

    def test_zones_discovery_scope_level_subset(self) -> None:
        # 配置 B 仅区域 A 有结果：区域发现按配置身份返回其子集清单，
        # 不得把无结果区域 B 混入该身份视图（破坏同窗判定）
        code, body = self.get(
            f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["identity"]["scope"], gen_synthetic.SCOPE_B_ID)
        self.assertEqual(list(body["zones"]), ["A"])
        # 会话级登记仍包含 B：该身份下查询其最新结果 → 200/no_data（身份合法但无窗口）
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "no_data")

    def test_scope_zones_must_be_session_subset(self) -> None:
        # scope 级区域清单超出会话登记范围 → manifest 非法：刷新失败、旧视图保留
        manifest = os.path.join(self.data_dir, "sessions.json")
        with open(manifest, encoding="utf-8") as f:
            original = f.read()
        tampered = json.loads(original)
        tampered["sessions"][0]["scopes"][1]["zones"] = ["A", "GHOST"]
        with open(manifest, "w", encoding="utf-8") as f:
            json.dump(tampered, f, ensure_ascii=False)
        try:
            with self.assertRaises(Exception):
                self.reload_repo()
            code, body = self.get("/health")
            self.assertEqual(code, 200, "旧视图继续服务")
            self.assertFalse(body["last_reload_ok"])
            # 旧视图下区域发现不受影响（scope A 清单）
            code, body = self.get(
                f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 200)
            self.assertEqual(set(body["zones"]), {"A", "B"})
        finally:
            with open(manifest, "w", encoding="utf-8") as f:
                f.write(original)
            self.reload_repo()
        _, body = self.get("/health")
        self.assertTrue(body["last_reload_ok"])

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

    def test_latest_conflict_explicit_no_silent_fallback(self) -> None:
        # S1/B 的 index 10 冲突：latest 必须显式 500，
        # 禁止无提示返回 index 11 冒充当前最新；历史正常窗口仍可按序号查询
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 500)
        self.assertEqual(body["status"], "fault")
        self.assertIn("冲突", body["detail"])
        code, ok = self.get(
            f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=11")
        self.assertEqual(code, 200)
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
        # 载荷以 base_window 为底：不得整体覆盖 window_id 丢掉边界身份
        # （frame_start/end、start_ts/end_ts、last_valid 成对是 v0.3 输入合同必填项）
        self.write_window(self.data_dir, "S1", "A", 12, scope, {
            "status": "ok", "counts": {"headcount": 7},
            "generated_at": 399.0,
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
        # 换会话/区域回传（S2 无冲突序列，身份差异可独立于 5xx 判定）：409
        code, body = self.get(
            f"/series?session_id=S2&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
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

    # ---------- PR #30 整改反例：配置身份 / 输入边界 ----------

    def test_same_scope_different_config_isolated(self) -> None:
        # 同 scope_id 但三配置实际内容不同 → 隔离（corrupted），其余数据不受影响
        scope = gen_synthetic.SCOPE_A_ID
        bad = gen_synthetic.base_window(
            "S1", "A", scope, 40, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.9", "csi-rules-v3.9",  # 配置内容与 scope 不符
        )
        bad["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        path = self.write_window(self.data_dir, "S1", "A", 40, scope, bad)
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
            code, ok = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={scope}&index=1")
            self.assertEqual(code, 200, "隔离不得影响正常窗口")
        finally:
            os.remove(path)
            self.reload_repo()

    def test_unregistered_scope_and_session_rejected(self) -> None:
        # 未登记 scope / 未登记会话 → 404（区别于已知区域无结果的 no_data）
        code, _ = self.get(
            "/result/latest?session_id=S1&zone_id=A&scope=sc-notregistered00")
        self.assertEqual(code, 404)
        code, _ = self.get(
            f"/result/latest?session_id=NOPE&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 404)
        code, _ = self.get(
            f"/result/latest?session_id=S1&zone_id=GHOST&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 404)

    def test_known_zone_without_scope_results_no_data(self) -> None:
        # S1/B 在 scope B 下无窗口：区域与会话均已知 → 200/no_data（不是 404）
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "no_data")

    def test_authorized_and_formal_payloads_rejected(self) -> None:
        # W2 输入边界：authorized 来源 / 正式评分许可 / 非空 CSI 一律隔离
        scope = gen_synthetic.SCOPE_A_ID
        paths = []
        base = gen_synthetic.base_window(
            "S1", "A", scope, 41, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        base["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        cases = [
            {**base, "data_origin": "authorized", "window_id": {"index": 41, "revision": 1}},
            {**base, "formal_scoring_permitted": True, "window_id": {"index": 42, "revision": 1}},
            {**base, "csi": 61.2, "level": "normal", "window_id": {"index": 43, "revision": 1}},
            {**base, "purpose": "formal_scoring_permitted",
             "window_id": {"index": 44, "revision": 1}},
        ]
        for i, payload in enumerate(cases):
            paths.append(self.write_window(self.data_dir, "S1", "A", 41 + i, scope, payload))
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 4)
            for i in range(4):
                code, _ = self.get(
                    f"/result/window?session_id=S1&zone_id=A&scope={scope}&index={41 + i}")
                self.assertEqual(code, 404, f"越界载荷 {i} 必须被隔离")
        finally:
            for p in paths:
                os.remove(p)
            self.reload_repo()

    def test_bool_and_float_index_rejected(self) -> None:
        # bool / float 不得充当窗口序号（JSON 解析后类型核验）
        scope = gen_synthetic.SCOPE_A_ID
        base = gen_synthetic.base_window(
            "S1", "A", scope, 45, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        base["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        bad = json.loads(json.dumps(base))
        bad["window_id"]["index"] = True  # bool 是 int 子类，必须显式拒绝
        path = self.write_window(self.data_dir, "S1", "A", 45, scope, bad)
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
        finally:
            os.remove(path)
            self.reload_repo()

    def test_open_window_candidate_not_met_semantics(self) -> None:
        # open 区域 3 域 < min_valid_domains=4：数据健康（ok）但候选资格不足
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=1")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["final_qualification"], "candidate_not_met")
        self.assertEqual(len(body["domain_sets"]["V_score"]), 3)

    def test_zero_window_full_consistency(self) -> None:
        # 真实零值：人数/峰值密度/ D1 全零一致；正密度矛盾消除
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=0")
        self.assertEqual(code, 200)
        self.assertEqual(body["counts"]["headcount"], 0)
        self.assertEqual(body["counts"]["peak_density"], 0.0)
        d1 = next(m for m in body["metrics"] if m["dim"] == "D1")
        self.assertEqual(d1["raw"]["peak_per_m2"], 0.0)
        self.assertEqual(d1["inmv"], 0.0)

    def test_corridor_candidate_met_with_d6(self) -> None:
        # corridor：4 有效域含 D6 → candidate_met（与接口文档示例 A 同型）
        code, body = self.get(
            f"/result/window?session_id=S2&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=1")
        self.assertEqual(code, 200)
        self.assertEqual(body["final_qualification"], "candidate_met")
        self.assertIn("D6", body["domain_sets"]["V_score"])

    # ---------- PR #30 整改反例：HTTP 合同 / 刷新 / 快照 ----------

    def test_from_zero_and_from_gt_to(self) -> None:
        # start_ts=0 合法边界：from=0 不得漏掉首窗（反 or -1 缺陷）
        code, body = self._series("&from=0")
        self.assertEqual(code, 200)
        self.assertEqual(body["total"], 12)
        # from>to 拒绝
        code, body = self._series("&from=100&to=50")
        self.assertEqual(code, 400)

    def test_snapshot_applicability_on_point_endpoints(self) -> None:
        # 合法 token 可用于 result/window（按适用范围与冻结内容核验）
        _, first = self._series("")
        token = first["snapshot"]
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            f"&index=1&snapshot={token}")
        self.assertEqual(code, 200)
        # 跨 scope 回传：409
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_B_ID}"
            f"&index=1&snapshot={token}")
        self.assertEqual(code, 409)
        # 修订后内容指纹变化：冻结 token 不得静默放行
        scope = gen_synthetic.SCOPE_A_ID
        upd = gen_synthetic.base_window(
            "S1", "A", scope, 1, 2, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        upd["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        upd["counts"].update({"headcount": 5, "area_m2": 120.0, "frames_valid": 291,
                              "peak_headcount": 9, "peak_density": 0.075})
        # write_window 与数据集复用同一路径：先备份原始数据集文件字节，
        # finally 中恢复（不得因本用例销毁数据集窗口，污染后续用例）
        target = os.path.join(
            self.data_dir, "S1", "A",
            f"w_{1:04d}.{scope.split('-')[-1][:8]}.json")
        with open(target, "rb") as f:
            orig_bytes = f.read()
        path = self.write_window(self.data_dir, "S1", "A", 1, scope, upd, revision=2)
        try:
            self.reload_repo()
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={scope}"
                f"&index=1&snapshot={token}")
            self.assertEqual(code, 409)
            # 无 snapshot 的正常查询看到新 revision
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={scope}&index=1")
            self.assertEqual(body["window_id"]["revision"], 2)
        finally:
            with open(path, "wb") as f:
                f.write(orig_bytes)
            self.reload_repo()

    def test_snapshot_bytes_budget_and_count_limit(self) -> None:
        # 单快照超限 → 413；创建后即时控额（总预算超限驱逐旧快照）
        snaps = self.httpd.snaps  # type: ignore[attr-defined]
        old_max = snaps._max_bytes
        snaps._max_bytes = 256
        try:
            code, body = self._series("")
            self.assertEqual(code, 413)
            self.assertEqual(body["status"], "fault")
        finally:
            snaps._max_bytes = old_max
        snaps._snaps.clear()
        old_count = snaps._max_count
        snaps._max_count = 2
        try:
            tokens = [self._series("")[1]["snapshot"] for _ in range(4)]
            self.assertEqual(snaps.stats()["active"], 2)
            self.assertNotIn(tokens[0], snaps._snaps)
            self.assertIn(tokens[3], snaps._snaps)
        finally:
            snaps._max_count = old_count
            snaps._snaps.clear()

    def test_snapshot_concurrent_create_cleanup(self) -> None:
        # 并发创建：数量上限不被突破、每个 token 唯一且可解析
        import concurrent.futures
        def _mk(_: int) -> str:
            return self._series("")[1]["snapshot"]
        snaps = self.httpd.snaps  # type: ignore[attr-defined]
        old_count = snaps._max_count
        snaps._max_count = 8
        try:
            with concurrent.futures.ThreadPoolExecutor(16) as ex:
                tokens = list(ex.map(_mk, range(24)))
            self.assertEqual(len(set(tokens)), 24, "token 必须唯一")
            self.assertLessEqual(snaps.stats()["active"], 8)
        finally:
            snaps._max_count = old_count
            snaps._snaps.clear()

    def test_reload_failure_keeps_old_view_and_reports(self) -> None:
        # 刷新失败（sessions.json 非法）：旧视图保留服务，health 显式表达
        manifest = os.path.join(self.data_dir, "sessions.json")
        with open(manifest, encoding="utf-8") as f:
            original = f.read()
        with open(manifest, "w", encoding="utf-8") as f:
            f.write('{"sessions": "not-a-list"}')
        try:
            with self.assertRaises(Exception):
                self.reload_repo()
            code, body = self.get("/health")
            self.assertEqual(code, 200, "旧视图继续服务")
            self.assertFalse(body["last_reload_ok"])
            self.assertIsNotNone(body["last_reload_error"])
            code, ok = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=1")
            self.assertEqual(code, 200, "刷新失败不得清空旧数据")
        finally:
            with open(manifest, "w", encoding="utf-8") as f:
                f.write(original)
            self.reload_repo()
        _, body = self.get("/health")
        self.assertTrue(body["last_reload_ok"])

    def test_symlink_escape_rejected(self) -> None:
        # 符号链接逃逸：数据目录外的文件不得被扫描
        outside = os.path.join(self.tmpdir, "outside-secret.json")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("{}")
        link = os.path.join(self.data_dir, "S1", "A", "w_0099.e18ddb0f.json")
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("当前环境不支持符号链接")
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=99")
            self.assertEqual(code, 404)
        finally:
            os.remove(link)
            self.reload_repo()

    def test_business_fault_vs_no_data_distinct(self) -> None:
        # 5xx fault 包（传输/服务错误层）与 200 no_data（业务空结果）语义分离；
        # 服务端错误一律非 2xx + fault 包，不得用 200 伪装
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=10")
        self.assertEqual(code, 500)
        self.assertEqual(body["status"], "fault")
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "no_data")

    def test_series_response_includes_revision_and_order(self) -> None:
        # 序列点必须携带实际 revision 且按 index 降序（分页拼接前提）
        _, body = self._series("")
        indexes = [p["index"] for p in body["points"]]
        self.assertEqual(indexes, sorted(indexes, reverse=True))
        self.assertTrue(all("revision" in p for p in body["points"]))

    # ---------- 限定收尾反例：manifest 绑定 / 资格 / 时间身份 ----------

    def test_manifest_scope_binding_per_session(self) -> None:
        # scope B 仅在 S1 登记：S2 使用 → 404（禁止跨会话借用配置身份）
        code, _ = self.get(
            f"/result/latest?session_id=S2&zone_id=A&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 404)
        code, _ = self.get(
            f"/zones?session_id=S2&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 404)
        # 载荷声称 S2 + scope B → 错绑隔离
        bad = gen_synthetic.base_window(
            "S2", "A", gen_synthetic.SCOPE_B_ID, 46, 1,
            gen_synthetic.CONFIG_B, "csi-candidate-0.2", "csi-rules-v3.2")
        bad["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        path = self.write_window(self.data_dir, "S2", "A", 46, gen_synthetic.SCOPE_B_ID, bad)
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
            code, _ = self.get(
                f"/result/window?session_id=S2&zone_id=A&scope={gen_synthetic.SCOPE_B_ID}"
                "&index=46")
            self.assertEqual(code, 404)
        finally:
            os.remove(path)
            self.reload_repo()

    def test_manifest_zone_registration_not_inferred(self) -> None:
        # zones 以 manifest 登记为准：scope A 用会话级默认清单 [A,B]；
        # scope B 登记了身份级清单 [A]（该配置身份下仅区域 A 有结果），不得列出 B
        code, body = self.get(
            f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["zones"], ["A", "B"])
        code, body = self.get(
            f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_B_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["zones"], ["A"])
        # 未登记区域 C：已知会话但区域身份未登记 → 404
        code, _ = self.get(
            f"/result/latest?session_id=S1&zone_id=C&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 404)
        # 载荷声称未登记区域 → 隔离
        bad = gen_synthetic.base_window(
            "S1", "C", gen_synthetic.SCOPE_A_ID, 47, 1,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        bad["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        path = self.write_window(self.data_dir, "S1", "C", 47, gen_synthetic.SCOPE_A_ID, bad)
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
        finally:
            os.remove(path)
            self.reload_repo()

    def test_illegal_qualification_payloads_rejected(self) -> None:
        scope = gen_synthetic.SCOPE_A_ID
        # 三域 candidate_met（与 min_valid_domains=4 门槛矛盾）
        m1, s1, cv1 = gen_synthetic.ok_metrics_open(6, round(10 / 120, 4))
        tri = gen_synthetic.base_window(
            "S1", "A", scope, 48, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        gen_synthetic.finish_ok(tri, m1, s1, cv1, 6, 10)
        tri["final_qualification"] = "candidate_met"
        # 未知域 D9
        unknown = gen_synthetic.base_window(
            "S1", "A", scope, 49, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        unknown["domain_sets"] = {"A": ["D1", "D9"], "V": ["D1"], "V_score": ["D1"],
                                  "critical": ["D1"]}
        unknown["metrics"] = [gen_synthetic.d_pending("D2", "flow_ratio")]
        # 域级双资格缺失（非布尔）
        noelig = gen_synthetic.base_window(
            "S1", "A", scope, 50, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        noelig["domain_sets"] = {"A": ["D1"], "V": ["D1"], "V_score": ["D1"],
                                 "critical": ["D1"]}
        noelig["metrics"] = [
            {"dim": "D1", "name": "peak_density", "raw": None, "inmv": None,
             "state": "valid", "local_eligible": "yes", "scoring_eligible": True},
        ]
        # 非法门控/资格词表
        badvocab = gen_synthetic.base_window(
            "S1", "A", scope, 51, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        badvocab["raw_gate_state"] = "broken"
        badvocab["final_qualification"] = "excellent"
        paths = [
            self.write_window(self.data_dir, "S1", "A", 48, scope, tri),
            self.write_window(self.data_dir, "S1", "A", 49, scope, unknown),
            self.write_window(self.data_dir, "S1", "A", 50, scope, noelig),
            self.write_window(self.data_dir, "S1", "A", 51, scope, badvocab),
        ]
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 4,
                "非法资格载荷必须全部隔离：三域 candidate_met / 未知域 / 双资格缺失 / 非法词表")
            for i in range(4):
                code, _ = self.get(
                    f"/result/window?session_id=S1&zone_id=A&scope={scope}&index={48 + i}")
                self.assertEqual(code, 404)
        finally:
            for p in paths:
                os.remove(p)
            self.reload_repo()

    def test_no_data_and_time_identity(self) -> None:
        scope = gen_synthetic.SCOPE_A_ID
        # 正例：no_data 窗口末次观测显式 null
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={scope}&index=4")
        self.assertEqual(code, 200)
        self.assertIsNone(body["window_id"]["last_valid_frame"])
        self.assertIsNone(body["window_id"]["last_valid_ts"])
        # 反例：no_data 携带末次观测（以末帧冒充）→ 隔离
        bad = gen_synthetic.base_window(
            "S1", "A", scope, 52, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1", status="no_data")
        bad["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        path = self.write_window(self.data_dir, "S1", "A", 52, scope, bad)
        # 反例：last_valid_ts 与 last_valid_frame 不符
        badts = gen_synthetic.base_window(
            "S1", "A", scope, 53, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        badts["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        badts["window_id"]["last_valid_frame"] = 100
        badts["window_id"]["last_valid_ts"] = 3.999
        path2 = self.write_window(self.data_dir, "S1", "A", 53, scope, badts)
        # 反例：last_valid_frame 越出窗口末帧
        badfe = gen_synthetic.base_window(
            "S1", "A", scope, 54, 1, gen_synthetic.CONFIG_A,
            "csi-candidate-0.1", "csi-rules-v3.1")
        badfe["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        badfe["window_id"]["last_valid_frame"] = 99999
        badfe["window_id"]["last_valid_ts"] = 99999 / 30.0
        path3 = self.write_window(self.data_dir, "S1", "A", 54, scope, badfe)
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 3)
        finally:
            for p in (path, path2, path3):
                os.remove(p)
            self.reload_repo()

    # ---------- 限定收尾反例：revision 水位 / 幂等 ----------

    def _write_revision_file(self, session: str, zone: str, index: int,
                             revision: int, tag: str = "") -> str:
        """直接向数据目录写入指定 revision 的独立文件（多 revision 共存用）。"""
        d = os.path.join(self.data_dir, session, zone)
        os.makedirs(d, exist_ok=True)
        payload = gen_synthetic.base_window(
            session, zone, gen_synthetic.SCOPE_A_ID, index, revision,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        payload["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        path = os.path.join(d, f"w_{index:04d}.{gen_synthetic.SCOPE_A_ID.split('-')[-1][:8]}{tag}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        return path

    def test_revision_watermark_deleted_high_revision_unavailable(self) -> None:
        rev1 = self._write_revision_file("S1", "A", 60, 1)
        self.reload_repo()
        rev2 = self._write_revision_file("S1", "A", 60, 2, tag=".r2")
        self.reload_repo()
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=60")
        self.assertEqual(code, 200)
        self.assertEqual(body["window_id"]["revision"], 2)
        # 删除高 revision 文件：低 revision 不得重新成为当前结果（显式 409）
        os.remove(rev2)
        self.reload_repo()
        try:
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=60")
            self.assertEqual(code, 409)
            code, body = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 409, "latest 不得退回旧修订冒充当前最新")
            _, health = self.get("/health")
            self.assertGreaterEqual(health["unavailable_windows"], 1)
        finally:
            os.remove(rev1)
            self.reload_repo()

    def test_low_revision_late_arrival_never_overrides(self) -> None:
        rev2 = self._write_revision_file("S1", "A", 61, 2)
        self.reload_repo()
        rev1 = self._write_revision_file("S1", "A", 61, 1, tag=".late")
        self.reload_repo()
        try:
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=61")
            self.assertEqual(code, 200)
            self.assertEqual(body["window_id"]["revision"], 2,
                "迟到的低 revision 不得覆盖现行高 revision")
        finally:
            os.remove(rev1)
            os.remove(rev2)
            self.reload_repo()

    def test_same_revision_same_content_idempotent(self) -> None:
        a = self._write_revision_file("S1", "A", 62, 1)
        b = self._write_revision_file("S1", "A", 62, 1, tag=".dup")
        self.reload_repo()
        try:
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=62")
            self.assertEqual(code, 200)
            _, health = self.get("/health")
            self.assertEqual(health["conflicted_windows"], 1,
                "同 revision 同内容必须幂等，不产生新冲突（仅 S1/B#10 数据集冲突）")
        finally:
            os.remove(a)
            os.remove(b)
            self.reload_repo()

    # ---------- PR #30 终审反例：资格合同语义（P0.1） ----------

    def _candidate_met_payload(self, index: int, **over) -> dict:
        """4 个评分域齐备的 candidate_met 基线载荷（各反例在其上局部破坏）。"""
        p = gen_synthetic.base_window(
            "S1", "A", gen_synthetic.SCOPE_A_ID, index, 1,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        p["metrics"] = [
            gen_synthetic.metric_ok("D1", "peak_density",
                {"peak_per_m2": 0.075, "unit": "person/m2"}, 0.3, "forward"),
            gen_synthetic.metric_ok("D3", "stagnation",
                {"N_stag": 3, "unit": "person"}, 0.1, "forward"),
            gen_synthetic.metric_ok("D4", "speed",
                {"person_median_mps": 0.8, "unit": "m/s"}, 0.2, "reverse"),
            gen_synthetic.metric_ok("D6", "resultant_R",
                {"R": 0.6, "unit": "1"}, 0.5, "forward"),
        ]
        p["domain_sets"] = {"A": ["D1", "D3", "D4", "D6"],
                            "V": ["D1", "D3", "D4", "D6"],
                            "V_score": ["D1", "D3", "D4", "D6"],
                            "critical": ["D1"]}
        p["coverage"] = {"valid_over_applicable": "4/6",
                         "scoring_over_valid": "4/4", "min_valid_domains": 4}
        p["raw_gate_state"] = "partial"
        p["final_qualification"] = "candidate_met"
        p.update(over)
        return p

    def test_qualification_semantics_rejected(self) -> None:
        # 8 组非法资格结构必须全部在仓储入口被拒绝（隔离 + corrupted 计数）
        scope = gen_synthetic.SCOPE_A_ID
        payloads: list[tuple[int, dict]] = []
        # 70: scoring_eligible=false 的域进入 V_score
        m70 = gen_synthetic.metric_ok("D1", "peak_density",
            {"peak_per_m2": 0.075, "unit": "person/m2"}, 0.3, "forward")
        m70["scoring_eligible"] = False
        p70 = self._candidate_met_payload(70)
        p70["metrics"] = [m70]
        p70["domain_sets"] = {"A": ["D1"], "V": ["D1"], "V_score": ["D1"], "critical": ["D1"]}
        payloads.append((70, p70))
        # 71: D8（独立诊断域）进入 A/V
        p71 = self._candidate_met_payload(71)
        p71["metrics"] = [gen_synthetic.d8_diag()]
        p71["domain_sets"] = {"A": ["D8"], "V": ["D8"], "V_score": [], "critical": []}
        payloads.append((71, p71))
        # 72: degraded 域获得评分资格
        m72 = gen_synthetic.d1_metric(0.075, 0.05, state="degraded",
                                      inmv=0.3, degraded=True)
        m72["scoring_eligible"] = True
        p72 = self._candidate_met_payload(72)
        p72["metrics"] = [m72]
        p72["domain_sets"] = {"A": ["D1"], "V": ["D1"], "V_score": ["D1"], "critical": ["D1"]}
        payloads.append((72, p72))
        # 73: D2 config_not_ready 却产生候选分值
        m73 = gen_synthetic.d_pending("D2", "flow_ratio")
        m73["inmv"] = 5.0
        p73 = self._candidate_met_payload(73)
        p73["metrics"] = [m73]
        payloads.append((73, p73))
        # 74: D7（pending/missing）产生候选分值
        m74 = gen_synthetic.d7_pending()
        m74["inmv"] = 5.0
        p74 = self._candidate_met_payload(74)
        p74["metrics"] = [m74]
        payloads.append((74, p74))
        # 75: raw_gate=unavailable 与 candidate_met 矛盾（降级可展示，无评分资格）
        p75 = self._candidate_met_payload(75, raw_gate_state="unavailable")
        payloads.append((75, p75))
        # 76: candidate_met 但门槛 min_valid_domains=1（低于签认值 4）
        p76 = self._candidate_met_payload(76)
        p76["coverage"] = {"valid_over_applicable": "4/6",
                           "scoring_over_valid": "4/4", "min_valid_domains": 1}
        payloads.append((76, p76))
        # 77: detail_missing 字符串 "false" 不得经 bool() 转换为 true 绕过集合校验
        p77 = self._candidate_met_payload(77, detail_missing="false")
        payloads.append((77, p77))

        paths = [self.write_window(self.data_dir, "S1", "A", i, scope, p)
                 for i, p in payloads]
        self.reload_repo()
        try:
            _, health = self.get("/health")
            self.assertGreaterEqual(health["corrupted_files"], 8,
                "8 组非法资格结构必须全部被入口拒绝")
            for i, _p in payloads:
                code, _ = self.get(
                    f"/result/window?session_id=S1&zone_id=A&scope={scope}&index={i}")
                self.assertEqual(code, 404, f"非法资格窗口 index={i} 不得发布")
        finally:
            for p in paths:
                os.remove(p)
            self.reload_repo()

    def test_window_config_and_revision_identity(self) -> None:
        # 配置规范化：step_frames 不得大于 window_frames
        from server.identity import canonical_window_config, check_window_bounds
        bad_cfg = dict(gen_synthetic.CONFIG_A)
        bad_cfg["step_frames"] = bad_cfg["window_frames"] + 1
        with self.assertRaises(ValueError):
            canonical_window_config(bad_cfg)
        # window_id.revision 必须显式给出，不得自动补 1
        wid = gen_synthetic.window_id(5, 1, gen_synthetic.CONFIG_A)
        del wid["revision"]
        with self.assertRaises(ValueError):
            check_window_bounds(wid, gen_synthetic.CONFIG_A)
        # 经 HTTP 入口：缺 revision 的载荷被隔离
        scope = gen_synthetic.SCOPE_A_ID
        p = self._candidate_met_payload(78)
        del p["window_id"]["revision"]
        path = self.write_window(self.data_dir, "S1", "A", 78, scope, p)
        self.reload_repo()
        try:
            _, health = self.get("/health")
            self.assertGreaterEqual(health["corrupted_files"], 1)
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={scope}&index=78")
            self.assertEqual(code, 404)
        finally:
            os.remove(path)
            self.reload_repo()

    def test_scope_zone_binding_rejects_out_of_scope_payload(self) -> None:
        # scope B 在会话 S1 下仅登记区域 ["A"]：S1/B 的 scope B 载荷属越界身份
        p = gen_synthetic.base_window(
            "S1", "B", gen_synthetic.SCOPE_B_ID, 20, 1,
            gen_synthetic.CONFIG_B, "csi-candidate-0.1", "csi-rules-v3.1")
        p["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        p["counts"].update({"headcount": 7, "area_m2": 120.0, "frames_valid": 231,
                            "peak_headcount": 9, "peak_density": 0.075})
        path = self.write_window(self.data_dir, "S1", "B", 20,
                                 gen_synthetic.SCOPE_B_ID, p)
        self.reload_repo()
        try:
            _, health = self.get("/health")
            self.assertGreaterEqual(health["corrupted_files"], 1)
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}"
                "&index=20")
            self.assertEqual(code, 404, "越界载荷不得发布为合法窗口")
            code, body = self.get(
                f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_B_ID}")
            self.assertEqual(code, 200)
            self.assertEqual(body["zones"], ["A"],
                "越界载荷不得扩张 scope B 的区域登记")
        finally:
            os.remove(path)
            self.reload_repo()

    # ---------- PR #30 终审反例：修订水位 / 冻结快照（P0.2） ----------

    def test_revision_corrupted_high_revision_unavailable(self) -> None:
        # 已发布最高 revision 文件损坏（仅剩低 revision）：显式不可用，不得回退
        rev1 = self._write_revision_file("S1", "A", 80, 1)
        rev2 = self._write_revision_file("S1", "A", 80, 2, tag=".r2")
        self.reload_repo()
        with open(rev2, "w", encoding="utf-8") as f:
            f.write("{ not valid json")
        self.reload_repo()
        try:
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=80")
            self.assertEqual(code, 409)
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 409, "最高 revision 损坏后 latest 不得回退到低 revision")
        finally:
            os.remove(rev1)
            os.remove(rev2)
            self.reload_repo()

    def test_same_revision_content_swap_between_reloads_conflict(self) -> None:
        # 同 revision 两次刷新间被替换为不同内容：按冲突显式失败（内容指纹对账）
        path = self._write_revision_file("S1", "A", 81, 1)
        self.reload_repo()
        p = gen_synthetic.base_window(
            "S1", "A", gen_synthetic.SCOPE_A_ID, 81, 1,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        p["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        p["counts"]["headcount"] = 999  # 同 revision 不同内容
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
        self.reload_repo()
        try:
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=81")
            self.assertEqual(code, 500)
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 500)
            code, body = self.get(
                f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&metric=headcount")
            self.assertEqual(code, 500)
            _, health = self.get("/health")
            self.assertGreaterEqual(health["conflicted_windows"], 2,
                "本反例 + 数据集 S1/B#10 共至少 2 处冲突")
        finally:
            os.remove(path)
            self.reload_repo()

    def test_conflict_then_low_revision_only_is_unavailable(self) -> None:
        # 冲突后仅剩低 revision：先冲突（水位停在已观察高 revision），再删除高
        # revision 文件 → 低 revision 不得重新成为当前结果（409，不回退）
        rev1 = self._write_revision_file("S1", "A", 82, 1)
        self.reload_repo()
        rev2 = self._write_revision_file("S1", "A", 82, 2, tag=".r2")
        self.reload_repo()
        p = gen_synthetic.base_window(
            "S1", "A", gen_synthetic.SCOPE_A_ID, 82, 2,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        p["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        p["counts"]["headcount"] = 999
        with open(rev2, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
        self.reload_repo()  # 同 revision 内容替换 → 冲突
        os.remove(rev2)
        self.reload_repo()  # 仅剩 rev1 < 水位 (2, h) → 不可用
        try:
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=82")
            self.assertEqual(code, 409)
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 409)
            code, _ = self.get(
                f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&metric=headcount")
            self.assertEqual(code, 409)
        finally:
            os.remove(rev1)
            self.reload_repo()

    def test_legitimate_higher_revision_recovers(self) -> None:
        # 显式不可用时，合法的高 revision 新文件可以恢复该窗口
        rev2 = self._write_revision_file("S1", "A", 83, 2)
        self.reload_repo()
        os.remove(rev2)
        self.reload_repo()  # 409：rev1 不存在（本用例未写 rev1），整体消失
        rev3 = self._write_revision_file("S1", "A", 83, 3, tag=".r3")
        self.reload_repo()
        try:
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=83")
            self.assertEqual(code, 200)
            self.assertEqual(body["window_id"]["revision"], 3)
        finally:
            os.remove(rev3)
            self.reload_repo()

    def test_vanished_window_is_unavailable_not_no_data(self) -> None:
        # 已观察窗口整体消失（删除）：显式 409，不得表达为 no_data/404
        rev1 = self._write_revision_file("S1", "A", 84, 1)
        self.reload_repo()
        os.remove(rev1)
        self.reload_repo()
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=84")
        self.assertEqual(code, 409, "消失窗口不得 404/200 no_data（含用例间水位隔离语义）")
        code, _ = self.get(
            f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 409)

    def test_concurrent_reload_serialized(self) -> None:
        # 并发刷新必须串行化：无异常、最终发布视图一致
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _i: self.reload_repo(), range(16)))
        _, health = self.get("/health")
        self.assertTrue(health["last_reload_ok"])
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=1")
        self.assertEqual(code, 200)

    def test_filtered_snapshot_membership_bounded(self) -> None:
        # 冻结快照成员资格 = 筛选后的窗口集合：范围内可点查，范围外 409
        code, body = self._series("&from=20&to=40")
        self.assertEqual(code, 200)
        self.assertEqual(body["total"], 3, "10s 步长下 [20,40] 命中 index 2/3/4")
        token = body["snapshot"]
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            f"&index=3&snapshot={token}")
        self.assertEqual(code, 200)
        for out_of_range in (0, 11):
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                f"&index={out_of_range}&snapshot={token}")
            self.assertEqual(code, 409,
                f"筛选排除的 index={out_of_range} 不得经该 token 点查")

    def test_nonempty_snapshot_turned_no_data_returns_409(self) -> None:
        # 非空冻结视图整体变为无数据：带 token 与不带 token 均为 409（结果不可用）
        _, first = self._series("")
        token = first["snapshot"]
        self.assertGreater(first["total"], 0)
        zone_dir = os.path.join(self.data_dir, "S1", "A")
        backed_up: dict[str, bytes] = {}
        for name in os.listdir(zone_dir):
            if name.endswith(".json"):
                with open(os.path.join(zone_dir, name), "rb") as f:
                    backed_up[name] = f.read()
                os.remove(os.path.join(zone_dir, name))
        self.reload_repo()
        try:
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                f"&snapshot={token}")
            self.assertEqual(code, 409,
                "原非空冻结视图当前无数据：不得表达为合法 no_data")
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 409)
        finally:
            for name, blob in backed_up.items():
                with open(os.path.join(zone_dir, name), "wb") as f:
                    f.write(blob)
            self.reload_repo()

    # ---------- 限定收尾反例：snapshot / HTTP 合同 ----------

    def test_empty_snapshot_structured(self) -> None:
        # S1/B 在 scope B 下无窗口：total=0 的合法空快照
        code, first = self.get(
            f"/series?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}"
            "&metric=headcount")
        self.assertEqual(code, 200)
        self.assertEqual(first["total"], 0)
        token = first["snapshot"]
        self.assertTrue(token)
        # 空视图用于指定窗口端点：结构化 409，不得 max(empty) 异常（500/连接断）
        code, body = self.get(
            f"/result/window?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}"
            f"&index=0&snapshot={token}")
        self.assertEqual(code, 409)
        self.assertEqual(body["status"], "fault")
        # no_data 路径核验 token 适用范围：绑定一致 → 200/no_data
        code, body = self.get(
            f"/result/latest?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_B_ID}"
            f"&snapshot={token}")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "no_data")
        # 适用范围不符 → 409
        code, _ = self.get(
            f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_B_ID}"
            f"&snapshot={token}")
        self.assertEqual(code, 409)

    def test_duplicate_query_params_rejected(self) -> None:
        code, body = self.get(
            f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&metric=headcount&offset=0&offset=1")
        self.assertEqual(code, 400)
        self.assertIn("重复查询参数", body["detail"])

    def test_series_conflict_explicit_no_silent_gap(self) -> None:
        # S1/B scope A 序列含冲突窗口 index=10：series 显式 500，不得静默缺点
        code, body = self.get(
            f"/series?session_id=S1&zone_id=B&scope={gen_synthetic.SCOPE_A_ID}"
            "&metric=headcount")
        self.assertEqual(code, 500)
        self.assertEqual(body["status"], "fault")
        self.assertIn("冲突", body["detail"])

    def test_quality_echoes_status_scope_identity(self) -> None:
        code, body = self.get(
            f"/quality/latest?session_id=S2&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
        self.assertEqual(code, 200)
        self.assertEqual(body["window_status"], "ok")
        si = body["scope_identity"]
        self.assertEqual(si["scope_id"], gen_synthetic.SCOPE_A_ID)
        self.assertEqual(si["config_version"], "csi-candidate-0.1")
        self.assertIn("window_config", si)
        self.assertIn("quality", body)

    def test_oversized_file_isolated_by_bounded_read(self) -> None:
        # 超过大小上限的文件被有界读取拒绝并隔离，其余数据不受影响
        d = os.path.join(self.data_dir, "S1", "A")
        path = os.path.join(d, "w_0063.e18ddb0f.json")
        from server.repository import MAX_FILE_BYTES
        with open(path, "wb") as f:
            f.write(b'{"status": "ok", "pad": "')
            f.write(b"x" * MAX_FILE_BYTES)
            f.write(b'"}')
        self.reload_repo()
        try:
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1)
            code, ok = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=1")
            self.assertEqual(code, 200)
        finally:
            os.remove(path)
            self.reload_repo()

    # ---------- 终审收口反例（2026-12-24）：输入合同漏检 / 首次高修订冲突 / 刷新边界 ----------

    def test_input_contract_bypass_rejected(self) -> None:
        # A 组：任务书列出的全部绕过路径必须真正在仓储入口封闭（隔离 + 不发布）
        scope = gen_synthetic.SCOPE_A_ID
        # (index, 载荷, 写盘时真正删除的顶层字段)：合并语义下顶层删除必须
        # 经由 write_window 的 drop 完成，否则会被 base_window 回填
        payloads: list[tuple[int, dict, tuple[str, ...]]] = []
        # 85: 删除帧/时间边界四元组（不得跳过边界校验；window_id 整体覆盖即可表达）
        p85 = self._candidate_met_payload(85)
        for k in ("frame_start", "frame_end", "start_ts", "end_ts"):
            del p85["window_id"][k]
        payloads.append((85, p85, ()))
        # 86: last_valid_frame 有值、last_valid_ts 为 null（不成对即拒）
        p86 = self._candidate_met_payload(86)
        p86["window_id"]["last_valid_ts"] = None
        payloads.append((86, p86, ()))
        # 87: 删除 time_basis（时间基不得缺失）
        payloads.append((87, self._candidate_met_payload(87), ("time_basis",)))
        # 88: generated_at 类型非法（字符串不得通过存在性检查）
        p88 = self._candidate_met_payload(88, generated_at="now")
        payloads.append((88, p88, ()))
        # 89/90: 删除正式 csi / level 字段（缺失不得绕过 null 检查）
        payloads.append((89, self._candidate_met_payload(89), ("csi",)))
        payloads.append((90, self._candidate_met_payload(90), ("level",)))
        # 91: D2 工程 pending 伪装 valid + 候选分值 + 评分资格
        p91 = self._candidate_met_payload(91)
        p91["raw_gate_state"] = None
        p91["final_qualification"] = None
        m91 = gen_synthetic.metric_ok("D2", "flow_ratio",
                                      {"flow_ratio": 0.5, "unit": "1"}, 0.5, "forward")
        p91["metrics"] = [m91]
        p91["domain_sets"] = {"A": ["D2"], "V": ["D2"], "V_score": ["D2"], "critical": ["D2"]}
        payloads.append((91, p91, ()))
        # 92: D4 缺失（missing）却持有评分资格
        p92 = self._candidate_met_payload(92)
        for m in p92["metrics"]:
            if m["dim"] == "D4":
                m["state"] = "missing"
                m["scoring_eligible"] = True
                m["inmv"] = None
        payloads.append((92, p92, ()))
        # 93: V_score 成员 INMV 超过 100（不得静默钳制）
        p93 = self._candidate_met_payload(93)
        for m in p93["metrics"]:
            if m["dim"] == "D3":
                m["inmv"] = 130
        payloads.append((93, p93, ()))
        # 94: V_score 成员 INMV=null（非完整有效候选分值）
        p94 = self._candidate_met_payload(94)
        for m in p94["metrics"]:
            if m["dim"] == "D3":
                m["inmv"] = None
        payloads.append((94, p94, ()))
        # 95: status=fault 与 candidate_met 矛盾（故障窗口无评分资格）
        p95 = self._candidate_met_payload(95, status="fault")
        payloads.append((95, p95, ()))

        paths = [self.write_window(self.data_dir, "S1", "A", i, scope, p, drop=d)
                 for i, p, d in payloads]
        self.reload_repo()
        try:
            _, health = self.get("/health")
            self.assertGreaterEqual(health["corrupted_files"], 11,
                "11 组输入合同绕过载荷必须全部被入口拒绝")
            for i, _p, _d in payloads:
                code, _ = self.get(
                    f"/result/window?session_id=S1&zone_id=A&scope={scope}&index={i}")
                self.assertEqual(code, 404, f"输入合同非法窗口 index={i} 不得发布")
        finally:
            for p in paths:
                os.remove(p)
            self.reload_repo()

    def test_first_scan_high_revision_conflict_no_fallback(self) -> None:
        # B 组核心：首次扫描即出现两份同 revision 不同内容 → 冲突水位必须记录；
        # 随后删除全部高 revision 文件，低 revision 不得重新成为当前结果；
        # 仅严格更高的合法 revision 可以恢复。
        rev1 = self._write_revision_file("S1", "A", 96, 1)
        rev2a = self._write_revision_file("S1", "A", 96, 2, tag=".a")
        rev2b = self._write_revision_file("S1", "A", 96, 2, tag=".b")
        p = gen_synthetic.base_window(
            "S1", "A", gen_synthetic.SCOPE_A_ID, 96, 2,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        p["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        p["counts"]["headcount"] = 999  # 同 revision 不同内容
        with open(rev2b, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
        self.reload_repo()  # 首次扫描：rev1 可接受，但 rev2 已以冲突被观察
        try:
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=96")
            self.assertEqual(code, 500)
            self.assertIn("冲突", body["detail"])
            # 删除全部 revision 2 文件：不得回退 revision 1 冒充当前结果
            os.remove(rev2a)
            os.remove(rev2b)
            self.reload_repo()
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=96")
            self.assertEqual(code, 409, "冲突后仅剩低 revision：不得静默回退")
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 409)
            # 严格更高的合法 revision 可以恢复
            rev3 = self._write_revision_file("S1", "A", 96, 3, tag=".r3")
            try:
                self.reload_repo()
                code, body = self.get(
                    f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                    "&index=96")
                self.assertEqual(code, 200)
                self.assertEqual(body["window_id"]["revision"], 3)
            finally:
                os.remove(rev3)
        finally:
            os.remove(rev1)
            self.reload_repo()

    def test_manifest_missing_keeps_old_view(self) -> None:
        # 刷新边界：sessions.json 已登记但消失 → 刷新显式失败（ApiError），
        # 旧发布视图保留服务（区域发现仍 200），health 显式标记 last_reload_ok=False
        from server.validate import ApiError
        manifest = os.path.join(self.data_dir, "sessions.json")
        with open(manifest, "rb") as f:
            backed = f.read()
        os.remove(manifest)
        try:
            with self.assertRaises(ApiError):
                self.reload_repo()
            code, body = self.get(
                f"/zones?session_id=S1&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 200, "刷新失败必须保留旧发布视图")
            self.assertIn("A", body["zones"])
            _, health = self.get("/health")
            self.assertFalse(health["last_reload_ok"])
        finally:
            with open(manifest, "wb") as f:
                f.write(backed)
            self.reload_repo()

    def test_walk_error_marks_reload_failed(self) -> None:
        # 刷新边界：目录遍历异常统一更新刷新失败状态，不得静默留下成功假象
        from unittest import mock
        from server.validate import ApiError
        with mock.patch("server.repository.os.walk") as mwalk:
            mwalk.side_effect = OSError("模拟遍历失败")
            with self.assertRaises(ApiError) as ctx:
                self.reload_repo()
        self.assertIn("遍历失败", ctx.exception.detail)
        _, health = self.get("/health")
        self.assertFalse(health["last_reload_ok"])
        self.assertIn("遍历失败", health["last_reload_error"] or "")
        # 旧视图保留：正常窗口仍可查询
        code, _ = self.get(
            f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
            "&index=1")
        self.assertEqual(code, 200)

    # ---------- 定点收尾：旧修订冲突不得污染更高合法修订 ----------

    def test_old_revision_conflict_partial_delete_no_recovery(self) -> None:
        # 反例1：rev2 双份冲突被观察（闩锁）后仅删除其中一份，rev2 剩余唯一
        # 内容仍不得自动恢复；rev1 更不得复活冒充当前结果
        rev1 = self._write_revision_file("S1", "A", 97, 1)
        rev2a = self._write_revision_file("S1", "A", 97, 2, tag=".a")
        rev2b = self._write_revision_file("S1", "A", 97, 2, tag=".b")
        p = gen_synthetic.base_window(
            "S1", "A", gen_synthetic.SCOPE_A_ID, 97, 2,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        p["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        p["counts"]["headcount"] = 999  # 同 revision 不同内容
        with open(rev2b, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
        self.reload_repo()  # rev2 以冲突被观察 → 闩锁
        try:
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=97")
            self.assertEqual(code, 500)
            os.remove(rev2a)  # 仅删除冲突双份之一：rev2 剩唯一内容
            self.reload_repo()
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=97")
            self.assertEqual(code, 500, "同 revision 已观察冲突保留闩锁，不得恢复 rev2")
            self.assertIn("冲突", body["detail"])
            code, _ = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 500, "latest 不得退回 rev1 或恢复 rev2 冒充当前结果")
        finally:
            os.remove(rev1)
            os.remove(rev2b)
            self.reload_repo()

    def test_old_revision_conflict_with_newer_legal_revision_recovers(self) -> None:
        # 反例2：保留旧 rev2 冲突文件，直接新增唯一合法 rev3 →
        # window/latest/series 正常恢复 revision 3，rev3 不被旧冲突误闩锁
        rev1 = self._write_revision_file("S1", "A", 98, 1)
        rev2a = self._write_revision_file("S1", "A", 98, 2, tag=".a")
        rev2b = self._write_revision_file("S1", "A", 98, 2, tag=".b")
        p = gen_synthetic.base_window(
            "S1", "A", gen_synthetic.SCOPE_A_ID, 98, 2,
            gen_synthetic.CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
        p["domain_sets"] = {"A": [], "V": [], "V_score": [], "critical": []}
        p["counts"]["headcount"] = 999  # 同 revision 不同内容
        with open(rev2b, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
        rev3 = self._write_revision_file("S1", "A", 98, 3, tag=".r3")
        self.reload_repo()  # rev2 冲突文件仍在，但不得污染更高合法修订 rev3
        try:
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=98")
            self.assertEqual(code, 200, "旧修订冲突仅诊断，不得阻断更高合法修订发布")
            self.assertEqual(body["window_id"]["revision"], 3)
            code, body = self.get(
                f"/result/latest?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}")
            self.assertEqual(code, 200)
            self.assertEqual(body["window_id"]["revision"], 3)
            code, body = self.get(
                f"/series?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&metric=headcount")
            self.assertEqual(code, 200, "series 在旧修订冲突存在下仍正常恢复")
            # rev3 未被误闩锁：再次刷新发布依然稳定
            self.reload_repo()
            code, body = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=98")
            self.assertEqual(code, 200)
            self.assertEqual(body["window_id"]["revision"], 3)
        finally:
            os.remove(rev1)
            os.remove(rev2a)
            os.remove(rev2b)
            os.remove(rev3)
            self.reload_repo()

    def test_fifo_window_file_rejected_without_blocking_scan(self) -> None:
        # 刷新边界：普通窗口结果文件中的 FIFO/设备文件必须明确拒绝并隔离，
        # 绝不能 open 阻塞整个目录扫描
        if not hasattr(os, "mkfifo"):
            self.skipTest("平台不支持 mkfifo")
        d = os.path.join(self.data_dir, "S1", "A")
        fifo = os.path.join(d, "w_0099.fifo.json")
        os.mkfifo(fifo)
        try:
            self.reload_repo()  # 不得阻塞
            _, body = self.get("/health")
            self.assertGreaterEqual(body["corrupted_files"], 1,
                "FIFO 窗口文件必须被明确拒绝并登记")
            code, _ = self.get(
                f"/result/window?session_id=S1&zone_id=A&scope={gen_synthetic.SCOPE_A_ID}"
                "&index=1")
            self.assertEqual(code, 200, "扫描未被 FIFO 阻塞，正常窗口仍可查询")
        finally:
            os.remove(fifo)
            self.reload_repo()

    def test_fifo_manifest_rejected(self) -> None:
        # 刷新边界：sessions.json 存在但不是普通文件（FIFO/设备）→ 拒绝阻塞读取
        from unittest import mock
        from server.validate import ApiError
        real_isfile = os.path.isfile
        real_exists = os.path.exists

        def isfile_side(path: str) -> bool:
            if str(path).endswith("sessions.json"):
                return False
            return real_isfile(path)

        def exists_side(path: str) -> bool:
            if str(path).endswith("sessions.json"):
                return True
            return real_exists(path)

        with mock.patch("server.repository.os.path.isfile", side_effect=isfile_side), \
                mock.patch("server.repository.os.path.exists", side_effect=exists_side):
            with self.assertRaises(ApiError) as ctx:
                self.reload_repo()
        self.assertIn("普通文件", ctx.exception.detail)
        _, health = self.get("/health")
        self.assertFalse(health["last_reload_ok"])


if __name__ == "__main__":
    unittest.main()
