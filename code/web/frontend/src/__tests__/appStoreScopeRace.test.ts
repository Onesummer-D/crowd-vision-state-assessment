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
      await new Promise((r) => setTimeout(r, race.scopesDelay[sessionId] ?? 0))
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

  it('切换期间启动的旧代次请求在落地前即被判 stale（半旧请求不得落地）', async () => {
    race.delays = { 'scope-a': 40 }
    await appStore.init()
    const g = appStore.createRequestGuard()
    const gen = g.begin() // 切换前启动的“旧 scope 请求”
    const p = appStore.selectScope('scope-a')
    await new Promise((r) => setTimeout(r, 10)) // 切换已提交 epoch，provider 仍在 await
    expect(g.isStale(gen)).toBe(true)
    await p
    expect(appStore.state.currentScopeId).toBe('scope-a')
  })

  it('S1→S2→S1 快速往返：S2 的迟到 scope 解析不得倒写回 S1', async () => {
    race.delays = {}
    race.scopesDelay = { S2: 60 } // S2 的 listScopes 慢解析
    race.twoSessions = true
    race.bySession.set('S1', 'scope-b')
    race.bySession.set('S2', 'scope-a')
    await appStore.init()
    await appStore.selectSession('S2') // resolveScope(S2) 在途（60ms）
    await appStore.selectSession('S1') // 立刻返回 S1，其解析即时完成
    await new Promise((r) => setTimeout(r, 100)) // 等待 S2 迟到解析落地
    expect(appStore.state.currentSessionId).toBe('S1')
    // S2 的迟到解析必须被会话守卫拒绝，不得把 S1 的身份倒写为 S2 的 scope-a
    expect(appStore.state.currentScopeId).toBe('scope-b')
  })
})
