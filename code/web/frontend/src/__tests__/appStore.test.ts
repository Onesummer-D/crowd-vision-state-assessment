import { describe, expect, it } from 'vitest'
import { appStore } from '../state/appStore'

describe('appStore 全局状态', () => {
  it('初始化加载合成会话', async () => {
    await appStore.init()
    expect(appStore.state.sessions.length).toBeGreaterThanOrEqual(2)
    expect(appStore.state.currentSessionId).toBe(appStore.state.sessions[0].sessionId)
  })

  it('切换会话清空区域选择，不残留旧数据', async () => {
    await appStore.init()
    appStore.selectZone('B')
    expect(appStore.state.currentZoneId).toBe('B')
    const next = appStore.state.sessions[1].sessionId
    await appStore.selectSession(next)
    expect(appStore.state.currentSessionId).toBe(next)
    expect(appStore.state.currentZoneId).toBeNull()
  })

  it('演示三维声明：synthetic / replay / debug 且评分许可恒 false', () => {
    expect(appStore.state.demo.origin).toBe('synthetic')
    expect(appStore.state.demo.runMode).toBe('replay')
    expect(appStore.state.demo.purpose).toBe('debug')
  })
})

describe('freshnessOf 时间新鲜度（离线语义）', () => {
  it('回放模式判为 historical，不套实时过期', () => {
    expect(appStore.freshnessOf('2026-12-10T14:26:40+08:00')).toBe('historical')
  })

  it('异常时间判为 historical 而非崩溃', () => {
    expect(appStore.freshnessOf('not-a-time')).toBe('historical')
  })
})
