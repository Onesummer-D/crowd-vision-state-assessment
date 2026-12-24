/**
 * selectScope 并发切换乱序完成反例（终审收口 2026-12-24）。
 *
 * appStore 的 module 级 provider 绑定无法事后替换，故以 vi.mock 注入
 * 可编程 provider（按 scope 可配置延迟、记录每次身份写入），验证：
 * - 两次 selectScope 乱序完成时，迟到写入不得把 provider 写回旧 scope；
 * - 提交时重断言生效身份并推进 epoch（切换窗口内启动的半旧请求一并失效）。
 */
import { describe, expect, it, vi } from 'vitest'

const race = vi.hoisted(() => ({
  writes: [] as string[],
  bySession: new Map<string, string>(),
  delays: {} as Record<string, number>,
  scopesDelay: {} as Record<string, number>,
  /** listScopes 按调用计划：每次调用消费一条 {delay, fail}，用完默认即时成功 */
  scopesPlan: {} as Record<string, Array<{ delay: number; fail: boolean }>>,
  twoSessions: false,
}))

vi.mock('../providers', () => ({
  resolveMode: () => 'http',
  createProvider: () => ({
    kind: 'http',
    async listSessions() {
      const base = [{ sessionId: 'S1', label: 'S1', recordedAt: '—', note: 'mock' }]
      if (!race.twoSessions) return base
      return [...base, { sessionId: 'S2', label: 'S2', recordedAt: '—', note: 'mock' }]
    },
    async listZones() {
      return ['A']
    },
    async listScopes(sessionId: string) {
      const plan = race.scopesPlan[sessionId]?.shift()
        ?? { delay: race.scopesDelay[sessionId] ?? 0, fail: false }
      await new Promise((r) => setTimeout(r, plan.delay))
      if (plan.fail) throw new Error('模拟 listScopes 解析失败')
      return ['scope-a', 'scope-b']
    },
    async selectScope(sessionId: string, scopeId: string) {
      await new Promise((r) => setTimeout(r, race.delays[scopeId] ?? 0))
      race.writes.push(scopeId)
      race.bySession.set(sessionId, scopeId)
    },
    currentScope(sessionId: string) {
      return race.bySession.get(sessionId) ?? null
    },
  }),
}))

import { appStore } from '../state/appStore'

describe('selectScope 并发切换（终审收口反例）', () => {
  it('两次切换乱序完成：最终生效身份为后提交的 scope，迟到写入被恢复', async () => {
    race.delays['scope-a'] = 60
    race.delays['scope-b'] = 5
    await appStore.init()
    const first = appStore.selectScope('scope-a')
    const second = appStore.selectScope('scope-b')
    await Promise.all([first, second])
    expect(appStore.state.currentScopeId).toBe('scope-b')
    // provider 的最终一次身份写入必须是恢复后的已提交身份（scope-b），
    // 不得停留在迟到完成的 scope-a
    expect(race.writes[race.writes.length - 1]).toBe('scope-b')
    expect(race.bySession.get('S1')).toBe('scope-b')
  })

  it('单次切换：提交时重断言生效身份，切换前代次失效、新代次不受影响', async () => {
    race.delays = {}
    await appStore.init()
    const g = appStore.createRequestGuard()
    const genBefore = g.begin()
    await appStore.selectScope('scope-a')
    expect(appStore.state.currentScopeId).toBe('scope-a')
    // epoch 在切换前已前移：旧代次必须判 stale（半旧请求不得落地）
    expect(g.isStale(genBefore)).toBe(true)
    expect(race.bySession.get('S1')).toBe('scope-a')
  })

  it('两次切换在提交阶段交错完成：串行守卫保证最终身份为最新选择', async () => {
    race.delays = { 'scope-a': 60 }
    race.scopesDelay = {}
    await appStore.init()
    const first = appStore.selectScope('scope-a') // 慢切换先行，进入 provider await
    await new Promise((r) => setTimeout(r, 10))   // 第一阶段交错点：慢切换仍在途
    const second = appStore.selectScope('scope-b') // 新切换排队，待慢切换锁释放
    await Promise.all([first, second])
    expect(appStore.state.currentScopeId).toBe('scope-b')
    // provider 最终一次身份写入必须是最新选择，不得停留在交错完成的 scope-a
    expect(race.writes[race.writes.length - 1]).toBe('scope-b')
    expect(race.bySession.get('S1')).toBe('scope-b')
  })

  it('切换发起后、provider 完成前真正启动的请求：提交后必须 stale（半旧请求作废）', async () => {
    race.delays = { 'scope-a': 60 }
    race.scopesPlan = {}
    await appStore.init()
    const switching = appStore.selectScope('scope-a')
    // 切换已发起（epoch 同步前移），provider 仍在 await：此刻启动的请求
    // 持有新代次但 provider 仍是旧 scope（真实“半旧请求”）
    await new Promise((r) => setTimeout(r, 10))
    const g = appStore.createRequestGuard()
    const genMid = g.begin()
    expect(g.isStale(genMid)).toBe(false) // 提交完成前尚不能判 stale
    await switching
    // 提交时再次失效：切换窗口内启动的半旧请求不得携带旧身份落地
    expect(g.isStale(genMid)).toBe(true)
    expect(appStore.state.currentScopeId).toBe('scope-a')
    expect(race.bySession.get('S1')).toBe('scope-a')
  })

  it('S1→S2→S1 真实交错：S2 慢解析在途时切回 S1，S2 迟到成功不得倒写', async () => {
    race.delays = {}
    race.scopesPlan = { S2: [{ delay: 60, fail: false }] } // 仅 S2 首次解析慢
    race.twoSessions = true
    race.bySession.set('S1', 'scope-b')
    race.bySession.set('S2', 'scope-a')
    await appStore.init()
    // 不 await：S2 解析（60ms）仍在途时立即切回 S1，形成真实异步交错
    const toS2 = appStore.selectSession('S2')
    const toS1 = appStore.selectSession('S1')
    await Promise.all([toS2, toS1])
    expect(appStore.state.currentSessionId).toBe('S1')
    // S2 的迟到解析不得把 S1 的身份倒写为 S2 的 scope-a
    expect(appStore.state.currentScopeId).toBe('scope-b')
    await new Promise((r) => setTimeout(r, 100)) // 等待 S2 迟到解析落地后仍一致
    expect(appStore.state.currentSessionId).toBe('S1')
    expect(appStore.state.currentScopeId).toBe('scope-b')
  })

  it('S1→S2→S1 真实交错：S2 解析迟到失败不得清空 S1 已解析身份', async () => {
    race.delays = {}
    race.scopesPlan = { S2: [{ delay: 60, fail: true }] }
    race.twoSessions = true
    race.bySession.set('S1', 'scope-b')
    race.bySession.set('S2', 'scope-a')
    await appStore.init()
    const toS2 = appStore.selectSession('S2') // S2 解析将在 60ms 后失败
    const toS1 = appStore.selectSession('S1')
    await Promise.all([toS1, toS2])
    expect(appStore.state.currentSessionId).toBe('S1')
    await new Promise((r) => setTimeout(r, 100)) // S2 迟到失败落地：不得清空 S1 身份
    // S2 的迟到失败不得把 S1 已解析身份清空
    expect(appStore.state.currentScopeId).toBe('scope-b')
  })

  it('会话往返期间排队的旧 scope 选择不得覆盖新的有效身份', async () => {
    race.delays = { 'scope-a': 60 }
    race.scopesPlan = {}
    race.twoSessions = true
    race.bySession.set('S1', 'scope-b')
    race.bySession.set('S2', 'scope-a')
    await appStore.init()
    const pending = appStore.selectScope('scope-a') // 慢选择在途（provider 60ms）
    await new Promise((r) => setTimeout(r, 10))
    await appStore.selectSession('S2')
    await appStore.selectSession('S1') // 回到 S1：有效身份恢复为 scope-b
    expect(appStore.state.currentSessionId).toBe('S1')
    expect(appStore.state.currentScopeId).toBe('scope-b')
    await pending // 迟到选择提交时必须被序号/会话守卫作废
    // 排队的旧 scope 选择不得把 provider 写回 scope-a
    expect(race.bySession.get('S1')).toBe('scope-b')
    expect(appStore.state.currentScopeId).toBe('scope-b')
  })
})
