/**
 * HTTP provider 专项测试（W2）：mock fetch，不启动真实服务。
 *
 * 覆盖任务书合同：
 * - 响应身份逐项核验，不符即抛错（PR #27 纪律沿用到 HTTP）；
 * - history() 自动携带服务端 snapshot token 翻页；
 * - 服务错误（fault 载荷 / 非 2xx / 连接失败）抛出可见错误，绝不回退 fixture；
 * - detail_missing 映射为未知占位（非真实空集合）；csi/level 恒 null；
 * - qualityReport 会话视图由逐区域窗口状态合并，不虚构跨区域统计。
 */
import { describe, expect, it } from 'vitest'
import { HttpProvider } from '../providers/httpProvider'

const SCOPE = 'sc-testscope00001'

interface FakeResp {
  status: number
  json: Record<string, unknown>
}

function makeFetch(handlers: Array<(path: string) => FakeResp | null>) {
  const seen: string[] = []
  const impl = async (input: unknown): Promise<Response> => {
    const url = String(input)
    const path = url.replace(/^https?:\/\/[^/]+/, '')
    seen.push(path)
    for (const h of handlers) {
      const r = h(path)
      if (r) {
        return {
          ok: r.status >= 200 && r.status < 300,
          status: r.status,
          json: async () => r.json,
        } as unknown as Response
      }
    }
    return {
      ok: false, status: 404,
      json: async () => ({ status: 'fault', detail: 'not found' }),
    } as unknown as Response
  }
  return { impl: impl as unknown as typeof fetch, seen }
}

function sessionsBody() {
  return {
    status: 'ok',
    sessions: [{
      session_id: 'S1', label: 'S1', recorded_at: '2026-12-18T10:00:00+08:00',
      note: 'synthetic',
      scopes: [{ scope_id: SCOPE }],
    }],
  }
}

function zonesBody() {
  return { status: 'ok', identity: { session_id: 'S1', scope: SCOPE }, zones: ['A', 'B'] }
}

function windowBody(index: number, overrides: Record<string, unknown> = {}) {
  return {
    schema_version: '0.3', status: 'ok',
    session_id: 'S1', zone_id: 'A', scope_id: SCOPE,
    window_id: { index, revision: 1, start_ts: index * 10, end_ts: index * 10 + 9.9,
                 last_valid_ts: index * 10 + 9.9 },
    generated_at: 1766000000 + index,
    csi: null, level: null, formal_scoring_permitted: false,
    data_origin: 'synthetic', run_mode: 'replay', purpose: 'candidate',
    counts: { headcount: 5, area_m2: 120, frames_valid: 291, frames_total: 300,
              peak_density: 0.0417 },
    quality: { usable: true, valid_frame_coverage: 0.97 },
    metrics: [
      { dim: 'D1', name: 'peak_density', raw: { peak_per_m2: 1.85, unit: 'person/m2' },
        inmv: 91.666667, state: 'valid', local_eligible: true, scoring_eligible: true },
    ],
    diagnostics: [],
    domain_sets: { A: ['D1'], V: ['D1'], V_score: ['D1'], critical: ['D1'] },
    human_review: { evidence_checked: false, recommended: false, note: '' },
    ...overrides,
  }
}

function seriesBody(points: Array<Record<string, unknown>>, snapshot: string,
                    zoneId = 'A') {
  return {
    status: 'ok',
    identity: { session_id: 'S1', zone_id: zoneId, scope: SCOPE,
                metric: 'headcount', from: null, to: null },
    snapshot,
    metric_origin: 'synthetic_extension',
    total: points.length,
    offset: 0,
    limit: 500,
    points,
  }
}

describe('HttpProvider（W2 mock fetch）', () => {
  it('listSessions 缓存 scope 身份，zones 响应身份不符即抛错', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/zones') ? { status: 200, json: {
        status: 'ok',
        identity: { session_id: 'S1', scope: 'sc-OTHER' },
        zones: ['A'],
      } } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    await expect(provider.listZones('S1')).rejects.toThrow(/身份/)
  })

  it('latestSnapshot 逐字段核验回显身份：session/zone/scope 不符即拒绝', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { zone_id: 'B' }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    await expect(provider.latestSnapshot('S1', 'A')).rejects.toThrow(/身份核验失败/)
  })

  it('latestSnapshot 正常映射：csi/level 恒 null、时间不伪造、零值保留', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            counts: { headcount: 0, area_m2: 120, frames_valid: 0,
                      frames_total: 300, peak_density: 0.0 },
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await provider.latestSnapshot('S1', 'A')
    expect(snap.csi).toBeNull()
    expect(snap.level).toBeNull()
    expect(snap.formalScoringPermitted).toBe(false)
    expect(snap.counts.headcount).toBe(0) // 真实零值
    expect(snap.windowStart).toMatch(/^\d{2}:\d{2}\.\d$/) // 视频相对时间字符串
    expect(snap.generatedAt).toMatch(/^\d{4}-/)
  })

  it('detail_missing 映射为未知占位（historicalReplay），而非真实空集合', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/window')
        ? { status: 200, json: windowBody(6, {
            detail_missing: true,
            metrics: [], diagnostics: [],
            domain_sets: { A: ['D1'], V: null, V_score: null, critical: ['D1'] },
            detail_note: '历史评估明细未保存（synthetic）',
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await provider.snapshotByWindow('S1', 'A', 'W006')
    expect(snap.historicalReplay).toBe(true)
    expect(snap.validDims).toEqual([])
    expect(snap.statusReason).toContain('未保存')
  })

  it('history() 自动回传 snapshot token 并完成翻页', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    const { impl, seen } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        const hasSnap = p.includes('snapshot=')
        // 首请求无 token：返回第 1 页 + token（total 固定为 4）；带 token：第 2 页
        const points = hasSnap ? [mk(2), mk(3)] : [mk(0), mk(1)]
        return { status: 200, json: { ...seriesBody(points, 'tok-fixed-1'), total: 4 } }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const hist = await provider.history('S1', 'A')
    expect(hist).toHaveLength(4)
    expect(hist[0].windowId).toBe('W000')
    expect(hist[3].headcount).toBe(5)
    const followup = seen.filter((p) => p.startsWith('/series'))
    expect(followup.length).toBeGreaterThanOrEqual(2)
    expect(followup[1]).toContain('snapshot=tok-fixed-1')
  })

  it('服务端 fault 载荷（HTTP 409）抛出可见错误，不回退 fixture', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/window')
        ? { status: 409, json: { status: 'fault', detail: 'snapshot 与当前查询身份不匹配' } }
        : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    await expect(provider.snapshotByWindow('S1', 'A', 'W001'))
      .rejects.toThrow(/snapshot/)
  })

  it('服务不可达（fetch 抛错）抛出连接错误，绝不静默', async () => {
    const impl = (async () => {
      throw new TypeError('Failed to fetch')
    }) as unknown as typeof fetch
    const provider = new HttpProvider('', impl)
    await expect(provider.listSessions()).rejects.toThrow(/连接失败/)
  })

  it('qualityReport 会话视图由逐区域窗口状态合并：身份逐区域核验', async () => {
    const mk = (i: number, status: string) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status, value: 5, headcount: 5,
      peak_density: 0.04,
    })
    const { impl, seen } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/zones') ? { status: 200, json: zonesBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        const zone = /zone_id=([^&]+)/.exec(p)?.[1]
        const pts = zone === 'B'
          ? [mk(0, 'ok'), mk(1, 'fault')]
          : [mk(0, 'ok'), mk(1, 'no_data')]
        return { status: 200, json: seriesBody(pts, 'tok-q1', zone ?? 'A') }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const report = await provider.qualityReport('S1')
    expect(report.sessionId).toBe('S1')
    expect(report.okWindowCount).toBe(2)
    expect(report.otherWindowCount).toBe(2)
    const fault = report.issues.find((i) => i.code === 'window_fault')
    expect(fault?.zoneId).toBe('B')
    expect(fault?.severity).toBe('critical')
    // 每区域都独立发过 series 请求（身份核验发生在各响应）
    expect(seen.filter((p) => p.startsWith('/series')).length).toBeGreaterThanOrEqual(2)
  })

  it('devices() 返回空（v0.3 无设备信息来源，不凭连接宣称设备正常）', async () => {
    const provider = new HttpProvider('', (async () => {
      throw new Error('不应发请求')
    }) as unknown as typeof fetch)
    await expect(provider.devices()).resolves.toEqual([])
  })
})
