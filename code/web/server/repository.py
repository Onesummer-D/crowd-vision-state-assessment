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
    check_qualification,
    check_window_bounds,
    compute_scope_id,
    strict_int,
)
from .validate import ApiError, canonical_hash, reject_non_finite, strict_loads

MAX_FILES = 20_000
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
SESSION_ID_PATTERN = r"[A-Za-z0-9_.\-]{1,64}"
ZONE_ID_PATTERN = r"[A-Za-z0-9_.\-]{1,64}"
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
        # manifest 登记的会话 → 区域 / 配置身份绑定（不再由现存文件推断）
        self._session_zones: dict[str, list[str]] = {}
        self._session_scopes: dict[str, set[str]] = {}
        # scope 级区域清单（可选）：(session, scope) → 该配置身份下实际有结果的区域
        self._session_scope_zones: dict[tuple[str, str], list[str]] = {}
        # revision 水位：进程内已观察窗口身份 → (最高 revision, 对应该 revision 的
        # 内容指纹；指纹 None 表示该 revision 曾以冲突内容被观察——冲突闩锁，
        # 同 revision 旧内容不得自动恢复，仅接受严格更高的合法 revision)。
        # 删除/损坏已知最高 revision 后，低 revision 不得重新成为当前结果；
        # 同 revision 两次刷新间内容被替换 → 冲突（显式不可用）。
        self._watermark: dict[WindowKey, tuple[int, str | None]] = {}
        self._unavailable: set[WindowKey] = set()
        # 刷新串行化：水位/冲突/发布视图统一提交，禁止并发 reload 交错
        self._reload_lock = threading.Lock()
        # 数据目录健康（区别于服务进程健康）
        self._data_dir_ok = True
        # 刷新状态：失败保留旧视图并在此显式表达
        self._last_reload_ok = True
        self._last_reload_error: str | None = None

    # ---------- 扫描与索引 ----------

    def _load_manifest(self) -> tuple[
        dict[str, Any],
        dict[str, dict[str, Any]],
        dict[str, list[str]],
        dict[str, set[str]],
        dict[tuple[str, str], list[str]],
    ]:
        """sessions.json 结构与大小校验；scope 身份逐条重算核验。

        同时建立会话 → 登记区域、会话 → 登记配置身份的绑定关系：
        区域与 scope 均不再由现存正常文件推断，禁止跨会话借用配置身份。
        scope 条目可携带可选 zones：该配置身份下实际产出了结果的区域清单
        （区域发现按配置身份区分，窄于会话级默认清单）。
        """
        import re as _re

        manifest: dict[str, Any] = {"sessions": []}
        scopes: dict[str, dict[str, Any]] = {}
        session_zones: dict[str, list[str]] = {}
        session_scopes: dict[str, set[str]] = {}
        session_scope_zones: dict[tuple[str, str], list[str]] = {}
        session_ids: set[str] = set()
        manifest_path = os.path.join(self._data_dir, "sessions.json")
        if not os.path.isfile(manifest_path):
            if os.path.exists(manifest_path):
                raise ApiError(
                    500, "sessions.json 不是普通文件（可能是 FIFO/设备），拒绝阻塞读取"
                )
            if self._session_ids:
                # 已登记会话清单消失：不得静默发布空登记结构（旧视图保留，
                # 刷新显式失败，由 reload 统一标记 last_reload_ok=False）
                raise ApiError(
                    500, "sessions.json 已登记但消失：保留旧发布视图并显式标记刷新失败"
                )
            # 首次加载且无登记：合法空起始状态
            return manifest, scopes, session_zones, session_scopes, session_scope_zones
        if os.path.islink(manifest_path):
            raise ApiError(500, "sessions.json 不允许为符号链接")
        # 有界读取：不依赖 getsize（防 TOCTOU 换大文件），超限即拒绝
        try:
            manifest = strict_loads(self._read_bounded(manifest_path, MAX_MANIFEST_BYTES))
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
            if not (isinstance(sid, str) and _re.fullmatch(SESSION_ID_PATTERN, sid)):
                raise ApiError(500, "sessions 条目 session_id 非法")
            if sid in session_ids:
                raise ApiError(500, f"会话 {sid} 重复登记")
            session_ids.add(sid)
            # 登记区域：manifest 显式声明，不得仅由现存正常文件推断
            zones_raw = s.get("zones", [])
            if not (isinstance(zones_raw, list) and len(zones_raw) <= 256):
                raise ApiError(500, "zones 必须是数组（≤256）")
            zones: list[str] = []
            for z in zones_raw:
                if not (isinstance(z, str) and _re.fullmatch(ZONE_ID_PATTERN, z)):
                    raise ApiError(500, f"会话 {sid} 登记区域身份非法")
                if z in zones:
                    raise ApiError(500, f"会话 {sid} 区域 {z} 重复登记")
                zones.append(z)
            session_zones[sid] = zones
            sc_list = s.get("scopes", [])
            if not isinstance(sc_list, list):
                raise ApiError(500, "scopes 必须是数组")
            bound: set[str] = set()
            for sc in sc_list:
                if not isinstance(sc, dict):
                    raise ApiError(500, "scope 条目必须是对象")
                scope_id = sc.get("scope_id")
                if not (isinstance(scope_id, str) and scope_id):
                    raise ApiError(500, "scope 缺少 scope_id")
                if scope_id in bound:
                    raise ApiError(500, f"会话 {sid} 重复登记 scope {scope_id}")
                bound.add(scope_id)
                # scope 级可选区域清单：该配置身份下实际产出了结果的区域
                sc_zones_raw = sc.get("zones")
                if sc_zones_raw is not None:
                    if not (isinstance(sc_zones_raw, list) and len(sc_zones_raw) <= 256):
                        raise ApiError(500, "scope 的 zones 必须是数组（≤256）")
                    sc_zones: list[str] = []
                    for z in sc_zones_raw:
                        if not (isinstance(z, str) and _re.fullmatch(ZONE_ID_PATTERN, z)):
                            raise ApiError(500, f"scope {scope_id} 登记区域身份非法")
                        if z in sc_zones:
                            raise ApiError(500, f"scope {scope_id} 区域 {z} 重复登记")
                        sc_zones.append(z)
                    # 必须是该会话登记区域的子集（不得借其他会话/未登记身份）
                    if not set(sc_zones).issubset(set(zones)):
                        raise ApiError(500, f"scope {scope_id} 区域清单超出会话 {sid} 登记范围")
                    session_scope_zones[(sid, scope_id)] = sc_zones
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
            session_scopes[sid] = bound
        return manifest, scopes, session_zones, session_scopes, session_scope_zones

    @staticmethod
    def _read_bounded(path: str, limit: int) -> bytes:
        """有界读取：不依赖读取前 getsize（防 TOCTOU 换大文件），超限即拒绝。"""
        chunks: list[bytes] = []
        total = 0
        with open(path, "rb") as f:
            while True:
                chunk = f.read(min(64 * 1024, limit + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
                if total > limit:
                    raise ApiError(500, "文件超过大小上限")
        return b"".join(chunks)

    def reload(self) -> ScanReport:
        """全量扫描数据目录并原子发布新索引（串行化，统一提交）。

        任何整体失败（目录不可用、sessions.json 非法、目录遍历错误）抛
        ApiError，旧发布视图保持不变并显式标记刷新失败；单文件越界/损坏
        隔离并在报告中列出。revision 水位跨刷新保留：删除/损坏已知最高
        revision 后低 revision 不得重新成为当前结果；同 revision 两次刷新
        间内容被替换视为冲突（显式不可用，见 _require）。
        """
        with self._reload_lock:
            return self._reload_locked()

    def _reload_locked(self) -> ScanReport:
        self._data_dir_ok = os.path.isdir(self._data_dir)
        if not self._data_dir_ok:
            self._last_reload_ok = False
            self._last_reload_error = "数据目录不可用"
            raise ApiError(500, "数据目录不可用")
        report = ScanReport()
        raw: dict[WindowKey, list[tuple[int, str, dict[str, Any], str]]] = {}
        try:
            manifest, scopes, session_zones, session_scopes, session_scope_zones = (
                self._load_manifest()
            )
        except Exception as e:
            # 整体失败：显式登记刷新状态后抛错，旧发布视图保持不变
            with self._lock:
                self._last_reload_ok = False
                self._last_reload_error = (
                    e.detail if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
                )
            raise

        def _walk_error(e: OSError) -> None:
            # 目录遍历错误不得静默遗漏：显式失败，旧视图保留
            raise ApiError(500, f"数据目录遍历失败: {e.strerror or type(e).__name__}")

        try:
            for root, _dirs, names in os.walk(self.data_dir, onerror=_walk_error):
                # 子目录真实路径校验：符号链接目录不得逃逸数据根（walk 默认不跟随，
                # 此处再作显式防护，防平台差异）
                if os.path.realpath(root) != self._data_dir_real and not os.path.realpath(
                    root
                ).startswith(self._data_dir_real + os.sep):
                    raise ApiError(500, "数据目录子路径越界")
                for name in sorted(names):
                    if not name.endswith(".json") or name == "sessions.json":
                        continue  # 半写/临时文件（如 .tmp、.partial）天然被忽略
                    if report.files_seen >= MAX_FILES:
                        raise ApiError(
                            500, f"数据文件数量超过上限 {MAX_FILES}（已见 {report.files_seen}）"
                        )
                    full = os.path.join(root, name)
                    rel = os.path.relpath(full, self.data_dir)
                    report.files_seen += 1
                    try:
                        if os.path.islink(full):
                            raise ApiError(500, "符号链接被拒绝")
                        if not os.path.isfile(full):
                            # FIFO/设备等非正常文件：明确拒绝并隔离，绝不打开
                            # 读取（open 阻塞会卡死整个扫描）
                            raise ApiError(500, "非正常文件（FIFO/设备），拒绝阻塞读取")
                        payload = strict_loads(self._read_bounded(full, MAX_FILE_BYTES))
                        reject_non_finite(payload)
                        key, revision = self._identity_of(
                            payload, scopes=scopes,
                            session_zones=session_zones, session_scopes=session_scopes,
                            session_scope_zones=session_scope_zones,
                        )
                    except (OSError, ApiError, KeyError, TypeError, ValueError) as e:
                        detail = e.detail if isinstance(e, ApiError) else str(e) or "identity 字段缺失或类型非法"
                        report.corrupted.append(f"{rel}: {detail}")
                        continue
                    raw.setdefault(key, []).append((revision, canonical_hash(payload), payload, rel))
                    report.files_loaded += 1
        except Exception as e:
            # 目录遍历/扫描异常统一显式登记刷新失败（旧发布视图保留），
            # 不得留下“发布成功但扫描半途失败”的中间状态
            with self._lock:
                self._last_reload_ok = False
                self._last_reload_error = (
                    e.detail if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
                )
            if isinstance(e, ApiError):
                raise
            raise ApiError(500, f"数据目录扫描失败: {self._last_reload_error}") from e

        windows: dict[WindowKey, WindowRecord] = {}
        unavailable: set[WindowKey] = set()
        conflicts: set[WindowKey] = set()
        for key, items in raw.items():
            by_rev: dict[int, dict[str, tuple[str, dict[str, Any], str]]] = {}
            rev_conflicts: set[int] = set()
            observed_rev = max(t[0] for t in items)
            # 明确排序键：绝不比较载荷字典本身
            for revision, chash, payload, rel in sorted(items, key=lambda t: (t[0], t[1])):
                bucket = by_rev.setdefault(revision, {})
                if chash in bucket:
                    continue  # 同 revision 同内容：幂等
                if bucket:
                    # 同 revision 不同内容：记录为该修订内部冲突，继续扫描。
                    # 旧修订冲突仅作诊断，不得中断更高修订的观察。
                    rev_conflicts.add(revision)
                    continue
                bucket[chash] = (chash, payload, rel)
            prev = self._watermark.get(key)
            top_rev = max(by_rev)
            # 诊断：非最高观察修订的内部冲突仅保留信息，不得污染更高合法修订
            for r in sorted(rev_conflicts):
                if r != top_rev:
                    report.conflicts.append(
                        f"{key.session_id}/{key.zone_id}/{key.scope}#{key.index}"
                        f"（旧修订 {r} 同 revision 不同内容，仅诊断）"
                    )
            if top_rev in rev_conflicts:
                # 当前发布冲突只由最高合法观察修订的内容集合决定
                conflicts.add(key)
                report.conflicts.append(
                    f"{key.session_id}/{key.zone_id}/{key.scope}#{key.index}"
                    "（最高观察修订同 revision 不同内容）"
                )
                # 关键：冲突同样推进观察水位（指纹 None = 冲突闩锁）。否则冲突后
                # 直接删除高 revision 文件，低 revision 会重新被接受（旧修订回退
                # 冒充当前结果）。仅在观察到不低于已知水位的 revision 时推进。
                if prev is None or observed_rev >= prev[0]:
                    self._watermark[key] = (observed_rev, None)
                continue
            win_rev = top_rev  # 当前发布只取最高合法观察修订
            chash, payload, _rel = by_rev[win_rev][next(iter(by_rev[win_rev]))]
            report.superseded += sum(len(v) for r, v in by_rev.items() if r < win_rev)
            # revision 身份水位：与已观察的 (最高 revision, 内容指纹) 对账
            if prev is not None:
                prev_rev, prev_hash = prev
                if win_rev < prev_rev:
                    # 已知最高 revision 文件全部删除/损坏，仅剩低 revision：
                    # 低 revision 不得重新成为当前结果（禁止 latest 静默回退）
                    unavailable.add(key)
                    report.superseded += 1
                    continue
                if win_rev == prev_rev and prev_hash is None:
                    # 冲突闩锁：该 revision 曾以冲突内容被观察，同 revision 的
                    # 旧内容不得自动恢复，等待严格更高的合法 revision
                    conflicts.add(key)
                    report.conflicts.append(
                        f"{key.session_id}/{key.zone_id}/{key.scope}#{key.index}"
                        "（冲突未解除：同 revision 未恢复唯一内容）"
                    )
                    continue
                if win_rev == prev_rev and chash != prev_hash:
                    # 同一 revision 两次刷新之间被替换为不同内容：按冲突显式不可用
                    # 并闩锁该 revision（恢复原内容同样不得自动通过）
                    conflicts.add(key)
                    report.conflicts.append(
                        f"{key.session_id}/{key.zone_id}/{key.scope}#{key.index}"
                        "（同 revision 跨刷新内容替换）"
                    )
                    self._watermark[key] = (win_rev, None)
                    continue
            self._watermark[key] = (win_rev, chash)
            detail_missing = bool(payload.get("detail_missing", False))
            windows[key] = WindowRecord(
                key=key, revision=win_rev, content_hash=chash,
                payload=payload, detail_missing=detail_missing,
            )

        # 已从成功解析集合整体消失的已知窗口（全部文件删除/损坏）：
        # 不得静默当作无数据，显式不可用（latest/series 409，不静默回退）
        for key in self._watermark:
            if key not in raw and key not in conflicts and key not in unavailable:
                unavailable.add(key)
                report.superseded += 1

        with self._lock:
            self._windows = windows
            self._manifest = manifest
            self._scopes = scopes
            self._session_zones = session_zones
            self._session_scopes = session_scopes
            self._session_scope_zones = session_scope_zones
            self._session_ids = set(session_zones)
            self._report = report
            self._conflicts = conflicts
            self._unavailable = unavailable
            self._last_reload_ok = True
            self._last_reload_error = None
        return report

    def _identity_of(
        self,
        payload: dict[str, Any],
        scopes: dict[str, dict[str, Any]],
        session_zones: dict[str, list[str]],
        session_scopes: dict[str, set[str]],
        session_scope_zones: dict[tuple[str, str], list[str]] | None = None,
    ) -> tuple[WindowKey, int]:
        """载荷身份与边界核验（身份一律取自内容，不信任路径）。

        会话 / 区域 / 配置身份必须均在 manifest 登记且绑定一致：
        - 未登记会话、未登记区域 → 非法载荷（隔离）；
        - scope 未在该会话登记（如仅在 S1 登记的 scope B 被 S2 使用）
          → 错绑（隔离）；
        - scope 登记了身份级区域清单（如配置 B 仅登记 A）时，该 scope 下
          出现未登记区域的结果文件 → 越界载荷（隔离），不得悄悄载入后
          在发现视图中隐藏；
        - 三配置实际内容必须可重算复原为 scope_id（同 scope 不同内容 → 隔离）。
        """
        for f in WINDOW_FIELDS:
            if f not in payload:
                raise KeyError(f)
        sess = payload["session_id"]
        zone = payload["zone_id"]
        wid = payload["window_id"]
        if not (isinstance(sess, str) and isinstance(zone, str) and isinstance(wid, dict)):
            raise TypeError("session_id / zone_id / window_id 类型非法")
        if sess not in session_zones:
            raise ValueError(f"未登记会话 {sess}（拒绝错绑会话）")
        if zone not in session_zones[sess]:
            raise ValueError(f"会话 {sess} 未登记区域 {zone}（拒绝未登记区域身份）")
        check_input_boundary(payload)  # W2 输入边界：synthetic/replay/debug|candidate
        scope = payload.get("scope_id")
        if not (isinstance(scope, str) and scope):
            raise KeyError("scope_id")
        if scope not in scopes:
            raise ValueError(f"未登记配置身份 {scope}")
        if scope not in session_scopes.get(sess, set()):
            raise ValueError(f"配置身份 {scope} 未在会话 {sess} 登记（禁止跨会话借用）")
        # scope 身份级区域清单：仅登记 A 的配置身份下出现 B 的结果文件 → 越界拒绝
        if session_scope_zones is not None:
            scoped = session_scope_zones.get((sess, scope))
            if scoped is not None and zone not in scoped:
                raise ValueError(
                    f"越界载荷：区域 {zone} 不在配置身份 {scope} 的登记区域清单内"
                    "（该身份仅登记：{'/'.join(scoped)}）"
                )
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
        check_qualification(payload)  # 仓储入口资格校验（生成器自检不替代）
        return WindowKey(sess, zone, scope, index), revision

    # ---------- 查询（只读，从不修改输入数据） ----------

    @property
    def data_dir(self) -> str:
        return self._data_dir

    def health(self) -> dict[str, Any]:
        with self._lock:
            zones = {(k.session_id, k.zone_id) for k in self._windows}
            return {
                "data_dir_ok": self._data_dir_ok,
                "sessions": len({k.session_id for k in self._windows}),
                "zones": len(zones),
                "zones_registered": sum(len(v) for v in self._session_zones.values()),
                "windows": len(self._windows),
                "corrupted_files": len(self._report.corrupted),
                "conflicted_windows": len(self._report.conflicts),
                "unavailable_windows": len(self._unavailable),
                "superseded_files": self._report.superseded,
                # 刷新状态：失败时旧视图保留服务，此处显式表达，不悄然声称健康
                "last_reload_ok": self._last_reload_ok,
                "last_reload_error": self._last_reload_error,
            }

    def scan_report(self) -> ScanReport:
        with self._lock:
            return self._report

    def reset_watermark(self) -> None:
        """清空进程内修订水位（用例隔离/维护操作）：不改动已发布视图。

        水位是进程内观察状态，测试间写删文件产生的已观察身份不得跨用例
        污染；生产进程正常使用无需调用。
        """
        with self._reload_lock:
            self._watermark.clear()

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
        """manifest 登记区域（不由现存正常文件推断）。

        scope 条目携带可选 zones 时，区域发现按该配置身份返回其清单
        （该身份下实际产出了结果的区域，必须是会话级登记区域的子集）；
        否则回落到会话级默认清单。已知区域在合法配置下无结果 → 查询侧
        200/no_data；未被该身份发现的区域不进入该身份视图。
        """
        with self._lock:
            if scope is not None:
                scoped = self._session_scope_zones.get((session_id, scope))
                if scoped is not None:
                    return list(scoped)
            return list(self._session_zones.get(session_id, []))

    def zone_known(self, session_id: str, zone_id: str) -> bool:
        with self._lock:
            return zone_id in self._session_zones.get(session_id, [])

    def scope_bound(self, session_id: str, scope: str) -> bool:
        with self._lock:
            return scope in self._session_scopes.get(session_id, set())

    def scope_identity(self, scope: str) -> dict[str, Any] | None:
        """已登记配置身份的回显（config 三元组），供端点完整回显。"""
        with self._lock:
            meta = self._scopes.get(scope)
            if meta is None:
                return None
            return {
                "scope_id": scope,
                "config_version": meta.get("config_version"),
                "rules_config_version": meta.get("rules_config_version"),
                "window_config": meta.get("window_config"),
            }

    def sequence_problems(self, session_id: str, zone_id: str, scope: str) -> dict[str, list[int]]:
        """序列级异常：冲突窗口与水位不可用窗口（latest/series 显式失败，不静默缺点）。"""
        with self._lock:
            return {
                "conflicted": sorted(
                    k.index for k in self._conflicts
                    if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
                ),
                "unavailable": sorted(
                    k.index for k in self._unavailable
                    if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
                ),
            }

    def _require(self, key: WindowKey) -> WindowRecord:
        with self._lock:
            if key in self._conflicts:
                raise ApiError(500, "窗口结果冲突：同 revision 不同内容")
            if key in self._unavailable:
                raise ApiError(
                    409,
                    "窗口当前修订已被删除：低 revision 不得重新成为当前结果（显式不可用）",
                )
            rec = self._windows.get(key)
        if rec is None:
            raise ApiError(404, "指定窗口不存在")
        return rec

    def latest(self, session_id: str, zone_id: str, scope: str) -> WindowRecord | None:
        """最新窗口：序列内存在冲突或水位不可用窗口时显式报错。

        冲突/删除高 revision 意味着该序列当前修订状态不可信，禁止无提示
        返回任一正常窗口冒充当前最新；历史其他正常窗口仍可按序号查询，
        异常在 health 与精确查询中显式表达。
        """
        with self._lock:
            problems = self.sequence_problems(session_id, zone_id, scope)
            if problems["conflicted"]:
                raise ApiError(
                    500,
                    f"序列存在冲突窗口（index={max(problems['conflicted'])}）："
                    "同 revision 不同内容，latest 不返回任何窗口冒充当前最新",
                )
            if problems["unavailable"]:
                raise ApiError(
                    409,
                    f"序列存在修订已删除窗口（index={max(problems['unavailable'])}）："
                    "latest 不返回旧修订冒充当前最新",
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

    def series_view(
        self, session_id: str, zone_id: str, scope: str
    ) -> tuple[dict[str, list[int]], list[WindowRecord]]:
        """同一发布视图下的序列异常检查 + 序列内容（一次加锁，禁止二者间 reload 穿插）。"""
        with self._lock:
            problems = {
                "conflicted": sorted(
                    k.index for k in self._conflicts
                    if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
                ),
                "unavailable": sorted(
                    k.index for k in self._unavailable
                    if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
                ),
            }
            recs = sorted(
                (
                    rec
                    for k, rec in self._windows.items()
                    if k.session_id == session_id and k.zone_id == zone_id and k.scope == scope
                ),
                key=lambda r: r.key.index,
                reverse=True,
            )
        return problems, recs
