"""W2 本地只读 HTTP 服务入口（Python 3.11+ 标准库，零第三方依赖）。

职责：七个只读 GET 端点 + 同源静态资源托管。
不做：任何写操作、评分计算、外网请求。默认仅监听 127.0.0.1。

启动（开发/联调）：
    python -m code.web.server.app --data code/web/fixtures/server-data \\
        --dist code/web/frontend/dist --port 8000
局域网访问须显式加 --host 0.0.0.0（不默认开放）。
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .repository import Repository, WindowRecord
from .snapshots import FrozenPoint, SeriesIdentity, SnapshotManager
from .validate import (
    ApiError,
    optional_str,
    parse_index,
    parse_offset_limit,
    require_str,
    fault_body,
)

SERIES_METRICS = ("headcount", "peak_density", "csi", "level", "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8")
MAX_URL = 4096
MAX_CONCURRENT_REQUESTS = 32
REQUEST_TIMEOUT_SEC = 30
STARTED_AT = time.time()


def _series_point(rec: WindowRecord, metric: str) -> dict[str, Any]:
    p = rec.payload
    wid = p["window_id"]
    m: dict[str, Any] = {
        "index": wid["index"],
        "revision": rec.revision,
        "start_ts": wid.get("start_ts"),
        "end_ts": wid.get("end_ts"),
        "generated_at": p.get("generated_at"),
        "status": p.get("status"),
        "value": None,
        # W2 合成扩展字段（人数/峰值密度为 synthetic 演示来源，
        # 非 v0.3 签认 metric，M7 接入时人数来源需与算法侧确认）：
        "headcount": None,
        "peak_density": None,
    }
    counts = p.get("counts")
    if isinstance(counts, dict):
        m["headcount"] = counts.get("headcount")
        m["peak_density"] = counts.get("peak_density")
    if metric in ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"):
        for d in p.get("metrics", []) + p.get("diagnostics", []):
            if isinstance(d, dict) and d.get("dim") == metric:
                m["value"] = d.get("inmv")
    elif metric == "headcount":
        m["value"] = m["headcount"]
    elif metric == "peak_density":
        m["value"] = m["peak_density"]
    else:  # csi / level：正式评分未开通，恒 null
        m["value"] = None
    return m


class Handler(BaseHTTPRequestHandler):
    server_version = "crowdvision-w2/0.1"
    protocol_version = "HTTP/1.1"

    # ---------- 基础设施 ----------

    @property
    def repo(self) -> Repository:
        return self.server.repo  # type: ignore[attr-defined]

    @property
    def snaps(self) -> SnapshotManager:
        return self.server.snaps  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: Any) -> None:
        if os.environ.get("W2_ACCESS_LOG"):
            super().log_message(fmt, *args)

    def setup(self) -> None:
        super().setup()
        # 请求超时：慢/挂死连接不得永久占用并发额度
        self.connection.settimeout(REQUEST_TIMEOUT_SEC)

    def _send_json(self, code: int, body: dict[str, Any]) -> None:
        blob = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(blob)

    def _params(self) -> dict[str, str]:
        raw = urlparse(self.path)
        if len(self.path) > MAX_URL:
            raise ApiError(400, "请求 URL 过长")
        pairs = parse_qs(raw.query, keep_blank_values=True)
        dup = [k for k, v in pairs.items() if len(v) > 1]
        if dup:
            raise ApiError(400, f"重复查询参数：{'/'.join(sorted(dup))}")
        return {k: v[0] for k, v in pairs.items()}

    def _scope_of(self, params: dict[str, str]) -> str:
        return require_str(params, "scope", pattern=r"[A-Za-z0-9_.\-]{1,64}")

    def _window_view(self, rec: WindowRecord) -> dict[str, Any]:
        """发布视图：窗口载荷原样透传（服务不计算、不改写结果）。"""
        return rec.payload

    def do_GET(self) -> None:  # noqa: N802
        # 并发上限由 _BoundedThreadingHTTPServer.process_request 在创建线程前
        # 有界接入（超限即 503）；这里不再二次获取信号量，避免双重占用额度。
        self._do_GET_inner()

    def _do_GET_inner(self) -> None:
        try:
            path = urlparse(self.path).path
            if "%" in path:
                raise ApiError(404, "路径不存在")  # 编码路径一律拒绝，杜绝解码逃逸
            if path.startswith("/api/") or path in (
                "/sessions", "/zones", "/result/latest", "/result/window",
                "/series", "/quality/latest", "/health",
            ):
                self._route_api(path)
            else:
                self._route_static(path)
        except ApiError as e:
            self._send_json(e.code, fault_body(e.detail, time.time()))
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass
        except Exception as e:  # 兜底：不泄漏内部细节
            try:
                self._send_json(500, fault_body(f"服务内部错误: {type(e).__name__}", time.time()))
            except Exception:
                pass

    # ---------- API 路由 ----------

    def _check_no_data_snapshot(self, params: dict[str, str], sid: str, zid: str, scope: str) -> None:
        """no_data 路径同样核验所提供 token 的实际适用范围（session/zone/scope 绑定）。

        原非空冻结视图当前变为无数据 → 409（结果不可用，不得表达为合法空）；
        合法空快照（冻结时即为空）仍可表达 no_data。
        """
        token = optional_str(params, "snapshot")
        if token is not None:
            snap = self.snaps.get_applicable(token, sid, zid, scope)
            if snap.points:
                raise ApiError(
                    409,
                    "snapshot 冻结视图非空，但当前窗口已无数据（结果不可用，不得静默 no_data）",
                )

    def _route_api(self, path: str) -> None:
        params = self._params()
        if path in ("/health", "/api/health"):
            h = self.repo.health()
            h.update(self.snaps.stats())
            h["uptime_s"] = round(time.time() - STARTED_AT, 3)
            self._send_json(200, {"status": "ok", **h})
            return
        if path in ("/sessions", "/api/sessions"):
            self._send_json(200, {"status": "ok", "sessions": self.repo.sessions()})
            return
        if path in ("/zones", "/api/zones"):
            sid = require_str(params, "session_id", pattern=r"[A-Za-z0-9_.\-]{1,64}")
            scope = optional_str(params, "scope")
            if not self.repo.session_known(sid):
                raise ApiError(404, "未知会话")
            if scope is not None:
                if not self.repo.scope_known(scope):
                    raise ApiError(404, "未知配置身份（scope）")
                if not self.repo.scope_bound(sid, scope):
                    raise ApiError(404, "配置身份未在该会话登记（禁止跨会话借用）")
            zones = self.repo.zones(sid, scope)
            return self._send_json(200, {
                "status": "ok",
                "identity": {"session_id": sid, "scope": scope},
                "scope_identity": self.repo.scope_identity(scope) if scope else None,
                "zones": zones,
            })
        if path in ("/result/latest", "/api/result/latest"):
            sid, zid, scope = self._triple(params)
            self._require_target(sid, zid, scope)
            rec = self.repo.latest(sid, zid, scope)
            if rec is None:
                self._check_no_data_snapshot(params, sid, zid, scope)
                return self._send_json(200, {
                    "status": "no_data",
                    "identity": {"session_id": sid, "zone_id": zid, "scope": scope},
                    "scope_identity": self.repo.scope_identity(scope),
                    "detail": "该区域当前作用域无结果窗口",
                })
            self._check_snapshot_applicability(params, sid, zid, scope, rec=rec)
            return self._send_json(200, self._window_view(rec))
        if path in ("/result/window", "/api/result/window"):
            sid, zid, scope = self._triple(params)
            self._require_target(sid, zid, scope)
            index = parse_index(params)
            # 携带 snapshot 的请求：先核验 token 适用范围与冻结视图成员资格，
            # 再查现行结果（空视图/不在冻结视图 → 结构化 409，而非 404/500）
            token = optional_str(params, "snapshot")
            if token is not None:
                snap = self.snaps.get_applicable(token, sid, zid, scope)
                if not snap.points:
                    raise ApiError(409, "snapshot 冻结视图为空，无法定位窗口")
                if not any(p.index == index for p in snap.points):
                    raise ApiError(409, "指定窗口不在该 snapshot 冻结视图内")
            rec = self.repo.window(sid, zid, scope, index)
            self._check_snapshot_applicability(params, sid, zid, scope, rec=rec, index=index)
            return self._send_json(200, self._window_view(rec))
        if path in ("/series", "/api/series"):
            return self._series(params)
        if path in ("/quality/latest", "/api/quality/latest"):
            sid, zid, scope = self._triple(params)
            self._require_target(sid, zid, scope)
            rec = self.repo.latest(sid, zid, scope)
            if rec is None:
                self._check_no_data_snapshot(params, sid, zid, scope)
                return self._send_json(200, {
                    "status": "no_data",
                    "identity": {"session_id": sid, "zone_id": zid, "scope": scope},
                    "scope_identity": self.repo.scope_identity(scope),
                    "detail": "该区域当前作用域无结果窗口",
                })
            self._check_snapshot_applicability(params, sid, zid, scope, rec=rec)
            quality = rec.payload.get("quality")
            calib = quality.get("calibration") if isinstance(quality, dict) else None
            return self._send_json(200, {
                "status": "ok",
                "identity": {"session_id": sid, "zone_id": zid, "scope": scope},
                "scope_identity": self.repo.scope_identity(scope),
                "window_id": rec.payload.get("window_id"),
                "window_status": rec.payload.get("status"),
                "quality": quality,
                "quality_reason": calib.get("reason") if isinstance(calib, dict) else None,
            })
        raise ApiError(404, "未知端点")

    def _require_target(self, sid: str, zid: str, scope: str) -> None:
        """资源存在性合同（全部以 manifest 登记为准，不由现存文件推断）：
        - 未知 session / 未登记区域 / 未登记或跨会话借用的 scope → 404；
        - 已知区域在合法配置下无结果 → 200/no_data（由各端点表达）；
        - 已知窗口损坏 / 冲突 / 修订删除 → 服务异常（5xx/409），不静默回退。
        """
        if not self.repo.session_known(sid):
            raise ApiError(404, "未知会话")
        if not self.repo.scope_known(scope):
            raise ApiError(404, "未知配置身份（scope）")
        if not self.repo.scope_bound(sid, scope):
            raise ApiError(404, "配置身份未在该会话登记（禁止跨会话借用）")
        if not self.repo.zone_known(sid, zid):
            raise ApiError(404, "未知区域（会话未登记该区域身份）")

    def _triple(self, params: dict[str, str]) -> tuple[str, str, str]:
        sid = require_str(params, "session_id", pattern=r"[A-Za-z0-9_.\-]{1,64}")
        zid = require_str(params, "zone_id", pattern=r"[A-Za-z0-9_.\-]{1,64}")
        return sid, zid, self._scope_of(params)

    def _check_snapshot_applicability(
        self,
        params: dict[str, str],
        sid: str,
        zid: str,
        scope: str,
        *,
        rec: WindowRecord,
        index: int | None = None,
    ) -> None:
        """非分页端点 snapshot 可选：核验 token 适用范围与冻结内容一致性。

        - token 必须存在且绑定同一 session/zone/scope（分页身份不属本端点判定）；
        - latest：冻结视图中该区域的最新窗口内容指纹必须与现行一致；
        - 指定窗口：必须存在于冻结视图且内容指纹一致（否则 409）。
        """
        token = optional_str(params, "snapshot")
        if token is None:
            return
        snap = self.snaps.get_applicable(token, sid, zid, scope)
        if not snap.points:
            raise ApiError(409, "snapshot 冻结视图为空，无法定位窗口")
        if index is None:
            pt = max(snap.points, key=lambda p: p.index)
        else:
            pt = next((p for p in snap.points if p.index == index), None)
            if pt is None:
                raise ApiError(409, "指定窗口不在该 snapshot 冻结视图内")
        if pt.content_hash != rec.content_hash:
            raise ApiError(409, "结果已在 snapshot 冻结后修订（revision 内容变化）")

    def _parse_ts(self, params: dict[str, str], name: str) -> float | None:
        raw = optional_str(params, name)
        if raw is None:
            return None
        try:
            v = float(raw)
        except ValueError as e:
            raise ApiError(400, f"参数 {name} 必须是数值") from e
        if not (0 <= v <= 1e12):
            raise ApiError(400, f"参数 {name} 超出范围")
        return v

    def _series(self, params: dict[str, str]) -> None:
        sid, zid, scope = self._triple(params)
        self._require_target(sid, zid, scope)
        metric = require_str(params, "metric")
        if metric not in SERIES_METRICS:
            raise ApiError(400, f"metric 必须是 { '/'.join(SERIES_METRICS) } 之一")
        from_ts = self._parse_ts(params, "from")
        to_ts = self._parse_ts(params, "to")
        if from_ts is not None and to_ts is not None and from_ts > to_ts:
            raise ApiError(400, "from 不得大于 to")
        offset, limit = parse_offset_limit(params)
        token = optional_str(params, "snapshot")
        identity = SeriesIdentity(sid, zid, scope, metric, from_ts, to_ts)

        # 序列级冲突/修订删除不得静默缺点：显式 5xx/409。
        # 异常检查与快照创建必须基于同一发布视图（一次加锁取回）。
        problems, recs = self.repo.series_view(sid, zid, scope)
        if problems["conflicted"]:
            raise ApiError(
                500,
                f"series 序列存在冲突窗口（index={max(problems['conflicted'])}）："
                "同 revision 不同内容，不静默缺点",
            )
        if problems["unavailable"]:
            raise ApiError(
                409,
                f"series 序列存在修订已删除窗口（index={max(problems['unavailable'])}）："
                "不静默缺点",
            )

        def _point_in_range(point: dict[str, Any]) -> bool:
            # start_ts=0 是合法边界值，不得被 `or -1` 排除；
            # 带筛选时 start_ts 缺失的点不满足条件（保持 null 语义）
            st = point.get("start_ts")
            if from_ts is not None and (st is None or st < from_ts):
                return False
            if to_ts is not None and (st is None or st > to_ts):
                return False
            return True

        snap = self.snaps.resolve(token, identity)
        if snap is None:
            # 过滤后冻结：冻结成员资格即筛选范围，token 不得越界查询
            # 被 from/to 排除的窗口（等效严格适用范围校验）
            frozen = [
                FrozenPoint(
                    index=r.key.index,
                    revision=r.revision,
                    content_hash=r.content_hash,
                    point=point,
                )
                for r in recs
                if _point_in_range(point := _series_point(r, metric))
            ]
            snap = self.snaps.create(identity, frozen)

        pts = [p.point for p in snap.points]
        page = pts[offset:offset + limit]
        self._send_json(200, {
            "status": "ok",
            "identity": {
                "session_id": sid, "zone_id": zid, "scope": scope,
                "metric": metric, "from": from_ts, "to": to_ts,
            },
            "scope_identity": self.repo.scope_identity(scope),
            "snapshot": snap.token,
            "snapshot_points": len(snap.points),
            "metric_origin": "synthetic_extension" if metric in ("headcount", "peak_density") else "contract",
            "total": len(pts),
            "offset": offset,
            "limit": limit,
            "points": page,
        })

    # ---------- 静态资源 ----------

    def _route_static(self, path: str) -> None:
        root = self.server.dist_root  # type: ignore[attr-defined]
        if root is None:
            raise ApiError(404, "静态资源目录未配置")
        rel = path.lstrip("/") or "index.html"
        # 解码后的规范化 + 路径穿越防护：必须落在白名单根目录内
        full = os.path.realpath(os.path.join(root, rel))
        root_real = os.path.realpath(root)
        if full != root_real and not full.startswith(root_real + os.sep):
            raise ApiError(404, "路径不存在")
        if not os.path.isfile(full):
            # SPA 回退：仅对无后缀路径回退 index.html；回退后重新校验真实路径
            if "." not in os.path.basename(rel):
                full = os.path.join(root_real, "index.html")
                full_real = os.path.realpath(full)
                if full_real != root_real and not full_real.startswith(root_real + os.sep):
                    raise ApiError(404, "资源不存在")
                if not os.path.isfile(full):
                    raise ApiError(404, "资源不存在")
            else:
                raise ApiError(404, "资源不存在")
        size = os.path.getsize(full)
        if size > 64 * 1024 * 1024:
            raise ApiError(404, "资源不存在")
        mime = {
            ".html": "text/html; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".png": "image/png", ".svg": "image/svg+xml",
            ".json": "application/json; charset=utf-8",
            ".woff2": "font/woff2", ".ico": "image/x-icon",
        }.get(os.path.splitext(full)[1].lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(full, "rb") as f:
            self.wfile.write(f.read())


class _BoundedThreadingHTTPServer(ThreadingHTTPServer):
    """轻量有界接入：在创建处理线程之前先获取并发许可。

    ThreadingHTTPServer 默认对每个连接无界创建线程；这里在 process_request
    阶段（尚未 spawn 线程）即尝试获取信号量，超限连接立即 503 并关闭，
    避免慢客户端先占满线程资源。Handler 内的信号量等待保留为第二道防线。
    """

    def process_request(self, request: Any, client_address: Any) -> None:
        sem: threading.BoundedSemaphore = self.request_semaphore  # type: ignore[attr-defined]
        if not sem.acquire(blocking=False):
            body = json.dumps(
                fault_body("服务繁忙：请求并发超过上限", time.time()),
                ensure_ascii=False,
            ).encode("utf-8")
            try:
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Type: application/json; charset=utf-8\r\n"
                    + f"Content-Length: {len(body)}\r\n".encode("ascii")
                    + b"Cache-Control: no-store\r\nConnection: close\r\n\r\n"
                    + body
                )
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            sem.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        sem: threading.BoundedSemaphore = self.request_semaphore  # type: ignore[attr-defined]
        try:
            super().process_request_thread(request, client_address)
        finally:
            sem.release()


def build_server(
    data_dir: str,
    dist_dir: str | None = None,
    host: str = "127.0.0.1",
    port: int = 8000,
    snapshot_ttl: float = 300.0,
) -> ThreadingHTTPServer:
    repo = Repository(data_dir)
    repo.reload()
    httpd = _BoundedThreadingHTTPServer((host, port), Handler)
    httpd.repo = repo  # type: ignore[attr-defined]
    httpd.snaps = SnapshotManager(ttl_sec=snapshot_ttl)  # type: ignore[attr-defined]
    httpd.dist_root = os.path.abspath(dist_dir) if dist_dir else None  # type: ignore[attr-defined]
    httpd.request_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT_REQUESTS)  # type: ignore[attr-defined]
    return httpd


def main() -> None:
    ap = argparse.ArgumentParser(description="W2 本地只读 HTTP 服务（synthetic/debug）")
    ap.add_argument("--data", required=True, help="结果 JSON 数据目录")
    ap.add_argument("--dist", default=None, help="前端构建产物目录（可选，同源托管）")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址（默认仅本地；局域网须显式 0.0.0.0）")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--snapshot-ttl", type=float, default=300.0)
    args = ap.parse_args()
    httpd = build_server(args.data, args.dist, args.host, args.port, args.snapshot_ttl)
    print(f"W2 服务已启动 http://{args.host}:{args.port}/ （只读，synthetic/debug）")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
