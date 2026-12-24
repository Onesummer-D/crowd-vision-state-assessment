"""W2 固定查询快照：不透明 token、冻结 revision 内容、TTL/数量/字节上限。

- 首次 /series 请求不传 snapshot → 生成 token 并冻结当前查询结果
  （深拷贝当时各窗口的 index/revision/内容指纹与序列值）；
- 后续请求原样回传 → 核验身份（session/zone/scope/metric/from/to），
  offset/limit 仅定位页位置，不属于筛选身份；
- 非分页端点携带 snapshot：按 token 实际适用范围核验（见 get_applicable）；
- 分页期间新窗口插入或旧窗口 revision 更新，不得改变已定快照；
- 新查询（不带 token）永远看到当前有效结果；
- TTL、数量上限、可核验的序列化字节预算（按 point 实际内容计算，
  插入后即控额）、单快照超限拒绝、并发创建安全与主动清理。
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any

from .validate import ApiError


@dataclass(frozen=True)
class SeriesIdentity:
    session_id: str
    zone_id: str
    scope: str
    metric: str
    from_ts: float | None
    to_ts: float | None


@dataclass
class FrozenPoint:
    index: int
    revision: int
    content_hash: str
    point: dict[str, Any]  # 序列点值（深拷贝）

    def serialized_bytes(self) -> int:
        blob = json.dumps(self.point, ensure_ascii=False, separators=(",", ":"))
        return len(blob.encode("utf-8")) + len(self.content_hash) + 32


@dataclass
class Snapshot:
    token: str
    identity: SeriesIdentity
    created_at: float
    points: list[FrozenPoint]
    bytes_actual: int = 0

    @property
    def bytes_approx(self) -> int:
        # 兼容旧调用：返回创建时核算的实际序列化字节数
        return self.bytes_actual


class SnapshotManager:
    def __init__(
        self,
        ttl_sec: float = 300.0,
        max_count: int = 64,
        max_bytes: int = 32 * 1024 * 1024,
    ) -> None:
        self._ttl = ttl_sec
        self._max_count = max_count
        self._max_bytes = max_bytes
        self._lock = threading.RLock()
        self._snaps: dict[str, Snapshot] = {}

    @staticmethod
    def _bytes_of(points: list[FrozenPoint]) -> int:
        """可核验的序列化字节预算：按各 point 实际内容计算。"""
        return 128 + sum(p.serialized_bytes() for p in points)

    def _evict_locked(self, keep: str | None = None) -> None:
        """过期、超量、超字节清理；keep（刚创建者）永不被预算驱逐。"""
        now = time.monotonic()
        expired = [t for t, s in self._snaps.items() if now - s.created_at > self._ttl]
        for t in expired:
            del self._snaps[t]
        while len(self._snaps) > self._max_count:
            candidates = [t for t in self._snaps if t != keep]
            if not candidates:
                break
            del self._snaps[min(candidates, key=lambda t: self._snaps[t].created_at)]
        while (
            sum(s.bytes_actual for s in self._snaps.values()) > self._max_bytes
            and self._snaps
        ):
            candidates = [t for t in self._snaps if t != keep]
            if not candidates:
                break
            del self._snaps[min(candidates, key=lambda t: self._snaps[t].created_at)]

    def create(self, identity: SeriesIdentity, points: list[FrozenPoint]) -> Snapshot:
        with self._lock:
            snap_bytes = self._bytes_of(points)
            if snap_bytes > self._max_bytes:
                raise ApiError(
                    413,
                    f"单快照超出字节预算（{snap_bytes} > {self._max_bytes}），"
                    "请缩小查询范围（from/to 或 limit）",
                )
            self._evict_locked()
            snap = Snapshot(
                token=secrets.token_hex(16),
                identity=identity,
                created_at=time.monotonic(),
                points=points,
                bytes_actual=snap_bytes,
            )
            self._snaps[snap.token] = snap
            # 插入后即时控额：驱逐其他旧快照，但不动刚创建者
            self._evict_locked(keep=snap.token)
            return snap

    def resolve(
        self, token: str | None, identity: SeriesIdentity
    ) -> Snapshot | None:
        """无 token → 返回 None（调用方应创建新快照）；有 token → 全量核验身份。"""
        if token is None:
            return None
        with self._lock:
            self._evict_locked()
            snap = self._snaps.get(token)
            if snap is None:
                raise ApiError(409, "snapshot 失效或不存在")
            if snap.identity != identity:
                raise ApiError(409, "snapshot 与当前查询身份不匹配")
            return snap

    def get_applicable(
        self, token: str, session_id: str, zone_id: str, scope: str
    ) -> Snapshot:
        """非分页端点适用范围核验：token 必须存在且绑定同一 session/zone/scope。

        分页身份（metric/from/to）不属于本端点的适用范围判定；
        窗口内容一致性由调用方按冻结点内容指纹比对。
        """
        with self._lock:
            self._evict_locked()
            snap = self._snaps.get(token)
            if snap is None:
                raise ApiError(409, "snapshot 失效或不存在")
            ident = snap.identity
            if (ident.session_id, ident.zone_id, ident.scope) != (
                session_id, zone_id, scope,
            ):
                raise ApiError(
                    409,
                    "snapshot 适用范围与请求身份不符（session/zone/scope）",
                )
            return snap

    def stats(self) -> dict[str, Any]:
        with self._lock:
            self._evict_locked()
            return {
                "active": len(self._snaps),
                "ttl_sec": self._ttl,
                "max_count": self._max_count,
                "max_bytes": self._max_bytes,
                "bytes_total": sum(s.bytes_actual for s in self._snaps.values()),
            }
