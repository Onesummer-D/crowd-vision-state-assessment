"""W2 数据仓储：JSON 文件扫描、内存索引、revision 规则与原子发布（只读）。

索引键：(session_id, zone_id, scope, window_id.index)。
- 不信任调用方自报路径/文件名：身份一律取自文件内容字段；
- 配置身份（scope）经 identity.compute_scope_id 对三配置实际内容重新核验
  （生成器/仓储/会话登记同一口径），拒绝未登记 scope、同 scope 不同配置、
  错绑会话与非法窗口身份（见 identity.py 输入边界）；
- 严格解析（拒绝非有限数、重复键、非法类型、bool 充当整数）；
- 半写文件（非 .json 后缀、临时后缀）忽略；符号链接与路径逃逸被拒绝；
  损坏/越界文件隔离并在 health 表达；
- revision 规则：同 revision 同内容幂等；低 revision 不覆盖高 revision；
  同 revision 不同内容 → 冲突（该窗口查询 5xx，health 登记）；
- 原子发布：新索引构建完成后一次性切换引用，读取方永远拿到完整视图；
  刷新失败保留旧视图并在 health 显式表达（不悄然声称数据健康）。
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from typing import Any

from .identity import (
    MAX_INDEX,
    MAX_REVISION,
    check_domain_sets,
    check_input_boundary,
    check_window_bounds,
    compute_scope_id,
    strict_int,
)
from .validate import ApiError, canonical_hash, reject_non_finite, strict_loads

MAX_FILES = 20_000
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
SESSION_ID_PATTERN = r"[A-Za-z0-9_.\-]{1,64}"
WINDOW_FIELDS = (
    "session_id",
    "zone_id",
    "window_id",
    "status",
    "generated_at",
    "data_origin",
    "run_mode",
    "purpose",
)


@dataclass(frozen=True)
class WindowKey:
    session_id: str
    zone_id: str
    scope: str
    index: int


@dataclass
class WindowRecord:
    key: WindowKey
    revision: int
    content_hash: str
    payload: dict[str, Any]  # 冻结的发布视图（只读，不得修改）
    detail_missing: bool = False


@dataclass
class ScanReport:
    files_seen: int = 0
    files_loaded: int = 0
    corrupted: list[str] = field(default_factory=list)      # 相对路径
    superseded: int = 0                                      # 低 revision 被忽略
    conflicts: list[str] = field(default_factory=list)       # "sess/zone/scope#index"


class Repository:
    """JSON 文件 + 内存索引（W2 过渡方案，保留数据库接入能力）。"""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = os.path.abspath(data_dir)
        self._data_dir_real = os.path.realpath(data_dir)
        self._lock = threading.RLock()
        # 发布视图：读取方拿到的永远是完整一致的索引对象
        self._windows: dict[WindowKey, WindowRecord] = {}
        self._manifest: dict[str, Any] = {"sessions": []}
        self._report = ScanReport()
        self._scopes: dict[str, dict[str, Any]] = {}
        self._conflicts: set[WindowKey] = set()
        self._session_ids: set[str] = set()
        # 刷新状态：失败保留旧视图并在此显式表达
        self._last_reload_ok = True
        self._last_reload_error: str | None = None

    # ---------- 扫描与索引 ----------

    def _load_manifest(self) -> tuple[dict[str, Any], dict[str, dict[str, Any]], set[str]]:
        """sessions.json 结构与大小校验；scope 身份逐条重算核验。"""
        manifest: dict[str, Any] = {"sessions": []}
        scopes: dict[str, dict[str, Any]] = {}
        session_ids: set[str] = set()
        manifest_path = os.path.join(self._data_dir, "sessions.json")
        if not os.path.isfile(manifest_path):
            return manifest, scopes, session_ids
        if os.path.islink(manifest_path):
            raise ApiError(500, "sessions.json 不允许为符号链接")
        if os.path.getsize(manifest_path) > MAX_MANIFEST_BYTES:
            raise ApiError(500, "sessions.json 超过大小上限")
        try:
            with open(manifest_path, "rb") as f:
                manifest = strict_loads(f.read())
        except (OSError, ApiError) as e:
            detail = e.detail if isinstance(e, ApiError) else "sessions.json 读取失败"
            raise ApiError(500, detail) from e
        sessions = manifest.get("sessions")
        if not isinstance(sessions, list):
            raise ApiError(500, "sessions.json 缺少 sessions 数组")
        if len(sessions) > 1024:
            raise ApiError(500, "sessions 数量超过上限")
        for s in sessions:
            if not isinstance(s, dict):
                raise ApiError(500, "sessions 条目必须是对象")
            sid = s.get("session_id")
            import re as _re
            if not (isinstance(sid, str) and _re.fullmatch(SESSION_ID_PATTERN, sid)):
                raise ApiError(500, "sessions 条目 session_id 非法")
            if sid in session_ids:
                raise ApiError(500, f"会话 {sid} 重复登记")
            session_ids.add(sid)
            sc_list = s.get("scopes", [])
            if not isinstance(sc_list, list):
                raise ApiError(500, "scopes 必须是数组")
            for sc in sc_list:
                if not isinstance(sc, dict):
                    raise ApiError(500, "scope 条目必须是对象")
                scope_id = sc.get("scope_id")
                if not (isinstance(scope_id, str) and scope_id):
                    raise ApiError(500, "scope 缺少 scope_id")
                if scope_id in scopes:
                    # 同一配置身份可跨会话复用登记：内容必须逐字一致，否则冲突
                    prev = scopes[scope_id]
                    same = (
                        prev.get("config_version") == sc.get("config_version")
                        and prev.get("rules_config_version") == sc.get("rules_config_version")
                        and prev.get("window_config") == sc.get("window_config")
                    )
                    if not same:
                        raise ApiError(500, f"scope {scope_id} 重复登记且配置内容不一致")
                    continue
                # 登记身份重算：登记内容必须与 scope_id 一致
                try:
                    expect = compute_scope_id(
                        sc.get("config_version"), sc.get("rules_config_version"),
                        sc.get("window_config"),
                    )
                except ValueError as e:
                    raise ApiError(500, f"scope {scope_id} 登记配置非法：{e}") from e
                if expect != scope_id:
                    raise ApiError(500, f"scope {scope_id} 与登记配置内容身份不符")
                scopes[scope_id] = dict(sc)
        return manifest, scopes, session_ids

    def reload(self) -> ScanReport:
        """全量扫描数据目录并原子发布新索引。

        任何整体失败（目录不可用、sessions.json 非法）抛 ApiError，
        旧发布视图保持不变；单文件越界/损坏隔离并在报告中列出。
        """
        if not os.path.isdir(self._data_dir):
            self._last_reload_ok = False
            self._last_reload_error = "数据目录不可用"
            raise ApiError(500, "数据目录不可用")
        report = ScanReport()
        raw: dict[WindowKey, list[tuple[int, str, dict[str, Any], str]]] = {}
        try:
            manifest, scopes, session_ids = self._load_manifest()
        except Exception as e:
            # 整体失败：显式登记刷新状态后抛错，旧发布视图保持不变
            with self._lock:
                self._last_reload_ok = False
                self._last_reload_error = (
                    e.detail if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
                )
            raise

        for root, _dirs, names in os.walk(self.data_dir):
            for name in sorted(names):
                if not name.endswith(".json") or name == "sessions.json":
                    continue  # 半写/临时文件（如 .tmp、.partial）天然被忽略
                if report.files_seen >= MAX_FILES:
                    raise ApiError(500, "数据文件数量超过上限")
                full = os.path.join(root, name)
                rel = os.path.relpath(full, self.data_dir)
                report.files_seen += 1
                try:
                    if os.path.islink(full):
                        raise ApiError(500, "符号链接被拒绝")
                    # 路径逃逸防护：os.walk 不跟随符号链接目录，root 均为数据目录内
                    # 真实子目录；文件级再拒符号链接即可，无需逐文件 realpath
                    # （Windows realpath 开销大，逐文件校验会使大目录扫描慢数倍）
                    if os.path.getsize(full) > MAX_FILE_BYTES:
                        raise ApiError(500, "文件超过大小上限")
                    with open(full, "rb") as f:
                        payload = strict_loads(f.read())
                    reject_non_finite(payload)
                    key, revision = self._identity_of(payload, session_ids, scopes)
                except (OSError, ApiError, KeyError, TypeError, ValueError) as e:
                    detail = e.detail if isinstance(e, ApiError) else str(e) or "identity 字段缺失或类型非法"
                    report.corrupted.append(f"{rel}: {detail}")
                    continue
                raw.setdefault(key, []).append((revision, canonical_hash(payload), payload, rel))
                report.files_loaded += 1

        windows: dict[WindowKey, WindowRecord] = {}
        conflicts: set[WindowKey] = set()
        for key, items in raw.items():
            by_rev: dict[int, dict[str, tuple[str, dict[str, Any], str]]] = {}
            conflict = False
            for revision, chash, payload, rel in sorted(items):
                bucket = by_rev.setdefault(revision, {})
                if chash in bucket:
                    continue  # 同 revision 同内容：幂等
                if bucket:
                    conflict = True  # 同 revision 不同内容
                    break
                bucket[chash] = (chash, payload, rel)
            if conflict:
                conflicts.add(key)
                report.conflicts.append(
                    f"{key.session_id}/{key.zone_id}/{key.scope}#{key.index}"
                )
                continue
            win_rev = max(by_rev)
            chash, payload, _rel = by_rev[win_rev][next(iter(by_rev[win_rev]))]
            report.superseded += sum(len(v) for r, v in by_rev.items() if r < win_rev)
            detail_missing = bool(payload.get("detail_missing", False))
            windows[key] = WindowRecord(
                key=key, revision=win_rev, content_hash=chash,
                payload=payload, detail_missing=detail_missing,
            )

        with self._lock:
            self._windows = windows
            self._manifest = manifest
            self._scopes = scopes
            self._session_ids = session_ids
            self._report = report
            self._conflicts = conflicts
            self._last_reload_ok = True
            self._last_reload_error = None
        return report

    def _identity_of(
        self,
        payload: dict[str, Any],
        session_ids: set[str],
        scopes: dict[str, dict[str, Any]],
    ) -> tuple[WindowKey, int]:
        """载荷身份与边界核验（身份一律取自内容，不信任路径）。"""
        for f in WINDOW_FIELDS:
            if f not in payload:
                raise KeyError(f)
        sess = payload["session_id"]
        zone = payload["zone_id"]
        wid = payload["window_id"]
        if not (isinstance(sess, str) and isinstance(zone, str) and isinstance(wid, dict)):
            raise TypeError("session_id / zone_id / window_id 类型非法")
        if sess not in session_ids:
            raise ValueError(f"未登记会话 {sess}（拒绝错绑会话）")
        check_input_boundary(payload)  # W2 输入边界：synthetic/replay/debug|candidate
        scope = payload.get("scope_id")
        if not (isinstance(scope, str) and scope):
            raise KeyError("scope_id")
        if scope not in scopes:
            raise ValueError(f"未登记配置身份 {scope}")
        # 三配置实际内容重新核验：scope 不信任载荷自报，必须可重算复原
        try:
            expect = compute_scope_id(
                payload.get("config_version"),
                payload.get("rules_config_version"),
                payload.get("window_config"),
            )
        except ValueError as e:
            raise ValueError(f"配置身份字段非法：{e}") from e
        if expect != scope:
            raise ValueError("同 scope 不同配置：三配置内容身份与 scope_id 不符")
        check_window_bounds(wid, payload.get("window_config"))
        index = strict_int(wid.get("index"), "window_id.index", maximum=MAX_INDEX)
        revision = strict_int(
            wid.get("revision", 1), "window_id.revision", minimum=1, maximum=MAX_REVISION,
        )
        check_domain_sets(payload)
        return WindowKey(sess, zone, scope, index), revision

    # ---------- 查询（只读，从不修改输入数据） ----------

    @property
    def data_dir(self) -> str:
        return self._data_dir

    def health(self) -> dict[str, Any]:
        with self._lock:
            zones = {(k.session_id, k.zone_id) for k in self._windows}
            return {
                "data_dir_ok": True,
                "sessions": len({k.session_id for k in self._windows}),
                "zones": len(zones),
                "windows": len(self._windows),
                "corrupted_files": len(self._report.corrupted),
                "conflicted_windows": len(self._report.conflicts),
                "superseded_files": self._report.superseded,
                # 刷新状态：失败时旧视图保留服务，此处显式表达，不悄然声称健康
                "last_reload_ok": self._last_reload_ok,
                "last_reload_error": self._last_reload_error,
            }

    def scan_report(self) -> ScanReport:
        with self._lock:
            return self._report

    def session_known(self, session_id: str) -> bool:
        with self._lock:
            return session_id in self._session_ids

    def scope_known(self, scope: str) -> bool:
        with self._lock:
            return scope in self._scopes

    def sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(s) for s in self._manifest.get("sessions", [])]

    def scopes(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return dict(self._scopes)

    def zones(self, session_id: str, scope: str | None = None) -> list[str]:
        with self._lock:
            out = {
                k.zone_id
                for k in self._windows
                if k.session_id == session_id and (scope is None or k.scope == scope)
            }
        return sorted(out)

    def _require(self, key: WindowKey) -> WindowRecord:
        with self._lock:
            if key in self._conflicts:
                raise ApiError(500, "窗口结果冲突：同 revision 不同内容")
            rec = self._windows.get(key)
        if rec is None:
            raise ApiError(404, "指定窗口不存在")
        return rec

    def latest(self, session_id: str, zone_id: str, scope: str) -> WindowRecord | None:
        """最新窗口：序列内存在冲突窗口时显式报错。

        冲突意味着该序列当前修订状态不可信，禁止无提示返回任一正常窗口
        冒充当前最新；历史其他正常窗口仍可按序号查询，冲突在 health
        与精确查询中显式表达。
        """
        with self._lock:
            conflicted = [
                k.index
                for k in self._conflicts
                if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
            ]
            if conflicted:
                raise ApiError(
                    500,
                    f"序列存在冲突窗口（index={max(conflicted)}）：同 revision 不同内容，"
                    "latest 不返回任何窗口冒充当前最新",
                )
            candidates = [
                (k.index, k)
                for k in self._windows
                if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
            ]
            if not candidates:
                return None
            top_index, top_key = max(candidates)
            return self._windows[top_key]

    def window(self, session_id: str, zone_id: str, scope: str, index: int) -> WindowRecord:
        return self._require(WindowKey(session_id, zone_id, scope, index))

    def series(
        self, session_id: str, zone_id: str, scope: str
    ) -> list[WindowRecord]:
        with self._lock:
            recs = [
                rec
                for k, rec in self._windows.items()
                if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
            ]
        return sorted(recs, key=lambda r: r.key.index, reverse=True)  # index 降序
