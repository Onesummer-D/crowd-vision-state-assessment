/**
 * HTTP provider：v0.3 本地只读服务的消费实现（W2）。
 *
 * 纪律（沿 PR #27 身份核验 + W2 任务书）：
 * - 每个响应逐项核验回显身份（session / zone / scope），不符即抛错，绝不静默；
 * - HTTP 失败禁止回退 fixture：服务不可用时页面必须可见报错；
 * - 不做归一化/评分计算，仅做字段映射（见 httpMapping.ts）；
 * - history() 自动使用固定快照 token 翻页（offset/limit 不属于快照身份）；
 * - qualityReport 在 v0.3 区域级合同上合并为会话视图：逐区域统计窗口状态，
 *   不虚构跨区域统计；可选 zoneId 限定单区域；
 * - devices()：v0.3 无设备信息来源，返回空（页面显示为空/未知）。
 */
import type {
  DeviceInfo,
  HistoryPoint,
  QualityIssue,
  QualityReport,
  SessionMeta,
} from '../types/domain'
import type { DataProvider, WindowFetchResult } from './types'
import {
  indexOfWindowId,
  isEmptyPayload,
  mapPoint,
  mapWindow,
} from './httpMapping'

const PAGE_SIZE = 500

/** 配置身份三元组（scope → 已登记 config_version / rules_config_version / window_config） */
interface ScopeMeta {
  configVersion: string
  rulesConfigVersion: string
  windowConfig: Record<string, unknown>
}

/** 规范化深比较（键排序后 JSON 相等），用于 window_config 内容身份对账 */
function canonicalEqual(a: unknown, b: unknown): boolean {
  const canon = (v: unknown): string => {
    if (Array.isArray(v)) return `[${v.map(canon).join(',')}]`
    if (v !== null && typeof v === 'object') {
      const o = v as Record<string, unknown>
      return `{${Object.keys(o).sort().map((k) => `${JSON.stringify(k)}:${canon(o[k])}`).join(',')}}`
    }
    return JSON.stringify(v) ?? 'null'
  }
  return canon(a) === canon(b)
}

/** 非 2xx 服务错误（连接/HTTP 层）：调用方可据此与业务故障区分 */
export class ServiceError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
    this.name = 'ServiceError'
  }
}

interface SessionPayload {
  session_id?: string
  label?: string
  recorded_at?: string
  note?: string
  scopes?: {
    scope_id?: string
    config_version?: string
    rules_config_version?: string
    window_config?: Record<string, unknown>
  }[]
}

export class HttpProvider implements DataProvider {
  readonly kind = 'http' as const

  /** 会话 → 可用 scope 列表（来自 /sessions） */
  private scopesBySession = new Map<string, string[]>()
  /** scope → 已登记配置身份三元组（v0.3 /sessions 必须携带；缺失视为不合规服务端） */
  private scopeMetaById = new Map<string, ScopeMeta | null>()
  /** 按会话记忆的配置身份选择：S1/scope B → S2 → S1 往返不丢失各自身份 */
  private scopeBySession = new Map<string, string>()
  /** 窗口 revision 水位：已核验身份窗口 → 已观察最高 revision。
   *  陈旧响应（revision 低于水位）一律拒绝；仅在整体验证与映射通过后提交，
   *  防止半验证状态污染水位。键含 scope：切换配置身份后旧 scope 水位不串扰。 */
  private windowRevWatermark = new Map<string, number>()

  constructor(
    private baseUrl: string = '',
    private fetchImpl: typeof fetch = (...args) => fetch(...args),
  ) {}

  /** 当前 scope：该会话已选身份优先，否则取该会话第一个并记忆 */
  private scopeOf(sessionId: string): string {
    const scopes = this.scopesBySession.get(sessionId) ?? []
    const chosen = this.scopeBySession.get(sessionId)
    if (chosen && scopes.includes(chosen)) return chosen
    if (scopes.length > 0) {
      this.scopeBySession.set(sessionId, scopes[0])
      return scopes[0]
    }
    throw new Error(`会话 ${sessionId} 无可用配置身份（scope）`)
  }

  /** 会话当前生效的配置身份（供全局状态同步，避免 UI 与 provider 不一致） */
  currentScope(sessionId: string): string | null {
    try {
      return this.scopeOf(sessionId)
    } catch {
      return null
    }
  }

  /** 会话的可用配置身份列表（供顶栏切换） */
  async listScopes(sessionId: string): Promise<string[]> {
    if (this.scopesBySession.size === 0) await this.listSessions()
    const scopes = this.scopesBySession.get(sessionId) ?? []
    if (scopes.length === 0) throw new Error(`会话 ${sessionId} 无可用配置身份（scope）`)
    return [...scopes]
  }

  /** 显式选择配置身份：仅允许该会话已登记的身份，否则抛错 */
  async selectScope(sessionId: string, scopeId: string): Promise<void> {
    const scopes = await this.listScopes(sessionId)
    if (!scopes.includes(scopeId)) {
      throw new Error(
        `配置身份 ${scopeId} 不属于会话 ${sessionId}（可用：${scopes.join(' / ')}）`,
      )
    }
    this.scopeBySession.set(sessionId, scopeId)
  }

  private async getJson(path: string): Promise<Record<string, unknown>> {
    let resp: Response
    try {
      resp = await this.fetchImpl(`${this.baseUrl}${path}`, { method: 'GET' })
    } catch (e) {
      throw new ServiceError(
        `本地服务连接失败：${e instanceof Error ? e.message : String(e)}`, 0,
      )
    }
    let body: Record<string, unknown>
    try {
      body = (await resp.json()) as Record<string, unknown>
    } catch {
      throw new ServiceError(`本地服务返回非 JSON（HTTP ${resp.status}）`, resp.status)
    }
    if (!resp.ok) {
      const detail = typeof body.detail === 'string' ? body.detail : `HTTP ${resp.status}`
      throw new ServiceError(`服务错误（HTTP ${resp.status}）：${detail}`, resp.status)
    }
    // 200 + status=fault：服务端错误包为 {status, detail, at}（无窗口身份字段）；
    // 窗口载荷的第四态 fault 自带 session_id/window_id，是合法业务结果，不得混淆
    if (body.status === 'fault' && body.session_id === undefined &&
        body.window_id === undefined) {
      const detail = typeof body.detail === 'string' ? body.detail : '业务故障'
      throw new Error(`服务业务故障（HTTP ${resp.status}）：${detail}`)
    }
    return body
  }

  /** 可预期的合同错误（409 修订冲突等）：有界重查的依据 */
  private static isConflict(e: unknown): boolean {
    return e instanceof ServiceError && e.status === 409
  }

  /** 载荷身份核验：session/zone/scope 必须与请求一致（服务端透传不改写） */
  private verifyIdentity(
    body: Record<string, unknown>,
    sessionId: string,
    zoneId: string,
    scope: string,
  ): void {
    if (body.session_id !== sessionId || body.zone_id !== zoneId ||
        body.scope_id !== scope) {
      throw new Error(
        `身份核验失败：请求 ${sessionId}/${zoneId}/${scope}，` +
        `返回 ${String(body.session_id)}/${String(body.zone_id)}/${String(body.scope_id)}`,
      )
    }
  }

  /** 已登记配置身份三元组：缺失（服务端不合规）即拒绝，不做默认推断 */
  private metaOf(scope: string): ScopeMeta {
    const meta = this.scopeMetaById.get(scope)
    if (meta === undefined) {
      throw new Error(`配置身份 ${scope} 元数据缺失：/sessions 未登记三元组，已拒绝`)
    }
    if (meta === null) {
      throw new Error(`配置身份 ${scope} 元数据不完整（缺 config/rules/window_config），已拒绝`)
    }
    return meta
  }

  /** 窗口载荷顶层三配置字段必须与已登记身份逐字一致（内容身份对账） */
  private verifyPayloadConfig(p: Record<string, unknown>, scope: string): void {
    const meta = this.metaOf(scope)
    if (p.config_version !== meta.configVersion ||
        p.rules_config_version !== meta.rulesConfigVersion ||
        !canonicalEqual(p.window_config ?? null, meta.windowConfig)) {
      throw new Error(
        `配置身份不符：请求 scope=${scope}（登记 ${meta.configVersion}/` +
        `${meta.rulesConfigVersion}），载荷返回 ${String(p.config_version)}/` +
        `${String(p.rules_config_version)}，已拒绝`,
      )
    }
  }

  /** 端点 scope_identity 回显核验（zones/series/quality）：四元组（scope_id + 三元组）一致 */
  private verifyScopeIdentityEcho(
    body: Record<string, unknown>,
    scope: string,
    endpoint: string,
  ): void {
    const echo = body.scope_identity
    const e = (echo ?? null) as {
      scope_id?: unknown
      config_version?: unknown
      rules_config_version?: unknown
      window_config?: unknown
    } | null
    if (!e || e.scope_id !== scope) {
      throw new Error(`${endpoint} 响应缺少 scope_identity 或与请求不符，已拒绝`)
    }
    const meta = this.metaOf(scope)
    if (e.config_version !== meta.configVersion ||
        e.rules_config_version !== meta.rulesConfigVersion ||
        !canonicalEqual(e.window_config ?? null, meta.windowConfig)) {
      throw new Error(`${endpoint} 响应 scope_identity 配置身份回显与登记不符，已拒绝`)
    }
  }

  async listSessions(): Promise<SessionMeta[]> {
    const body = await this.getJson('/sessions')
    const list = (body.sessions as SessionPayload[] | undefined) ?? []
    this.scopesBySession.clear()
    this.scopeMetaById.clear()
    const out: SessionMeta[] = []
    for (const s of list) {
      if (!s.session_id) continue
      const scopes = (s.scopes ?? [])
        .map((sc) => sc.scope_id)
        .filter((x): x is string => typeof x === 'string' && x.length > 0)
      this.scopesBySession.set(s.session_id, scopes)
      // 配置身份三元组逐 scope 登记（v0.3 合同）：缺任一字段记 null（fail-closed）
      for (const sc of s.scopes ?? []) {
        if (!sc.scope_id) continue
        const complete =
          typeof sc.config_version === 'string' &&
          typeof sc.rules_config_version === 'string' &&
          sc.window_config !== null && typeof sc.window_config === 'object'
        this.scopeMetaById.set(
          sc.scope_id,
          complete
            ? {
                configVersion: sc.config_version as string,
                rulesConfigVersion: sc.rules_config_version as string,
                windowConfig: sc.window_config as Record<string, unknown>,
              }
            : null,
        )
      }
      out.push({
        sessionId: s.session_id,
        label: s.label ?? s.session_id,
        recordedAt: s.recorded_at ?? '—',
        note: `${s.note ?? ''}（scope：${scopes.join(' / ') || '无'}）`.trim(),
      })
    }
    if (out.length === 0) throw new Error('服务未返回任何会话')
    return out
  }

  async listZones(sessionId: string): Promise<string[]> {
    return this.fetchZones(sessionId, this.scopeOf(sessionId))
  }

  /** 区域发现：scope 由调用方显式固定（qualityReport 必须钉住循环外解析的身份，
   *  防止多次异步写入之间配置身份被切换导致区域清单与统计身份不一致） */
  private async fetchZones(sessionId: string, scope: string): Promise<string[]> {
    const body = await this.getJson(
      `/zones?session_id=${encodeURIComponent(sessionId)}&scope=${encodeURIComponent(scope)}`,
    )
    const ident = (body.identity ?? {}) as { session_id?: string; scope?: string }
    if (ident.session_id !== sessionId || ident.scope !== scope) {
      throw new Error('zones 响应身份与请求不符，已拒绝')
    }
    this.verifyScopeIdentityEcho(body, scope, 'zones')
    return ((body.zones as string[] | undefined) ?? []).filter(
      (z): z is string => typeof z === 'string',
    )
  }

  /** 窗口边界时间身份核验：帧/时间基与末次观测字段必须显式给出且自洽
   *  （服务端已强制 frame/fps 口径，此处防止错绑/半写载荷进入视图） */
  private verifyWindowId(body: Record<string, unknown>, scope: string): void {
    const wid = (body.window_id ?? null) as Record<string, unknown> | null
    if (!wid) throw new Error('窗口载荷缺少 window_id，已拒绝')
    const rev = wid.revision
    if (typeof rev !== 'number' || !Number.isInteger(rev) || rev < 1) {
      throw new Error(`窗口 revision 非法：${String(rev)}（须为正整数），已拒绝`)
    }
    const idx = wid.index
    if (typeof idx !== 'number' || !Number.isInteger(idx) || idx < 0) {
      throw new Error(`窗口 index 非法：${String(idx)}（须为非负整数），已拒绝`)
    }
    for (const key of ['frame_start', 'frame_end', 'start_ts', 'end_ts'] as const) {
      if (wid[key] === null || wid[key] === undefined) {
        throw new Error(`window_id.${key} 缺失（边界时间身份必须显式给出），已拒绝`)
      }
    }
    const fs = wid.frame_start as number
    const fe = wid.frame_end as number
    if (!Number.isInteger(fs) || !Number.isInteger(fe) || fe < fs) {
      throw new Error(`窗口帧边界非法：frame_start=${String(fs)} frame_end=${String(fe)}，已拒绝`)
    }
    const st = wid.start_ts as number
    const et = wid.end_ts as number
    if (!Number.isFinite(st) || !Number.isFinite(et) || et < st) {
      throw new Error(`窗口时间边界非法：start_ts=${String(st)} end_ts=${String(et)}，已拒绝`)
    }
    // 时间基必须显式声明为视频相对（frame/fps 口径），缺失/其他口径即拒
    if (body.time_basis !== 'video_relative') {
      throw new Error(
        `窗口 time_basis=${String(body.time_basis)}（必须为 video_relative），已拒绝`,
      )
    }
    // 已登记 W/S/fps 对账：帧边界与序号、窗口长度及 frame/fps 时间戳必须自洽
    const meta = this.metaOf(scope)
    const wc = meta.windowConfig as {
      window_frames?: unknown; step_frames?: unknown; fps?: unknown
    }
    const wf = wc.window_frames
    const sf = wc.step_frames
    const fps = wc.fps
    if (!Number.isInteger(wf) || (wf as number) <= 0 ||
        !Number.isInteger(sf) || (sf as number) <= 0 ||
        !Number.isFinite(fps) || (fps as number) <= 0) {
      throw new Error(
        `已登记 window_config 非法（window_frames=${String(wf)} step_frames=${String(sf)}` +
        ` fps=${String(fps)}），无法核验窗口边界身份，已拒绝`,
      )
    }
    if (fs !== idx * (sf as number)) {
      throw new Error(
        `frame_start=${fs} 与已登记 step_frames=${String(sf)} 不符（应为 index×step=${idx * (sf as number)}），已拒绝`,
      )
    }
    if (fe - fs + 1 !== wf) {
      throw new Error(
        `窗口帧数 ${fe - fs + 1} 与已登记 window_frames=${String(wf)} 不符，已拒绝`,
      )
    }
    if (Math.abs(st - fs / (fps as number)) > 1e-3 ||
        Math.abs(et - fe / (fps as number)) > 1e-3) {
      throw new Error('start_ts/end_ts 与 frame/fps 时间基不一致（边界时间身份错绑），已拒绝')
    }
    const lvf = wid.last_valid_frame
    const lvt = wid.last_valid_ts
    if ((lvf === null || lvf === undefined) !== (lvt === null || lvt === undefined)) {
      throw new Error('last_valid_frame / last_valid_ts 必须成对出现（单侧缺失即拒），已拒绝')
    }
    if (lvf !== null && lvf !== undefined) {
      if (!Number.isInteger(lvf) || (lvf as number) < fs || (lvf as number) > fe) {
        throw new Error(
          `last_valid_frame=${String(lvf)} 越出窗口闭区间 [${fs}, ${fe}]，已拒绝`,
        )
      }
      if (Math.abs((lvt as number) - (lvf as number) / (fps as number)) > 1e-3) {
        throw new Error('last_valid_ts 与 last_valid_frame/fps 不一致（末次观测时间身份错绑），已拒绝')
      }
    }
  }

  private async fetchWindow(
    sessionId: string, zoneId: string, index: number | null,
  ): Promise<WindowFetchResult> {
    const scope = this.scopeOf(sessionId)
    const q = `session_id=${encodeURIComponent(sessionId)}` +
      `&zone_id=${encodeURIComponent(zoneId)}&scope=${encodeURIComponent(scope)}` +
      (index === null ? '' : `&index=${index}`)
    const body = await this.getJson(`/result/${index === null ? 'latest' : 'window'}?${q}`)
    if (isEmptyPayload(body)) {
      // 200/no_data 是合法业务空结果：核验回显身份后以联合结果的 no_data 分支返回，
      // 绝不抛普通 Error（合法无数据区域不得进入错误处理路径，四态分离）。
      // 合法 no_data 同样核验配置身份回显，不得跳过。
      const ndIdent = (body.identity ?? {}) as { session_id?: string; zone_id?: string; scope?: string }
      if (ndIdent.session_id !== sessionId || ndIdent.zone_id !== zoneId ||
          ndIdent.scope !== scope) {
        throw new Error('no_data 响应身份与请求不符，已拒绝')
      }
      this.verifyScopeIdentityEcho(body, scope, 'result/no_data')
      return { kind: 'no_data', sessionId, zoneId, scopeId: scope }
    }
    this.verifyIdentity(body, sessionId, zoneId, scope)
    // 三配置身份内容对账：载荷顶层 config 三元组必须与已登记 scope 一致
    this.verifyPayloadConfig(body, scope)
    // 窗口边界时间身份核验（revision/index/帧边界/时间基/末次观测成对）
    this.verifyWindowId(body, scope)
    // 指定窗口请求：回显序号必须与请求一致（防 A/B 响应互换类错配）
    const echoIndex = (body.window_id as { index?: unknown }).index
    if (index !== null && echoIndex !== index) {
      throw new Error(
        `窗口序号回显不符：请求 index=${index}，返回 ${String(echoIndex)}，已拒绝`,
      )
    }
    // revision 水位：陈旧响应（低于已观察最高 revision）一律拒绝。
    // 注意：整体验证与映射全部通过后才提交水位，半验证状态不得污染水位。
    const rev = (body.window_id as { revision: number }).revision
    const wmKey = `${sessionId}/${zoneId}/${scope}/${String(echoIndex)}`
    const prevRev = this.windowRevWatermark.get(wmKey)
    if (prevRev !== undefined && rev < prevRev) {
      throw new Error(
        `窗口 revision 回退：index=${String(echoIndex)} 已观察 revision=${prevRev}，` +
        `收到 revision=${rev}（陈旧响应，已拒绝）`,
      )
    }
    const metaCov = (this.metaOf(scope).windowConfig as { coverage_min?: unknown })
      .coverage_min
    const snapshot = mapWindow(sessionId, zoneId, body, {
      coverageMin: typeof metaCov === 'number' && Number.isFinite(metaCov)
        ? metaCov : undefined,
    })
    if (prevRev === undefined || rev > prevRev) {
      this.windowRevWatermark.set(wmKey, rev)
    }
    return { kind: 'ok', snapshot }
  }

  async latestSnapshot(sessionId: string, zoneId: string): Promise<WindowFetchResult> {
    return this.fetchWindow(sessionId, zoneId, null)
  }

  async snapshotByWindow(
    sessionId: string, zoneId: string, windowId: string,
  ): Promise<WindowFetchResult> {
    return this.fetchWindow(sessionId, zoneId, indexOfWindowId(windowId))
  }

  /**
   * 历史序列：metric=headcount，固定快照 token 自动翻页。
   * 服务端冻结首次查询的修订视图，后续页原样回传 token。
   *
   * 合同核验：首响应必须给出 token；续页 token 不得变更；offset 回声、
   * index 降序且无重复、total 一致；409 修订冲突时有界重查一次（清空
   * 累计、offset=0 重取首屏），仍冲突则抛错。
   */
  private async seriesPoints(
    sessionId: string, zoneId: string, scope?: string,
  ): Promise<{ scope: string; points: Record<string, unknown>[] }> {
    const effScope = scope ?? this.scopeOf(sessionId)
    const base = `/series?session_id=${encodeURIComponent(sessionId)}` +
      `&zone_id=${encodeURIComponent(zoneId)}&scope=${encodeURIComponent(effScope)}` +
      `&metric=headcount`
    let token = ''
    let total = -1
    let lastIndex = Number.POSITIVE_INFINITY
    const seen = new Set<number>()
    const all: Record<string, unknown>[] = []
    // 历史 series 与 fetchWindow 共用同一窗口 revision 水位：
    // 本次分页观察到的各窗口最高 revision 先汇入 pending，整次合法分页
    // 完成后统一提交；任何失败路径都丢弃 pending，不得污染水位
    const pendingWm = new Map<string, number>()
    let offset = 0
    let retried = false
    for (;;) {
      const q = token ? `&snapshot=${encodeURIComponent(token)}` : ''
      let body: Record<string, unknown>
      try {
        body = await this.getJson(`${base}${q}&offset=${offset}&limit=${PAGE_SIZE}`)
      } catch (e) {
        if (HttpProvider.isConflict(e) && !retried) {
          // 冻结视图被修订冲突：清空累计，整体重查一次
          retried = true
          token = ''
          total = -1
          lastIndex = Number.POSITIVE_INFINITY
          seen.clear()
          all.length = 0
          pendingWm.clear()
          offset = 0
          continue
        }
        throw e
      }
      const ident = (body.identity ?? {}) as {
        session_id?: string; zone_id?: string; scope?: string
        metric?: string; from?: number | null; to?: number | null
      }
      if (ident.session_id !== sessionId || ident.zone_id !== zoneId ||
          ident.scope !== effScope) {
        throw new Error('series 响应身份与请求不符，已拒绝')
      }
      // 筛选条件属于快照身份：metric/from/to 必须显式回显且与本请求一致
      if (!('from' in ident) || !('to' in ident)) {
        throw new Error('series identity 缺少 from/to 显式回显，已拒绝')
      }
      if (ident.metric !== 'headcount' || ident.from != null || ident.to != null) {
        throw new Error('series 筛选条件回显与请求不符（metric/from/to），已拒绝')
      }
      // 配置身份回显对账（scope_identity 四元组与已登记三元组一致）
      this.verifyScopeIdentityEcho(body, effScope, 'series')
      // 分页回显严格合同：offset/limit 必须逐项回显且与请求一致，缺失即拒绝
      if (body.offset !== offset) {
        throw new Error(
          `series offset 回声缺失或不符：请求 ${offset}，返回 ${String(body.offset)}，已拒绝`,
        )
      }
      if (body.limit !== PAGE_SIZE) {
        throw new Error(
          `series limit 回声缺失或不符：请求 ${PAGE_SIZE}，返回 ${String(body.limit)}，已拒绝`,
        )
      }
      const pageToken = typeof body.snapshot === 'string' ? body.snapshot : ''
      if (!pageToken) throw new Error('series 响应缺少快照 token，已拒绝')
      if (token && pageToken !== token) {
        throw new Error('series 续页快照 token 变更，冻结视图被破坏，已拒绝')
      }
      token = pageToken
      // total 必须为非负整数且有界（布尔/浮点/负数/缺失/超大一律拒绝，不静默猜测）
      const bt = body.total
      if (typeof bt !== 'number' || !Number.isInteger(bt) || bt < 0 || bt > 1_000_000) {
        throw new Error(`series total 非法：${String(bt)}（必须为非负有界整数），已拒绝`)
      }
      const bodyTotal: number = bt
      if (total >= 0 && bodyTotal !== total) {
        throw new Error(`series total 不一致：首屏 ${total}，续页 ${bodyTotal}，已拒绝`)
      }
      total = bodyTotal
      if (!Array.isArray(body.points)) {
        throw new Error('series 响应缺少 points 数组（不得静默按空页处理），已拒绝')
      }
      const page = body.points as Record<string, unknown>[]
      if (page.length > PAGE_SIZE) {
        throw new Error(`series 页长度 ${page.length} 超出 limit=${PAGE_SIZE}，已拒绝`)
      }
      for (const pt of page) {
        const idx = pt.index
        if (typeof idx !== 'number' || !Number.isInteger(idx) || idx < 0) {
          throw new Error('series 点缺少非负严格整数 index，已拒绝')
        }
        const rev = pt.revision
        if (typeof rev !== 'number' || !Number.isInteger(rev) || rev < 1) {
          throw new Error(`series 点 index=${idx} 的 revision 非法（须为正整数），已拒绝`)
        }
        // revision 水位对账（与 fetchWindow 同一水位）：陈旧点（低于已观察
        // 最高 revision）一律拒绝；本页观察汇入 pending，统一提交
        const wmKey = `${sessionId}/${zoneId}/${effScope}/${String(idx)}`
        const prevRev = this.windowRevWatermark.get(wmKey)
        if (prevRev !== undefined && rev < prevRev) {
          throw new Error(
            `series 点 revision 回退：index=${String(idx)} 已观察 revision=${prevRev}，` +
            `收到 revision=${rev}（陈旧响应，已拒绝）`,
          )
        }
        const pendRev = pendingWm.get(wmKey)
        if (pendRev === undefined || rev > pendRev) pendingWm.set(wmKey, rev)
        if (seen.has(idx)) throw new Error(`series 出现重复 index=${idx}，已拒绝`)
        if (idx > lastIndex) {
          throw new Error(`series index 非降序：${idx} 出现于 ${lastIndex} 之后，已拒绝`)
        }
        seen.add(idx)
        lastIndex = idx
      }
      all.push(...page)
      offset += page.length
      if (page.length === 0 && offset < total) {
        throw new Error(
          `series 缺页：offset=${offset} 处提前返回空页（total=${total}），已拒绝`,
        )
      }
      if (offset >= total) break
    }
    if (all.length !== total) {
      throw new Error(`series 点数 ${all.length} 与 total=${total} 不符（缺页），已拒绝`)
    }
    // 整次合法分页完成：先与共享水位最终对账（分页期间其他请求可能已提交
    // 更高 revision——如窗口详情返回 revision 2），存在较低 revision 即拒绝
    // 整次结果，不部分提交、不污染水位；对账通过才统一提交（仅推进，不回退）
    for (const [k, r] of pendingWm) {
      const cur = this.windowRevWatermark.get(k)
      if (cur !== undefined && r < cur) {
        throw new Error(
          `series 分页期间窗口 revision 已推进（${k} 已观察 revision=${cur}，` +
          `本次序列含 revision=${r}）：整次结果拒绝，不部分提交`,
        )
      }
    }
    for (const [k, r] of pendingWm) {
      const prev = this.windowRevWatermark.get(k)
      if (prev === undefined || r > prev) this.windowRevWatermark.set(k, r)
    }
    return { scope: effScope, points: all }
  }

  async listWindows(sessionId: string, zoneId: string): Promise<HistoryPoint[]> {
    const { points } = await this.seriesPoints(sessionId, zoneId)
    return points.map((pt) => mapPoint(sessionId, zoneId, pt))
  }

  async history(sessionId: string, zoneId: string): Promise<HistoryPoint[]> {
    return this.listWindows(sessionId, zoneId)
  }

  /** 区域级质量 → 会话视图合并：逐区域窗口状态统计，不虚构跨区域统计。
   *  整个合并固定同一配置身份（scope 在循环外解析一次），逐区域容错。 */
  async qualityReport(sessionId: string, zoneId?: string): Promise<QualityReport> {
    await this.listScopes(sessionId)  // 确保会话 scope 已解析（首调也能固定身份）
    const pinnedScope = this.scopeOf(sessionId)
    const zones = zoneId ? [zoneId] : await this.fetchZones(sessionId, pinnedScope)
    const issues: QualityIssue[] = []
    let okWindowCount = 0
    let otherWindowCount = 0
    let generatedAt = ''
    for (const z of zones) {
      // 当前窗口质量（/quality/latest，区域级合同来源）与历史窗口状态
      // 统计（series）分离消费，身份逐项核验。
      // 单区域当前质量服务显式拒绝（如序列冲突 500）→ 该问题可见，报告不崩溃。
      let qBody: Record<string, unknown> | null = null
      try {
        qBody = await this.getJson(
          `/quality/latest?session_id=${encodeURIComponent(sessionId)}` +
          `&zone_id=${encodeURIComponent(z)}&scope=${encodeURIComponent(pinnedScope)}`,
        )
      } catch (e) {
        issues.push({
          zoneId: z,
          severity: 'critical',
          code: 'latest_quality_unavailable',
          message: `区域 ${z} 当前质量不可用：${e instanceof Error ? e.message : String(e)}`,
          impact: '该错误仅作用于当前质量；历史窗口状态统计仍独立消费',
          exclusionReason: 'quality/latest 服务显式拒绝',
        })
        // 不得构造伪造 no_data 字典：失败即失败，错误原因已如实表达
        qBody = null
      }
      // 身份核验纳入单区域容错：某一区域响应身份错配只影响该区域，
      // 其他合法区域仍正常入报告（不整体崩溃）
      let qIdentityOk = false
      if (qBody !== null) {
        try {
          const qIdent = (qBody.identity ?? {}) as { session_id?: string; zone_id?: string; scope?: string }
          if (qIdent.session_id !== sessionId || qIdent.zone_id !== z ||
              qIdent.scope !== pinnedScope) {
            throw new Error('quality/latest 响应身份与请求不符，已拒绝')
          }
          // 合法 no_data 同样核验配置身份回显，不得跳过
          this.verifyScopeIdentityEcho(qBody, pinnedScope, 'quality/latest')
          qIdentityOk = true
        } catch (e) {
          issues.push({
            zoneId: z,
            severity: 'critical',
            code: 'latest_quality_identity_mismatch',
            message: `区域 ${z} 当前质量身份核验失败：${e instanceof Error ? e.message : String(e)}`,
            impact: '该区域当前质量不进入报告；历史窗口状态统计仍独立消费',
            exclusionReason: 'quality/latest 身份核验拒绝',
          })
        }
      }
      if (qBody !== null && qIdentityOk && !isEmptyPayload(qBody)) {
        const q = (qBody.quality ?? null) as Record<string, unknown> | null
        if (q && q.usable === false) {
          const cov = typeof q.valid_frame_coverage === 'number'
            ? `，有效帧覆盖率 ${q.valid_frame_coverage}` : ''
          const wst = typeof qBody.window_status === 'string'
            ? `（window_status=${qBody.window_status}）` : ''
          issues.push({
            zoneId: z,
            severity: 'critical',
            code: 'latest_quality_unusable',
            message: `区域 ${z} 最新窗口质量不可用${cov}${wst}`,
            impact: '最新窗口不进入有效域集合，候选评分资格按门控表达',
            exclusionReason: 'quality.usable=false',
          })
        }
      }
      // 历史窗口状态统计同样逐区域容错：序列冲突（500）/修订删除（409）等
      // 显式服务拒绝仅作用于该区域，报告继续合并其余区域，不整体崩溃
      let points: { points: Record<string, unknown>[] }
      try {
        points = await this.seriesPoints(sessionId, z, pinnedScope)
      } catch (e) {
        issues.push({
          zoneId: z,
          severity: 'critical',
          code: 'history_series_unavailable',
          message: `区域 ${z} 历史窗口统计不可用：${e instanceof Error ? e.message : String(e)}`,
          impact: '该窗口不进入有效域集合，候选评分资格按门控表达',
          exclusionReason: 'series 服务显式拒绝（如序列冲突/修订删除），不静默缺点',
        })
        continue
      }
      for (const pt of points.points) {
        const status = pt.status as string
        if (status === 'ok') {
          okWindowCount += 1
        } else {
          otherWindowCount += 1
          issues.push({
            zoneId: z,
            severity: status === 'fault' ? 'critical' : 'warning',
            code: `window_${status}`,
            message: `窗口 ${String(pt.index ?? '?')} 状态 ${status}`,
            impact: '该窗口不进入有效域集合，不计入候选评分资格',
            exclusionReason: `status=${status}`,
          })
        }
        const gen = typeof pt.generated_at === 'number'
          ? new Date(pt.generated_at * 1000).toISOString()
          : ''
        if (gen > generatedAt) generatedAt = gen
      }
    }
    // 合并范围=请求会话的全部（或指定）区域；逐区域身份已在上游核验
    return {
      sessionId,
      zoneId: zoneId ?? '*',
      windowId: 'aggregate',
      generatedAt: generatedAt || '—',
      issues,
      okWindowCount,
      otherWindowCount,
    }
  }

  /** v0.3 无设备信息来源：返回空，页面显示为空/未知 */
  async devices(): Promise<DeviceInfo[]> {
    return []
  }
}
