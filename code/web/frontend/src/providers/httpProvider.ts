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
  ZoneWindowSnapshot,
} from '../types/domain'
import type { DataProvider } from './types'
import {
  indexOfWindowId,
  isEmptyPayload,
  mapPoint,
  mapWindow,
} from './httpMapping'

const PAGE_SIZE = 500

interface SessionPayload {
  session_id?: string
  label?: string
  recorded_at?: string
  note?: string
  scopes?: { scope_id?: string }[]
}

export class HttpProvider implements DataProvider {
  readonly kind = 'http' as const

  /** 会话 → 可用 scope 列表（来自 /sessions），首次按会话固定第一个 scope */
  private scopesBySession = new Map<string, string[]>()
  private scopeSticky: string | null = null

  constructor(
    private baseUrl: string = '',
    private fetchImpl: typeof fetch = (...args) => fetch(...args),
  ) {}

  /** 当前 scope：sticky 优先（同配置身份跨会话延续），否则取该会话第一个 */
  private scopeOf(sessionId: string): string {
    const scopes = this.scopesBySession.get(sessionId) ?? []
    if (this.scopeSticky && scopes.includes(this.scopeSticky)) return this.scopeSticky
    if (scopes.length > 0) {
      this.scopeSticky = scopes[0]
      return scopes[0]
    }
    throw new Error(`会话 ${sessionId} 无可用配置身份（scope）`)
  }

  private async getJson(path: string): Promise<Record<string, unknown>> {
    let resp: Response
    try {
      resp = await this.fetchImpl(`${this.baseUrl}${path}`, { method: 'GET' })
    } catch (e) {
      throw new Error(`本地服务连接失败：${e instanceof Error ? e.message : String(e)}`)
    }
    let body: Record<string, unknown>
    try {
      body = (await resp.json()) as Record<string, unknown>
    } catch {
      throw new Error(`本地服务返回非 JSON（HTTP ${resp.status}）`)
    }
    if (!resp.ok || body.status === 'fault') {
      const detail = typeof body.detail === 'string' ? body.detail : `HTTP ${resp.status}`
      throw new Error(`服务错误（HTTP ${resp.status}）：${detail}`)
    }
    return body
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

  async listSessions(): Promise<SessionMeta[]> {
    const body = await this.getJson('/sessions')
    const list = (body.sessions as SessionPayload[] | undefined) ?? []
    this.scopesBySession.clear()
    const out: SessionMeta[] = []
    for (const s of list) {
      if (!s.session_id) continue
      const scopes = (s.scopes ?? [])
        .map((sc) => sc.scope_id)
        .filter((x): x is string => typeof x === 'string' && x.length > 0)
      this.scopesBySession.set(s.session_id, scopes)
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
    const scope = this.scopeOf(sessionId)
    const body = await this.getJson(
      `/zones?session_id=${encodeURIComponent(sessionId)}&scope=${encodeURIComponent(scope)}`,
    )
    const ident = (body.identity ?? {}) as { session_id?: string; scope?: string }
    if (ident.session_id !== sessionId || ident.scope !== scope) {
      throw new Error('zones 响应身份与请求不符，已拒绝')
    }
    return ((body.zones as string[] | undefined) ?? []).filter(
      (z): z is string => typeof z === 'string',
    )
  }

  private async fetchWindow(
    sessionId: string, zoneId: string, index: number | null,
  ): Promise<ZoneWindowSnapshot> {
    const scope = this.scopeOf(sessionId)
    const q = `session_id=${encodeURIComponent(sessionId)}` +
      `&zone_id=${encodeURIComponent(zoneId)}&scope=${encodeURIComponent(scope)}` +
      (index === null ? '' : `&index=${index}`)
    const body = await this.getJson(`/result/${index === null ? 'latest' : 'window'}?${q}`)
    if (isEmptyPayload(body)) {
      throw new Error(`区域 ${sessionId}/${zoneId} 当前作用域无结果窗口`)
    }
    this.verifyIdentity(body, sessionId, zoneId, scope)
    return mapWindow(sessionId, zoneId, body)
  }

  async latestSnapshot(sessionId: string, zoneId: string): Promise<ZoneWindowSnapshot> {
    return this.fetchWindow(sessionId, zoneId, null)
  }

  async snapshotByWindow(
    sessionId: string, zoneId: string, windowId: string,
  ): Promise<ZoneWindowSnapshot> {
    return this.fetchWindow(sessionId, zoneId, indexOfWindowId(windowId))
  }

  /**
   * 历史序列：metric=headcount，固定快照 token 自动翻页。
   * 服务端冻结首次查询的修订视图，后续页原样回传 token。
   */
  private async seriesPoints(
    sessionId: string, zoneId: string,
  ): Promise<{ scope: string; points: Record<string, unknown>[] }> {
    const scope = this.scopeOf(sessionId)
    const base = `/series?session_id=${encodeURIComponent(sessionId)}` +
      `&zone_id=${encodeURIComponent(zoneId)}&scope=${encodeURIComponent(scope)}` +
      `&metric=headcount`
    const all: Record<string, unknown>[] = []
    let token = ''
    let offset = 0
    for (;;) {
      const q = token ? `&snapshot=${encodeURIComponent(token)}` : ''
      const body = await this.getJson(`${base}${q}&offset=${offset}&limit=${PAGE_SIZE}`)
      const ident = (body.identity ?? {}) as { session_id?: string; zone_id?: string; scope?: string }
      if (ident.session_id !== sessionId || ident.zone_id !== zoneId ||
          ident.scope !== scope) {
        throw new Error('series 响应身份与请求不符，已拒绝')
      }
      token = typeof body.snapshot === 'string' ? body.snapshot : token
      const page = (body.points as Record<string, unknown>[] | undefined) ?? []
      all.push(...page)
      const total = typeof body.total === 'number' ? body.total : all.length
      offset += page.length
      if (offset >= total || page.length === 0) break
    }
    return { scope, points: all }
  }

  async listWindows(sessionId: string, zoneId: string): Promise<HistoryPoint[]> {
    const { points } = await this.seriesPoints(sessionId, zoneId)
    return points.map((pt) => mapPoint(sessionId, zoneId, pt))
  }

  async history(sessionId: string, zoneId: string): Promise<HistoryPoint[]> {
    return this.listWindows(sessionId, zoneId)
  }

  /** 区域级质量 → 会话视图合并：逐区域窗口状态统计，不虚构跨区域统计 */
  async qualityReport(sessionId: string, zoneId?: string): Promise<QualityReport> {
    const zones = zoneId ? [zoneId] : await this.listZones(sessionId)
    const issues: QualityIssue[] = []
    let okWindowCount = 0
    let otherWindowCount = 0
    let generatedAt = ''
    for (const z of zones) {
      const points = await this.seriesPoints(sessionId, z)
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
