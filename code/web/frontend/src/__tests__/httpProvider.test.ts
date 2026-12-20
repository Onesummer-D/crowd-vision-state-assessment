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
                    zoneId = 'A', offset = 0, total?: number) {
  return {
    status: 'ok',
    identity: { session_id: 'S1', zone_id: zoneId, scope: SCOPE,
                metric: 'headcount', from: null, to: null },
    snapshot,
    metric_origin: 'synthetic_extension',
    total: total ?? points.length,
    offset,
    limit: 500,
    points,
  }
}

function qualityLatestBody(zoneId: string, usable = true) {
  return {
    status: 'ok',
    identity: { session_id: 'S1', zone_id: zoneId, scope: SCOPE },
    quality: usable
      ? { usable: true, valid_frame_coverage: 0.97 }
      : { usable: false, valid_frame_coverage: 0.31 },
    window_id: { index: 11, revision: 1 },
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
        // 服务端 index 降序分页：首屏 [3,2]（offset 0），续页 [1,0]（offset 2）
        const points = hasSnap ? [mk(1), mk(0)] : [mk(3), mk(2)]
        const offset = hasSnap ? 2 : 0
        return { status: 200, json: seriesBody(points, 'tok-fixed-1', 'A', offset, 4) }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const hist = await provider.history('S1', 'A')
    expect(hist).toHaveLength(4)
    expect(hist[0].windowId).toBe('W003') // 降序首点
    expect(hist[3].windowId).toBe('W000')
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
        if (p.startsWith('/quality/latest')) {
          const zone = /zone_id=([^&]+)/.exec(p)?.[1]
          return { status: 200, json: qualityLatestBody(zone ?? 'A', zone !== 'B') }
        }
        if (!p.startsWith('/series')) return null
        const zone = /zone_id=([^&]+)/.exec(p)?.[1]
        // index 降序
        const pts = zone === 'B'
          ? [mk(1, 'fault'), mk(0, 'ok')]
          : [mk(1, 'no_data'), mk(0, 'ok')]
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
    // 当前质量与历史窗口状态统计分离消费：B 最新窗口质量不可用可见
    const latest = report.issues.find((i) => i.code === 'latest_quality_unusable')
    expect(latest?.zoneId).toBe('B')
    expect(latest?.severity).toBe('critical')
    // 每区域都独立发过 series 请求（身份核验发生在各响应）
    expect(seen.filter((p) => p.startsWith('/series')).length).toBeGreaterThanOrEqual(2)
  })

  it('devices() 返回空（v0.3 无设备信息来源，不凭连接宣称设备正常）', async () => {
    const provider = new HttpProvider('', (async () => {
      throw new Error('不应发请求')
    }) as unknown as typeof fetch)
    await expect(provider.devices()).resolves.toEqual([])
  })

  it('HTTP 200 业务 fault 与传输层错误分类：200+fault 抛业务故障，非 2xx 抛 ServiceError', async () => {
    const biz = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: { status: 'fault', detail: '序列存在冲突窗口' } }
        : null),
    ]).impl)
    await biz.listSessions()
    await expect(biz.latestSnapshot('S1', 'A')).rejects.toThrow(/业务故障/)

    const { ServiceError } = await import('../providers/httpProvider')
    const srv = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 500, json: { status: 'fault', detail: '内部错误' } }
        : null),
    ]).impl)
    await srv.listSessions()
    try {
      await srv.latestSnapshot('S1', 'A')
      expect.unreachable()
    } catch (e) {
      expect(e).toBeInstanceOf(ServiceError)
      expect((e as InstanceType<typeof ServiceError>).status).toBe(500)
    }
  })

  it('续页 token 变更/缺失即拒绝；首响应无 token 同样拒绝', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    // 首屏有 token，续页换 token → 拒绝
    const swapped = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        return p.includes('snapshot=')
          ? { status: 200, json: seriesBody([mk(1), mk(0)], 'tok-OTHER', 'A', 2, 4) }
          : { status: 200, json: seriesBody([mk(3), mk(2)], 'tok-1', 'A', 0, 4) }
      },
    ]).impl)
    await swapped.listSessions()
    await expect(swapped.history('S1', 'A')).rejects.toThrow(/token 变更/)

    // 首响应缺 token → 拒绝
    const missing = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series')
        ? { status: 200, json: { ...seriesBody([mk(1), mk(0)], '', 'A', 0, 2), snapshot: '' } }
        : null),
    ]).impl)
    await missing.listSessions()
    await expect(missing.history('S1', 'A')).rejects.toThrow(/缺少快照 token/)
  })

  it('409 有界重查：清空累计重取首屏一次，二次冲突即抛错，禁止无限循环', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    let firstCalls = 0
    const { impl, seen } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        // 首次查询（无 snapshot 参数）恒 409：重查一次后仍冲突 → 必须抛错而非循环
        if (!p.includes('snapshot=')) {
          firstCalls += 1
          return { status: 409, json: { status: 'fault', detail: '冻结视图已被修订' } }
        }
        return { status: 200, json: seriesBody([mk(1), mk(0)], 'tok-retry', 'A', 0, 2) }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    await expect(provider.history('S1', 'A')).rejects.toThrow(/HTTP 409/)
    // 有界：首屏请求恰好 2 次（原试 + 有界重查 1 次），不得无限重试
    expect(firstCalls).toBe(2)
    expect(seen.filter((p) => p.startsWith('/series')).length).toBe(2)

    // 正例：首次 409 → 重查成功
    let calls = 0
    const okFetch = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        calls += 1
        if (calls === 1) {
          return { status: 409, json: { status: 'fault', detail: '冻结视图已被修订' } }
        }
        return { status: 200, json: seriesBody([mk(1), mk(0)], 'tok-ok', 'A', 0, 2) }
      },
    ])
    const okProvider = new HttpProvider('', okFetch.impl)
    await okProvider.listSessions()
    const hist = await okProvider.history('S1', 'A')
    expect(hist).toHaveLength(2)
  })

  it('scope 切换：listScopes/selectScope 建立可操作入口，未知身份拒绝', async () => {
    const body = {
      status: 'ok',
      sessions: [{
        session_id: 'S1', label: 'S1',
        scopes: [{ scope_id: 'sc-aaa' }, { scope_id: 'sc-bbb' }],
      }],
    }
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: body } : null),
    ]).impl)
    await expect(provider.listScopes('S1')).resolves.toEqual(['sc-aaa', 'sc-bbb'])
    await provider.selectScope('S1', 'sc-bbb')
    await expect(provider.selectScope('S1', 'sc-UNKNOWN')).rejects.toThrow(/不属于会话/)
  })

  it('人工核查：recommended=true 但 evidence_checked=false 不得显示核查建议', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            human_review: { evidence_checked: false, recommended: true,
                            note: '候选分偏低' },
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await provider.latestSnapshot('S1', 'A')
    expect(snap.humanReview).toBeNull()
    expect(snap.humanReviewSuppressed).toContain('evidence_checked=false')
  })

  it('域映射：rawValue 按域显式取值；未知资格状态抛错而非默认 not_applicable', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            metrics: [
              { dim: 'D1', name: 'peak_density',
                raw: { peak_per_m2: 1.85, mean_per_m2: 0.9, unit: 'person/m2' },
                inmv: 91.666667, state: 'valid' },
              { dim: 'D4', name: 'speed',
                raw: { person_median_mps: 1.05, unit: 'm/s' },
                inmv: 12.5, state: 'valid' },
            ],
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await provider.latestSnapshot('S1', 'A')
    const d1 = snap.domains.find((d) => d.dimId === 'D1')
    const d4 = snap.domains.find((d) => d.dimId === 'D4')
    expect(d1?.rawValue).toBe(1.85) // peak_per_m2，非任取首数字
    expect(d1?.rawUnit).toBe('person/m2')
    expect(d4?.rawValue).toBe(1.05)

    const bad = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            metrics: [
              { dim: 'D1', name: 'peak_density',
                raw: { peak_per_m2: 1.85, unit: 'person/m2' },
                inmv: 91.666667, state: 'mystery_state' },
            ],
        }) } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'A')).rejects.toThrow(/未知域资格状态/)
  })
})
