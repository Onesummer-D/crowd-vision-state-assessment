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
const CONFIG_VERSION = 'csi-candidate-0.1'
const RULES_VERSION = 'csi-rules-v3.1'
const WINDOW_CONFIG = {
  window_frames: 300, step_frames: 300, min_samples: 200, coverage_min: 0.8, fps: 30,
}
/** v0.3 配置身份四元组（scope_id + 已登记三元组） */
function scopeIdentity(scopeId: string) {
  return {
    scope_id: scopeId,
    config_version: CONFIG_VERSION,
    rules_config_version: RULES_VERSION,
    window_config: WINDOW_CONFIG,
  }
}
const SCOPE_IDENTITY = scopeIdentity(SCOPE)

/** 解包联合结果：测试断言业务载荷时必须是 ok 分支（no_data 由专项用例断言） */
async function unwrapOk(p: Promise<import('../providers/types').WindowFetchResult>) {
  const res = await p
  if (res.kind !== 'ok') throw new Error(`预期 ok 结果，实际 ${res.kind}`)
  return res.snapshot
}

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
      scopes: [SCOPE_IDENTITY],
    }],
  }
}

function zonesBody() {
  return {
    status: 'ok', identity: { session_id: 'S1', scope: SCOPE },
    scope_identity: SCOPE_IDENTITY, zones: ['A', 'B'],
  }
}

function windowBody(index: number, overrides: Record<string, unknown> = {}) {
  return {
    schema_version: '0.3', status: 'ok',
    session_id: 'S1', zone_id: 'A', scope_id: SCOPE,
    config_version: CONFIG_VERSION,
    rules_config_version: RULES_VERSION,
    window_config: WINDOW_CONFIG,
    // 完整窗口边界身份（v0.3 合同必填）：帧边界、frame/fps 时间基、末次观测成对
    window_id: { index, revision: 1,
                 frame_start: index * 300, frame_end: index * 300 + 299,
                 start_ts: index * 10, end_ts: (index * 300 + 299) / 30,
                 last_valid_frame: index * 300 + 299,
                 last_valid_ts: (index * 300 + 299) / 30 },
    generated_at: 1766000000 + index,
    time_basis: 'video_relative',
    csi: null, level: null, formal_scoring_permitted: false,
    data_origin: 'synthetic', run_mode: 'replay', purpose: 'candidate',
    counts: { headcount: 5, area_m2: 120, frames_valid: 291, frames_total: 300,
              peak_density: 0.0417 },
    quality: { usable: true, valid_frame_coverage: 0.97,
               calibration: { valid: true, source: 'synthetic',
                              version: 'syn-calib-0.1', reason: null } },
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
    scope_identity: SCOPE_IDENTITY,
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
    scope_identity: SCOPE_IDENTITY,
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
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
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
    const snap = await unwrapOk(provider.snapshotByWindow('S1', 'A', 'W006'))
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
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(snap.humanReview).toBeNull()
    expect(snap.humanReviewSuppressed).toContain('evidence_checked=false')
  })

  it('人工核查：局部关键域缺失但 D1 可靠、全局质量合格、双布尔已核验 → 允许独立提示', async () => {
    // 会签 A1/A2 语义：raw_gate_state=unavailable 不等于全局质量失败；
    // 其他关键域缺失时，只要 D1 可靠 + 全局质量合格 + 双布尔为真即可展示
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(12, {
            raw_gate_state: 'unavailable',
            final_qualification: 'candidate_not_met',
            quality: { usable: true, valid_frame_coverage: 0.88,
                       calibration: { valid: true, source: 'synthetic', version: 'syn-calib-0.1', reason: null } },
            human_review: { evidence_checked: true, recommended: true,
                            note: '上游已核验异常证据（局部关键域缺失）' },
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(snap.humanReview).not.toBeNull()
    expect(snap.humanReview?.evidenceChecked).toBe(true)
    expect(snap.humanReview?.reason).toContain('上游已核验')
  })

  it('人工核查：全局质量不可靠（unavailable/partial）时双布尔为真也抑制', async () => {
    for (const gate of ['unavailable', 'partial']) {
      const { impl } = makeFetch([
        (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
        (p) => (p.startsWith('/result/latest')
          ? { status: 200, json: windowBody(13, {
              raw_gate_state: gate,
              quality: { usable: false, valid_frame_coverage: 0.4 },
              human_review: { evidence_checked: true, recommended: true, note: 'x' },
          }) } : null),
      ])
      const provider = new HttpProvider('', impl)
      await provider.listSessions()
      const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
      expect(snap.humanReview).toBeNull()
      expect(snap.humanReviewSuppressed).toContain('全局质量不可靠')
    }
  })

  it('人工核查：标定无效时双布尔为真也抑制', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(14, {
            raw_gate_state: 'unavailable',
            quality: { usable: true, valid_frame_coverage: 0.95,
                       calibration: { valid: false, reason: 'no_calibration' } },
            human_review: { evidence_checked: true, recommended: true, note: 'x' },
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(snap.humanReview).toBeNull()
    expect(snap.humanReviewSuppressed).toContain('标定无效')
  })

  it('人工核查：D1 降级或缺失时双布尔为真也抑制', async () => {
    for (const d1State of ['degraded', 'missing']) {
      const { impl } = makeFetch([
        (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
        (p) => (p.startsWith('/result/latest')
          ? { status: 200, json: windowBody(15, {
              raw_gate_state: 'unavailable',
              quality: { usable: true, valid_frame_coverage: 0.88,
                         calibration: { valid: true } },
              metrics: [
                { dim: 'D1', name: 'peak_density',
                  raw: { peak_per_m2: 1.85, unit: 'person/m2' },
                  inmv: null, state: d1State,
                  local_eligible: true, scoring_eligible: false },
              ],
              human_review: { evidence_checked: true, recommended: true, note: 'x' },
          }) } : null),
      ])
      const provider = new HttpProvider('', impl)
      await provider.listSessions()
      const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
      expect(snap.humanReview).toBeNull()
      expect(snap.humanReviewSuppressed).toContain('D1 降级或缺失')
    }
  })

  it('人工核查：正向资格核验——质量/标定缺失或非法布尔、覆盖率不足、D1 原始证据不足均抑制', async () => {
    const doublesTrue = { human_review: { evidence_checked: true, recommended: true, note: 'x' } }
    const cases: Array<[string, Record<string, unknown>, string]> = [
      ['质量整体缺失', { quality: null }, '全局质量未确认合格'],
      ['usable 字符串 "true"（非法布尔）', { quality: { usable: 'true', valid_frame_coverage: 0.97, calibration: { valid: true } } }, '全局质量未确认合格'],
      ['标定缺失', { quality: { usable: true, valid_frame_coverage: 0.97 } }, '标定状态未确认有效'],
      ['calibration.valid 字符串 "true"', { quality: { usable: true, valid_frame_coverage: 0.97, calibration: { valid: 'true' } } }, '标定状态未确认有效'],
      ['覆盖率低于 coverage_min=0.8', { quality: { usable: true, valid_frame_coverage: 0.4, calibration: { valid: true } } }, 'coverage_min'],
      ['D1 原始峰值缺失（raw=null）', {
        quality: { usable: true, valid_frame_coverage: 0.97, calibration: { valid: true } },
        metrics: [
          { dim: 'D1', name: 'peak_density', raw: null,
            inmv: null, state: 'valid', local_eligible: true, scoring_eligible: false },
        ],
      }, '可靠原始证据不足'],
    ]
    for (const [label, overrides, msg] of cases) {
      const { impl } = makeFetch([
        (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
        (p) => (p.startsWith('/result/latest')
          ? { status: 200, json: windowBody(16, { ...doublesTrue, ...overrides }) } : null),
      ])
      const provider = new HttpProvider('', impl)
      await provider.listSessions()
      const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
      expect(snap.humanReview).toBeNull()
      expect(snap.humanReviewSuppressed, label).toContain(msg)
    }
  })

  it('域映射：rawValue 按域显式取值；未知资格状态抛错而非默认 not_applicable', async () => {
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            metrics: [
              { dim: 'D1', name: 'peak_density',
                raw: { peak_per_m2: 1.85, mean_per_m2: 0.9, unit: 'person/m2' },
                inmv: 91.666667, state: 'valid',
                local_eligible: true, scoring_eligible: true },
              { dim: 'D4', name: 'speed',
                raw: { person_median_mps: 1.05, unit: 'm/s' },
                inmv: 12.5, state: 'valid',
                local_eligible: true, scoring_eligible: true },
            ],
        }) } : null),
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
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
                inmv: 91.666667, state: 'mystery_state',
                local_eligible: true, scoring_eligible: true },
            ],
        }) } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'A')).rejects.toThrow(/未知域资格状态/)
  })

  // ---------- 限定收尾反例（复审 P0.3） ----------

  it('scope 按会话记忆：S1/scope B → S2 → S1 往返不丢失各自身份', async () => {
    const body = {
      status: 'ok',
      sessions: [
        { session_id: 'S1', label: 'S1', scopes: [{ scope_id: 'sc-aaa' }, { scope_id: 'sc-bbb' }] },
        { session_id: 'S2', label: 'S2', scopes: [{ scope_id: 'sc-ccc' }] },
      ],
    }
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: body } : null),
    ]).impl)
    await provider.selectScope('S1', 'sc-bbb')
    expect(provider.currentScope('S1')).toBe('sc-bbb')
    // 切到 S2：使用 S2 自己的身份，不得借用 S1 的 sc-bbb
    expect(provider.currentScope('S2')).toBe('sc-ccc')
    // 回到 S1：恢复 sc-bbb（而不是回退到列表第一个 sc-aaa）
    expect(provider.currentScope('S1')).toBe('sc-bbb')
  })

  it('qualityReport 固定同一 scope 贯穿所有区域请求', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    const { impl, seen } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: {
        status: 'ok',
        sessions: [{
          session_id: 'S1', label: 'S1',
          scopes: [scopeIdentity('sc-aaa'), scopeIdentity('sc-bbb')],
        }],
      } } : null),
      (p) => (p.startsWith('/zones') ? { status: 200, json: {
        status: 'ok',
        identity: { session_id: 'S1', scope: 'sc-bbb' },
        scope_identity: scopeIdentity('sc-bbb'),
        zones: ['A', 'B'],
      } } : null),
      (p) => {
        if (!p.startsWith('/quality/latest')) return null
        const zone = /zone_id=([^&]+)/.exec(p)?.[1] ?? 'A'
        return { status: 200, json: {
          ...qualityLatestBody(zone),
          identity: { session_id: 'S1', zone_id: zone, scope: 'sc-bbb' },
          scope_identity: scopeIdentity('sc-bbb'),
        } }
      },
      (p) => {
        if (!p.startsWith('/series')) return null
        const zone = /zone_id=([^&]+)/.exec(p)?.[1] ?? 'A'
        return { status: 200, json: {
          ...seriesBody([mk(1), mk(0)], 'tok-pin', zone),
          identity: { session_id: 'S1', zone_id: zone, scope: 'sc-bbb',
                      metric: 'headcount', from: null, to: null },
          scope_identity: scopeIdentity('sc-bbb'),
        } }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    await provider.selectScope('S1', 'sc-bbb')
    const report = await provider.qualityReport('S1')
    expect(report.okWindowCount).toBe(4) // 两区域 × 各 2 个 ok 窗口
    const dataCalls = seen.filter((p) =>
      p.startsWith('/quality/latest') || p.startsWith('/series'))
    expect(dataCalls.length).toBeGreaterThanOrEqual(4)
    for (const c of dataCalls) {
      expect(c).toContain('scope=sc-bbb')
    }
  })

  it('series 缺页/空页提前结束不得静默成功', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    // total=4，首屏 2 点后直接空页 → 缺页拒绝
    const gap = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        return p.includes('snapshot=')
          ? { status: 200, json: seriesBody([], 'tok-gap', 'A', 2, 4) }
          : { status: 200, json: seriesBody([mk(3), mk(2)], 'tok-gap', 'A', 0, 4) }
      },
    ]).impl)
    await gap.listSessions()
    await expect(gap.history('S1', 'A')).rejects.toThrow(/缺页/)
  })

  it('series 页长度超限 / revision 非正整数 / 筛选回显不符均拒绝', async () => {
    const mk = (i: number, revision: number | string = 1) => ({
      index: i, revision, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    const oversized = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series')
        ? { status: 200, json: seriesBody(
            Array.from({ length: 501 }, (_, i) => mk(500 - i)), 'tok-big', 'A', 0, 501) }
        : null),
    ]).impl)
    await oversized.listSessions()
    await expect(oversized.history('S1', 'A')).rejects.toThrow(/页长度/)

    const badRev = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series')
        ? { status: 200, json: seriesBody([mk(1, 0), mk(0)], 'tok-rev', 'A', 0, 2) }
        : null),
    ]).impl)
    await badRev.listSessions()
    await expect(badRev.history('S1', 'A')).rejects.toThrow(/revision 非法/)

    const badFilter = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series')
        ? { status: 200, json: {
            ...seriesBody([mk(1), mk(0)], 'tok-fil', 'A', 0, 2),
            identity: { session_id: 'S1', zone_id: 'A', scope: SCOPE,
                        metric: 'peak_density', from: null, to: null },
          } } : null),
    ]).impl)
    await badFilter.listSessions()
    await expect(badFilter.history('S1', 'A')).rejects.toThrow(/筛选条件回显/)
  })

  it('指定窗口序号回显不符（A/B 互换类错配）即拒绝', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/window')
        ? { status: 200, json: windowBody(9) } : null),  // 请求 W001，回显 index=9
    ]).impl)
    await provider.listSessions()
    await expect(provider.snapshotByWindow('S1', 'A', 'W001'))
      .rejects.toThrow(/序号回显不符/)
  })

  it('no_data 响应身份不符即拒绝（合法空结果也要核验身份）', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: { status: 'no_data',
                                  identity: { session_id: 'S1', zone_id: 'B', scope: SCOPE } } }
        : null),
    ]).impl)
    await provider.listSessions()
    await expect(provider.latestSnapshot('S1', 'A')).rejects.toThrow(/身份/)
  })

  it('非法正式评分载荷显式拒绝：非空 csi/level、formal=true、非法 status', async () => {
    const mkProvider = (overrides: Record<string, unknown>) => new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, overrides) } : null),
    ]).impl)
    const csi = mkProvider({ csi: 61.2 })
    await csi.listSessions()
    await expect(csi.latestSnapshot('S1', 'A')).rejects.toThrow(/非空 csi/)

    const level = mkProvider({ level: 'normal' })
    await level.listSessions()
    await expect(level.latestSnapshot('S1', 'A')).rejects.toThrow(/非空 level/)

    const formal = mkProvider({ formal_scoring_permitted: true })
    await formal.listSessions()
    await expect(formal.latestSnapshot('S1', 'A')).rejects.toThrow(/formal_scoring_permitted/)

    const badStatus = mkProvider({ status: 'crowded' })
    await badStatus.listSessions()
    await expect(badStatus.latestSnapshot('S1', 'A')).rejects.toThrow(/非法窗口状态/)
  })

  it('设备故障窗口人工核查双真也抑制（全局故障期间证据不可靠）', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            status: 'fault',
            human_review: { evidence_checked: true, recommended: true,
                            note: '疑似异常聚集' },
        }) } : null),
    ]).impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(snap.humanReview).toBeNull()
    expect(snap.humanReviewSuppressed).toContain('设备故障')
  })

  it('rawGateState / finalQualification 透传映射，csi/level 保持恒 null', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            raw_gate_state: 'partial',
            final_qualification: 'candidate_not_met',
        }) } : null),
    ]).impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(snap.rawGateState).toBe('partial')
    expect(snap.finalQualification).toBe('candidate_not_met')
    expect(snap.csi).toBeNull()
    expect(snap.level).toBeNull()
  })

  // ---------- 终审 P0.3：四态联合 / 三配置身份 / 分页严格 / 双资格映射 ----------

  it('200/no_data 返回联合结果 no_data 分支（合法空结果，绝不抛普通 Error）', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: { status: 'no_data',
                                  identity: { session_id: 'S1', zone_id: 'B', scope: SCOPE },
                                  scope_identity: SCOPE_IDENTITY } }
        : null),
    ]).impl)
    await provider.listSessions()
    const res = await provider.latestSnapshot('S1', 'B')
    expect(res.kind).toBe('no_data')
    if (res.kind !== 'no_data') return
    expect(res.sessionId).toBe('S1')
    expect(res.zoneId).toBe('B')
    expect(res.scopeId).toBe(SCOPE)
  })

  it('载荷三配置身份与登记不符即拒绝（config_version / window_config 篡改反例）', async () => {
    const badCfg = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { config_version: 'csi-OTHER-9.9' }) } : null),
    ]).impl)
    await badCfg.listSessions()
    await expect(badCfg.latestSnapshot('S1', 'A')).rejects.toThrow(/配置身份不符/)

    const badWin = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            window_config: { ...WINDOW_CONFIG, window_frames: 999 },
        }) } : null),
    ]).impl)
    await badWin.listSessions()
    await expect(badWin.latestSnapshot('S1', 'A')).rejects.toThrow(/配置身份不符/)
  })

  it('/sessions 未登记配置身份三元组：fail-closed 拒绝（不做默认推断）', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: {
        status: 'ok',
        sessions: [{ session_id: 'S1', label: 'S1', scopes: [{ scope_id: SCOPE }] }],
      } } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11) } : null),
    ]).impl)
    await provider.listSessions()
    await expect(provider.latestSnapshot('S1', 'A')).rejects.toThrow(/元数据/)
  })

  it('zones/series/quality 的 scope_identity 回显与登记不符即拒绝', async () => {
    const badZones = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/zones') ? { status: 200, json: {
        status: 'ok',
        identity: { session_id: 'S1', scope: SCOPE },
        scope_identity: scopeIdentity('sc-OTHER'),
        zones: ['A'],
      } } : null),
    ]).impl)
    await badZones.listSessions()
    await expect(badZones.listZones('S1')).rejects.toThrow(/scope_identity/)

    const badSeries = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series') ? { status: 200, json: {
        ...seriesBody([], 'tok-x', 'A', 0, 0),
        scope_identity: { ...SCOPE_IDENTITY, rules_config_version: 'csi-rules-OTHER' },
      } } : null),
    ]).impl)
    await badSeries.listSessions()
    await expect(badSeries.history('S1', 'A')).rejects.toThrow(/scope_identity/)
  })

  it('分页回显严格合同：offset/limit 缺失或 total 非法一律拒绝', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    // offset 缺失（此前可漏过）
    const noOffset = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series') ? { status: 200, json: {
        ...seriesBody([mk(1), mk(0)], 'tok-no-off', 'A', 0, 2), offset: undefined,
      } } : null),
    ]).impl)
    await noOffset.listSessions()
    await expect(noOffset.history('S1', 'A')).rejects.toThrow(/offset 回声/)

    // limit 与请求不符
    const badLimit = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series') ? { status: 200, json: {
        ...seriesBody([mk(1), mk(0)], 'tok-lim', 'A', 0, 2), limit: 250,
      } } : null),
    ]).impl)
    await badLimit.listSessions()
    await expect(badLimit.history('S1', 'A')).rejects.toThrow(/limit 回声/)

    // total 负数
    const negTotal = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series') ? { status: 200, json: {
        ...seriesBody([mk(1), mk(0)], 'tok-neg', 'A', 0), total: -1,
      } } : null),
    ]).impl)
    await negTotal.listSessions()
    await expect(negTotal.history('S1', 'A')).rejects.toThrow(/total 非法/)

    // total 浮点
    const floatTotal = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/series') ? { status: 200, json: {
        ...seriesBody([mk(1), mk(0)], 'tok-flt', 'A', 0), total: 2.5,
      } } : null),
    ]).impl)
    await floatTotal.listSessions()
    await expect(floatTotal.history('S1', 'A')).rejects.toThrow(/total 非法/)
  })

  it('域级双资格映射：local/scoring 布尔透传，非布尔即拒绝', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            metrics: [
              { dim: 'D1', name: 'peak_density',
                raw: { peak_per_m2: 1.85, unit: 'person/m2' },
                inmv: 91.666667, state: 'valid',
                local_eligible: true, scoring_eligible: true },
              { dim: 'D7', name: 'dwell_online_lower_bound',
                raw: { median_lower_bound_s: 8.4, unit: 's' },
                inmv: null, state: 'missing',
                local_eligible: true, scoring_eligible: false },
              { dim: 'D8', name: 'trend',
                raw: { slope_per_min: 0.4, unit: 'person/min' },
                state: 'diagnostic_only' },
            ],
        }) } : null),
    ]).impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    const d1 = snap.domains.find((d) => d.dimId === 'D1')
    const d7 = snap.domains.find((d) => d.dimId === 'D7')
    const d8 = snap.domains.find((d) => d.dimId === 'D8')
    expect(d1?.localEligible).toBe(true)
    expect(d1?.scoringEligible).toBe(true)
    expect(d7?.localEligible).toBe(true)
    expect(d7?.scoringEligible).toBe(false)
    expect(d8?.localEligible ?? null).toBeNull() // D8 无资格字段，不猜测

    const badBool = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            metrics: [
              { dim: 'D1', name: 'peak_density',
                raw: { peak_per_m2: 1.85, unit: 'person/m2' },
                inmv: 91.666667, state: 'valid',
                local_eligible: true, scoring_eligible: 'false' },
            ],
        }) } : null),
    ]).impl)
    await badBool.listSessions()
    await expect(badBool.latestSnapshot('S1', 'A')).rejects.toThrow(/scoring_eligible/)
  })

  // ---------- 终审收口反例（2026-12-24）：W2 收紧映射 / revision 水位 / 质量报告容错 ----------

  /** 完整窗口边界身份（与 windowBody 默认同口径，可改 revision） */
  function fullWid(index: number, revision: number) {
    return {
      index, revision,
      frame_start: index * 300, frame_end: index * 300 + 299,
      start_ts: index * 10, end_ts: (index * 300 + 299) / 30,
      last_valid_frame: index * 300 + 299,
      last_valid_ts: (index * 300 + 299) / 30,
    }
  }

  it('W2 三维度收紧：authorized 来源与 live 运行方式一律拒绝', async () => {
    const auth = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { data_origin: 'authorized' }) } : null),
    ]).impl)
    await auth.listSessions()
    await expect(auth.latestSnapshot('S1', 'A')).rejects.toThrow(/synthetic/)

    const live = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { run_mode: 'live' }) } : null),
    ]).impl)
    await live.listSessions()
    await expect(live.latestSnapshot('S1', 'A')).rejects.toThrow(/replay/)
  })

  it('csi / level 字段缺失即拒（删除字段不得绕过 null 检查）', async () => {
    const body = windowBody(11) as Record<string, unknown>
    delete body.csi
    const noCsi = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest') ? { status: 200, json: body } : null),
    ]).impl)
    await noCsi.listSessions()
    await expect(noCsi.latestSnapshot('S1', 'A')).rejects.toThrow(/csi/)
  })

  it('detail_missing 字符串 "false" 即拒（不得经 Boolean() 转 true 绕过集合校验）', async () => {
    const bad = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { detail_missing: 'false' }) } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'A')).rejects.toThrow(/detail_missing/)
  })

  it('domain_sets 非字符串成员即拒（不静默过滤后继续映射）', async () => {
    const bad = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            domain_sets: { A: ['D1', 42], V: ['D1'], V_score: ['D1'], critical: ['D1'] },
        }) } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'A')).rejects.toThrow(/非字符串成员/)
  })

  it('非 detail_missing 窗口 V=null 即拒（未知占位仅限历史明细缺失窗口）', async () => {
    const bad = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            domain_sets: { A: ['D1'], V: null, V_score: ['D1'], critical: ['D1'] },
        }) } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'A')).rejects.toThrow(/V 为 null/)
  })

  it('非诊断域缺少双资格字段即拒', async () => {
    const bad = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            metrics: [
              { dim: 'D1', name: 'peak_density',
                raw: { peak_per_m2: 1.85, unit: 'person/m2' },
                inmv: 91.666667, state: 'valid' },
            ],
        }) } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'A')).rejects.toThrow(/local_eligible/)
  })

  it('no_data 窗口人工核查提示抑制（无观测不得展示，独立于 level）', async () => {
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, {
            status: 'no_data',
            human_review: { evidence_checked: true, recommended: true, note: '疑似异常' },
        }) } : null),
    ]).impl)
    await provider.listSessions()
    const snap = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(snap.humanReview).toBeNull()
    expect(snap.humanReviewSuppressed).toContain('无观测')
  })

  it('revision 水位：已观察 revision=2 后，同窗口 revision=1 陈旧响应被拒，更高修订可恢复', async () => {
    let call = 0
    const provider = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/result/latest')) return null
        call += 1
        const rev = call === 1 ? 2 : call === 2 ? 1 : 3
        return { status: 200, json: windowBody(11, { window_id: fullWid(11, rev) }) }
      },
    ]).impl)
    await provider.listSessions()
    const first = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(first.windowId).toBe('W011')
    await expect(provider.latestSnapshot('S1', 'A')).rejects.toThrow(/revision 回退/)
    const third = await unwrapOk(provider.latestSnapshot('S1', 'A'))
    expect(third.generatedAt).toBe(new Date((1766000000 + 11) * 1000).toISOString())
  })

  it('series 分页最终水位对账：分页期间详情提交更高 revision，整次序列拒绝、水位保持、可恢复', async () => {
    const mk = (i: number, rev: number) => ({
      index: i, revision: rev, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', value: 5, headcount: 5,
      peak_density: 0.04,
    })
    let releaseSecond!: () => void
    const secondPageGate = new Promise<void>((r) => { releaseSecond = r })
    let firstPageCalls = 0
    let latestCalls = 0
    const resp = (json: Record<string, unknown>, status = 200) =>
      ({ ok: status >= 200 && status < 300, status,
         json: async () => json }) as unknown as Response
    const fetchImpl = async (input: unknown): Promise<Response> => {
      const path = String(input).replace(/^https?:\/\/[^/]+/, '')
      if (path === '/sessions') return resp(sessionsBody())
      if (path.startsWith('/result/latest')) {
        // 分页期间窗口详情返回 W011 revision 2 → 提交共享水位；
        // 再次请求返回 rev1：陈旧响应必须被拒（水位保持 revision 2）
        latestCalls += 1
        return resp(windowBody(11, { window_id: fullWid(11, latestCalls === 2 ? 1 : 2) }))
      }
      if (path.startsWith('/series')) {
        if (!path.includes('snapshot=')) {
          firstPageCalls += 1
          // 首次首屏为旧冻结视图（W011 rev1）；重查后服务端已推进到 rev2
          const rev = firstPageCalls === 1 ? 1 : 2
          return resp(seriesBody([mk(11, rev)], 'tok-x', 'A', 0, 2))
        }
        await secondPageGate // 第二页受控延迟：期间并发详情请求落地
        return resp(seriesBody([mk(10, 1)], 'tok-x', 'A', 1, 2))
      }
      return resp({ status: 'fault', detail: 'not found' }, 404)
    }
    const provider = new HttpProvider('', fetchImpl as unknown as typeof fetch)
    await provider.listSessions()

    const histPromise = provider.history('S1', 'A')
    await new Promise((r) => setTimeout(r, 20)) // 首屏已返回，第二页在等待门
    await unwrapOk(provider.latestSnapshot('S1', 'A')) // 提交 revision 2 水位
    releaseSecond()
    // 整次序列含 revision 1（低于已提交水位 2）：必须整体拒绝，不部分提交
    await expect(histPromise).rejects.toThrow(/已推进/)
    // 水位保持 revision 2：陈旧 latest 被拒，同 revision 详情仍合法
    await expect(provider.latestSnapshot('S1', 'A')).rejects.toThrow(/revision 回退/)
    // 合法后续查询可恢复：服务端已推进的首屏（rev2）+ 续页正常返回
    const hist = await provider.history('S1', 'A')
    expect(hist).toHaveLength(2)
  })

  it('窗口边界时间身份缺失即拒：缺 start_ts / last_valid 不成对', async () => {
    const noStart = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { window_id: {
            index: 11, revision: 1, frame_start: 3300, frame_end: 3599,
            end_ts: (3599) / 30,
            last_valid_frame: 3599, last_valid_ts: 3599 / 30,
        } }) } : null),
    ]).impl)
    await noStart.listSessions()
    await expect(noStart.latestSnapshot('S1', 'A')).rejects.toThrow(/start_ts/)

    const unpaired = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: windowBody(11, { window_id: {
            index: 11, revision: 1, frame_start: 3300, frame_end: 3599,
            start_ts: 110, end_ts: 3599 / 30,
            last_valid_ts: 3599 / 30,  // last_valid_frame 缺失：不成对
        } }) } : null),
    ]).impl)
    await unpaired.listSessions()
    await expect(unpaired.latestSnapshot('S1', 'A')).rejects.toThrow(/成对出现/)
  })

  it('no_data 响应 scope_identity 与登记不符即拒（合法空结果同样核验配置身份）', async () => {
    const bad = new HttpProvider('', makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/result/latest')
        ? { status: 200, json: { status: 'no_data',
                                  identity: { session_id: 'S1', zone_id: 'B', scope: SCOPE },
                                  scope_identity: scopeIdentity('sc-OTHER') } } : null),
    ]).impl)
    await bad.listSessions()
    await expect(bad.latestSnapshot('S1', 'B')).rejects.toThrow(/scope_identity/)
  })

  it('series 分页合同严格化：points 非数组 / 负 index / total 超限 / from 回显不符即拒', async () => {
    const mkPoint = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', headcount: 5, peak_density: 0.04,
    })
    let mode: 'points' | 'negidx' | 'bigtotal' | 'fromecho' = 'points'
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => {
        if (!p.startsWith('/series')) return null
        const b = seriesBody([mkPoint(0)], 'tok-strict')
        if (mode === 'points') return { status: 200, json: { ...b, points: 'nope' } }
        if (mode === 'negidx') {
          return { status: 200, json: seriesBody([{ ...mkPoint(0), index: -1 }], 'tok-strict') }
        }
        if (mode === 'bigtotal') return { status: 200, json: { ...b, total: 2_000_000 } }
        return { status: 200, json: {
          ...b, identity: { ...(b.identity as Record<string, unknown>), from: 5 },
        } }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    await expect(provider.listWindows('S1', 'A')).rejects.toThrow(/points/)
    mode = 'negidx'
    await expect(provider.listWindows('S1', 'A')).rejects.toThrow(/非负严格整数 index/)
    mode = 'bigtotal'
    await expect(provider.listWindows('S1', 'A')).rejects.toThrow(/total/)
    mode = 'fromecho'
    await expect(provider.listWindows('S1', 'A')).rejects.toThrow(/metric\/from\/to/)
  })

  it('qualityReport 单区域身份错配被容错：该区域记问题，其余合法区域正常入报告', async () => {
    const mk = (i: number) => ({
      index: i, revision: 1, start_ts: i * 10, end_ts: i * 10 + 9.9,
      generated_at: 1766000000 + i, status: 'ok', headcount: 5, peak_density: 0.04,
    })
    const { impl } = makeFetch([
      (p) => (p === '/sessions' ? { status: 200, json: sessionsBody() } : null),
      (p) => (p.startsWith('/zones') ? { status: 200, json: zonesBody() } : null),
      (p) => {
        if (p.startsWith('/quality/latest')) {
          const zone = /zone_id=([^&]+)/.exec(p)?.[1] ?? 'A'
          if (zone === 'A') {
            // 身份错配反例：请求 A，返回 B 的身份
            return { status: 200, json: qualityLatestBody('B') }
          }
          return { status: 200, json: qualityLatestBody('B') }
        }
        if (!p.startsWith('/series')) return null
        const zone = /zone_id=([^&]+)/.exec(p)?.[1] ?? 'A'
        return { status: 200, json: seriesBody([mk(0)], `tok-q-${zone}`, zone) }
      },
    ])
    const provider = new HttpProvider('', impl)
    await provider.listSessions()
    const report = await provider.qualityReport('S1')
    const mismatch = report.issues.find((i) => i.code === 'latest_quality_identity_mismatch')
    expect(mismatch?.zoneId).toBe('A')
    expect(mismatch?.severity).toBe('critical')
    // B 区域正常消费：两区域各 1 个 ok 窗口均计入
    expect(report.okWindowCount).toBe(2)
    expect(report.issues.filter((i) => i.code === 'history_series_unavailable')).toHaveLength(0)
  })
})
