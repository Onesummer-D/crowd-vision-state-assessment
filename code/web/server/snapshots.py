"""W2 固定查询快照：不透明 token、冻结 revision 内容、TTL/数量/字节上限。

- 首次 /series 请求不传 snapshot → 生成 token 并冻结当前查询结果
  （深拷贝当时各窗口的 index/revision/内容指纹与序列值）；
- 后续请求原样回传 → 核验身份（session/zone/scope/metric/from/to），
  offset/limit 仅定位页位置，不属于筛选身份；
- 分页期间新窗口插入或旧窗口 revision 更新，不得改变已定快照；
- 新查询（不带 token）永远看到当前有效结果；
- TTL、数量上限、字节预算与主动清理，禁止无限增长。
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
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


@dataclass
class Snapshot:
    token: str
    identity: SeriesIdentity
    created_at: float
    points: list[FrozenPoint]

    @property
    def bytes_approx(self) -> int:
        return 64 + sum(len(p.content_hash) + 64 for p in self.points)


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

    def _evict_locked(self) -> None:
        now = time.monotonic()
        expired = [t for t, s in self._snaps.items() if now - s.created_at > self._ttl]
        for t in expired:
            del self._snaps[t]
        while len(self._snaps) > self._max_count:
            oldest = min(self._snaps, key=lambda t: self._snaps[t].created_at)
            del self._snaps[oldest]
        while sum(s.bytes_approx for s in self._snaps.values()) > self._max_bytes and self._snaps:
            oldest = min(self._snaps, key=lambda t: self._snaps[t].created_at)
            del self._snaps[oldest]

    def create(self, identity: SeriesIdentity, points: list[FrozenPoint]) -> Snapshot:
        with self._lock:
            self._evict_locked()
            snap = Snapshot(
                token=secrets.token_hex(16),
                identity=identity,
                created_at=time.monotonic(),
                points=points,
            )
            self._snaps[snap.token] = snap
            return snap

    def resolve(
        self, token: str | None, identity: SeriesIdentity
    ) -> Snapshot | None:
        """无 token → 返回 None（调用方应创建新快照）；有 token → 核验身份。"""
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

    def stats(self) -> dict[str, Any]:
        with self._lock:
            self._evict_locked()
            return {
                "active": len(self._snaps),
                "ttl_sec": self._ttl,
                "max_count": self._max_count,
                "max_bytes": self._max_bytes,
            }
