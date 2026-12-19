"""W2 数据仓储：JSON 文件扫描、内存索引、revision 规则与原子发布（只读）。

索引键：(session_id, zone_id, scope, window_id.index)。
- 不信任调用方自报路径/文件名：身份一律取自文件内容字段；
- 严格解析（拒绝非有限数、重复键、非法类型）；
- 半写文件（非 .json 后缀、临时后缀）忽略；损坏文件隔离并在 health 表达；
- revision 规则：同 revision 同内容幂等；低 revision 不覆盖高 revision；
  同 revision 不同内容 → 冲突（该窗口查询 5xx，health 登记）；
- 原子发布：新索引构建完成后一次性切换引用，读取方永远拿到完整视图。
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from typing import Any

from .validate import ApiError, canonical_hash, reject_non_finite, strict_loads

MAX_FILES = 20_000
MAX_FILE_BYTES = 5 * 1024 * 1024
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
METRIC_DIMS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8")
VALID_STATUSES = ("ok", "not_evaluable", "no_data", "fault")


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
        self._lock = threading.RLock()
        # 发布视图：读取方拿到的永远是完整一致的索引对象
        self._windows: dict[WindowKey, WindowRecord] = {}
        self._manifest: dict[str, Any] = {"sessions": []}
        self._report = ScanReport()
        self._scopes: dict[str, dict[str, Any]] = {}
        self._conflicts: set[WindowKey] = set()

    # ---------- 扫描与索引 ----------

    def reload(self) -> ScanReport:
        """全量扫描数据目录并原子发布新索引。"""
        if not os.path.isdir(self._data_dir):
            raise ApiError(500, "数据目录不可用")
        report = ScanReport()
        raw: dict[WindowKey, list[tuple[int, str, dict[str, Any], str]]] = {}
        manifest: dict[str, Any] = {"sessions": []}
        scopes: dict[str, dict[str, Any]] = {}

        manifest_path = os.path.join(self._data_dir, "sessions.json")
        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, "rb") as f:
                    manifest = strict_loads(f.read())
            except (OSError, ApiError) as e:
                detail = e.detail if isinstance(e, ApiError) else "sessions.json 读取失败"
                raise ApiError(500, detail) from e
            for s in manifest.get("sessions", []):
                for sc in s.get("scopes", []):
                    scopes[sc["scope_id"]] = sc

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
                    if os.path.getsize(full) > MAX_FILE_BYTES:
                        raise ApiError(500, "文件超过大小上限")
                    with open(full, "rb") as f:
                        payload = strict_loads(f.read())
                    reject_non_finite(payload)
                    key, revision = self._identity_of(payload, rel)
                except (OSError, ApiError, KeyError, TypeError) as e:
                    detail = e.detail if isinstance(e, ApiError) else "identity 字段缺失或类型非法"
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
            self._report = report
            self._conflicts = conflicts
        return report

    def _identity_of(self, payload: dict[str, Any], rel: str) -> tuple[WindowKey, int]:
        for f in WINDOW_FIELDS:
            if f not in payload:
                raise KeyError(f)
        sess = payload["session_id"]
        zone = payload["zone_id"]
        wid = payload["window_id"]
        status = payload["status"]
        if not (isinstance(sess, str) and isinstance(zone, str) and isinstance(wid, dict)):
            raise TypeError
        if status not in VALID_STATUSES:
            raise TypeError("status 非法")
        index = wid.get("index")
        revision = wid.get("revision", 1)
        if not (isinstance(index, int) and isinstance(revision, int)):
            raise TypeError
        scope = payload.get("scope_id")
        if not isinstance(scope, str) or not scope:
            raise KeyError("scope_id")
        if payload.get("data_origin") not in ("synthetic", "authorized"):
            raise TypeError("data_origin 非法")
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
            }

    def scan_report(self) -> ScanReport:
        with self._lock:
            return self._report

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
        with self._lock:
            # 冲突窗口不进入候选：zone 内单个窗口冲突不得毒化 latest；
            # 该窗口的按序号查询仍返回 500（冲突显式可见）
            candidates = [
                (k.index, rec)
                for k, rec in self._windows.items()
                if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
            ]
        if not candidates:
            return None
        return max(candidates, key=lambda t: t[0])[1]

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
