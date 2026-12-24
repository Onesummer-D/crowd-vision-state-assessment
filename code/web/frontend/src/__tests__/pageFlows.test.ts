/**
 * 页面级流程反例测试（限定收尾 C）：真实路由 + 真实组件 + 可控延迟/失败 provider。
 * 覆盖复审清单：下钻后切换区域/会话、历史窗口快速切换、延迟旧请求覆盖、
 * 请求失败无残留、no_data 区域下钻与质量问题定位、非法 query 回退。
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../App.vue'
import { fixtureProvider } from '../providers/fixtureProvider'
import type { DataProvider } from '../providers/types'
import { appStore } from '../state/appStore'

const routes = [
  { path: '/', name: 'overview', component: () => import('../pages/OverviewPage.vue') },
  { path: '/zone', name: 'zone', component: () => import('../pages/ZonePage.vue') },
  { path: '/history', name: 'history', component: () => import('../pages/HistoryPage.vue') },
  { path: '/quality', name: 'quality', component: () => import('../pages/QualityPage.vue') },
  { path: '/device', name: 'device', component: () => import('../pages/DevicePage.vue') },
  { path: '/about', name: 'about', component: () => import('../pages/AboutPage.vue') },
]

function makeRouter(initial: string) {
  const router = createRouter({ history: createMemoryHistory(), routes })
  return router.push(initial).then(() => router)
}

async function mountAt(url: string) {
  const router = await makeRouter(url)
  const wrapper = mount(App, {
    global: {
      plugins: [router],
      stubs: { TrendChart: true }, // jsdom 无 canvas，图表渲染不在本测试范围
    },
  })
  await flushPromises()
  return { wrapper, router }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

function swapProvider(p: DataProvider) {
  ;(appStore as unknown as { provider: DataProvider }).provider = p
}

/** 包装 provider：snapshotByWindow 注入可控延迟（其余方法直通 fixture） */
function delayedSnapshotProvider(ms: number): DataProvider {
  return {
    ...fixtureProvider,
    async snapshotByWindow(sessionId: string, zoneId: string, windowId: string) {
      await sleep(ms)
      return fixtureProvider.snapshotByWindow(sessionId, zoneId, windowId)
    },
  }
}

const originalProvider = appStore.provider

beforeEach(async () => {
  swapProvider(originalProvider)
  await appStore.init()
  appStore.selectZone('A')
})

afterEach(() => {
  swapProvider(originalProvider)
})

describe('区域详情：下钻后的连续操作（旧 query 不得强制恢复旧选择）', { timeout: 20000 }, () => {
  it('下钻 S1/D 后选择区域 A，停留在 A（不被 ?zone=D 拉回）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=D')
    expect(wrapper.text()).toContain('三元组：S1 / D / W038')
    await wrapper.find('#zone-select').setValue('A')
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    expect(wrapper.text()).not.toContain('三元组：S1 / D /')
  })

  it('下钻 S1/D 后切换会话 S2，内容切换到 S2（不被旧路由拉回 S1）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=D')
    expect(wrapper.text()).toContain('三元组：S1 / D / W038')
    await appStore.selectSession('S2')
    await flushPromises()
    // S2 无 D 区域：回退到 S2 首区域 A；三元组会话必须为 S2
    expect(wrapper.text()).toContain('三元组：S2 / A / W012')
    expect(wrapper.text()).not.toContain('三元组：S1 /')
  })

  it('非法 session/zone query 安全回退（不崩溃、不残留）', async () => {
    const { wrapper } = await mountAt('/zone?session=XX&zone=99&window=W999')
    await flushPromises()
    // 非法会话被忽略（保持当前会话 S1）；非法区域回退首区域；非法窗口回退最新窗口
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })
})

describe('区域详情：异步竞争反例', { timeout: 20000 }, () => {
  it('可控延迟旧窗口请求不得覆盖当前窗口结果', async () => {
    swapProvider(delayedSnapshotProvider(60))
    const { wrapper } = await mountAt('/zone?session=S1&zone=A')
    await sleep(80) // 等待初始慢加载完成
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    // 快速连续切换：W034（慢）→ W038（快），最终必须停在 W038
    await wrapper.find('#window-select').setValue('W034')
    await wrapper.find('#window-select').setValue('W038')
    await sleep(120)
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    expect(wrapper.text()).not.toContain('三元组：S1 / A / W034')
  })

  it('请求失败：可见错误状态且无残留旧数据', async () => {
    swapProvider({
      ...fixtureProvider,
      async listZones() {
        throw new Error('network down（合成故障注入）')
      },
    })
    const { wrapper } = await mountAt('/zone?session=S1&zone=A')
    await flushPromises()
    const alert = wrapper.find('[role="alert"]')
    expect(alert.exists()).toBe(true)
    expect(alert.text()).toContain('network down')
    expect(wrapper.text()).not.toContain('三元组：S1 / A /')
  })

  it('旧区域快照请求晚返回不得覆盖当前区域（zone 级 epoch 守卫）', async () => {
    let releaseA!: () => void
    const gateA = new Promise<void>((r) => {
      releaseA = r
    })
    swapProvider({
      ...fixtureProvider,
      async snapshotByWindow(sessionId: string, zoneId: string, windowId: string) {
        if (zoneId === 'A') await gateA // A 的首个快照请求卡在门后
        return fixtureProvider.snapshotByWindow(sessionId, zoneId, windowId)
      },
    })
    const { wrapper } = await mountAt('/zone?session=S1&zone=A')
    // A 请求在门后；切换到 B（store 触发 load + epoch 前移）
    await wrapper.find('#zone-select').setValue('B')
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / B /')
    releaseA() // A 的迟到响应随后到达，必须被代次守卫丢弃
    await sleep(60)
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / B /')
    expect(wrapper.text()).not.toContain('三元组：S1 / A /')
  })
})

describe('历史回溯：窗口快速切换与 no_data 下钻', { timeout: 20000 }, () => {
  it('历史窗口快速切换后详情与最终选择一致', async () => {
    const { wrapper } = await mountAt('/history')
    await flushPromises()
    expect(wrapper.text()).toContain('窗口详情：S1 / A / W038')
    await wrapper.find('#hist-window-select').setValue('W034')
    await wrapper.find('#hist-window-select').setValue('W031')
    await flushPromises()
    expect(wrapper.text()).toContain('窗口详情：S1 / A / W031')
    // 历史回放不回放域明细、不回填面积
    expect(wrapper.text()).toContain('历史回放 · 域明细不回放')
  })

  it('no_data 区域 C 可下钻并展示 no_data 窗口（质量页可定位）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=C')
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / C / W038')
    expect(wrapper.text()).toContain('no_window_data')

    const quality = await mountAt('/quality')
    for (const btn of quality.wrapper.findAll('button.btn')) await btn.trigger('click') // 展开全部问题行
    await flushPromises()
    const link = quality.wrapper.find('a[href*="/zone?session=S1&zone=C"]')
    expect(link.exists()).toBe(true)
  })
})

describe('总览：异步质量结果先核验代次再写入（限定收尾 C）', { timeout: 20000 }, () => {
  it('S1 质量响应严格迟于 S2（门控保证逆序），不得覆盖 S2', async () => {
    // 可控门控：S1 质量报告卡在门后，先放 S2 落地再释放 S1，保证响应逆序到达
    let releaseS1!: () => void
    let s1Waiting = false
    const gateS1 = new Promise<void>((resolve) => {
      releaseS1 = resolve
    })
    swapProvider({
      ...fixtureProvider,
      async qualityReport(sessionId: string) {
        if (sessionId === 'S1') {
          s1Waiting = true // 确认 S1 已进入等待
          await gateS1
        }
        return fixtureProvider.qualityReport(sessionId)
      },
    })
    const { wrapper } = await mountAt('/')
    // S1 快照已到、质量报告卡在门后；切换会话
    await appStore.selectSession('S2')
    await flushPromises()
    // 释放前确认：S1 确实在等待，且 S2 已成功落地（S2 质量内容可见）
    expect(s1Waiting).toBe(true)
    expect(wrapper.text()).toContain('区域 C 本窗口无数据')
    expect(wrapper.text()).not.toContain('边缘节点心跳丢失')
    releaseS1() // S1 迟到响应随后到达，必须被代次守卫丢弃
    await sleep(30)
    await flushPromises()
    // S2 内容保持；S1 特有的 D 区故障消息不得出现
    expect(wrapper.text()).toContain('区域 C 本窗口无数据')
    expect(wrapper.text()).not.toContain('边缘节点心跳丢失')
    // 同窗汇总 KPI 为 S2 口径（9+3=12），不是 S1 的 24
    const kpi = wrapper.find('.grid-kpi').text()
    expect(kpi).toContain('12')
    expect(kpi).not.toContain('24')
  })
})

describe('区域详情：冷启动深链接（限定收尾 C）', { timeout: 20000 }, () => {
  it('会话列表未初始化时忽略 S2 意图，初始化完成后正确消费（三元组 S2/B）', async () => {
    let calls = 0
    swapProvider({
      ...fixtureProvider,
      async listSessions() {
        calls += 1
        if (calls === 1) return [] // 首次为空，模拟会话尚未初始化
        await sleep(60)
        return fixtureProvider.listSessions()
      },
    })
    await appStore.init() // 会话列表置空（冷启动态）
    const { wrapper } = await mountAt('/zone?session=S2&zone=B')
    await sleep(150)
    await flushPromises()
    // 初始化完成后补消费一次性路由意图
    expect(wrapper.text()).toContain('三元组：S2 / B / W012')
  })
})

describe('区域详情：历史评分资格不回放（限定收尾 A）', { timeout: 20000 }, () => {
  it('历史无数据窗口 W034/W035 不继承最新窗口 V/V_score，且显示不可用占位（区别于 0）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=A')
    await flushPromises()
    // 最新窗口：资格完整（|V| = 3）
    expect(wrapper.text()).toContain('|V| = 3')
    for (const wid of ['W034', 'W035']) {
      await wrapper.find('#window-select').setValue(wid)
      await flushPromises()
      expect(wrapper.text()).toContain('历史回放 · 域明细不回放')
      // 未知占位：不得显示为 0，也不得继承最新窗口的 |V| = 3
      expect(wrapper.text()).toContain('|V| = —（历史不回放，未知）')
      expect(wrapper.text()).toContain('|V_score| = —（历史不回放，未知）')
      expect(wrapper.text()).toContain('评分资格不可用')
      expect(wrapper.text()).not.toContain('|V| = 3')
    }
  })
})

describe('历史回溯：详情失败局部化并可恢复（限定收尾 C）', { timeout: 20000 }, () => {  it('详情请求失败仅作用于详情区，历史趋势保留，重选窗口恢复正常', async () => {
    swapProvider({
      ...fixtureProvider,
      async snapshotByWindow(sessionId: string, zoneId: string, windowId: string) {
        if (windowId === 'W034') throw new Error('detail boom（合成故障注入）')
        return fixtureProvider.snapshotByWindow(sessionId, zoneId, windowId)
      },
    })
    const { wrapper } = await mountAt('/history')
    await flushPromises()
    expect(wrapper.text()).toContain('窗口详情：S1 / A / W038')
    await wrapper.find('#hist-window-select').setValue('W034')
    await flushPromises()
    // 错误可见，但不升级为整页错误：页面级错误横幅不得出现，趋势卡片保留
    expect(wrapper.text()).toContain('窗口详情加载失败：detail boom')
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1) // 仅详情区局部错误
    expect(wrapper.find('.card').exists()).toBe(true)
    // 失败后允许重新选择并恢复正常展示
    await wrapper.find('#hist-window-select').setValue('W038')
    await flushPromises()
    expect(wrapper.text()).toContain('窗口详情：S1 / A / W038')
    expect(wrapper.text()).not.toContain('detail boom')
  })
})

describe('总览：趋势请求失败局部提示（W1 技术债务）', { timeout: 20000 }, () => {
  it('趋势加载失败可见且不摧毁总览数据', async () => {
    swapProvider({
      ...fixtureProvider,
      async history() {
        throw new Error('trend down（合成故障注入）')
      },
    })
    const { wrapper } = await mountAt('/')
    await flushPromises()
    expect(wrapper.text()).toContain('趋势加载失败')
    expect(wrapper.text()).toContain('trend down')
    // 总览 KPI 与区域卡不受影响（S1 人数 24）
    expect(wrapper.find('.grid-kpi').text()).toContain('24')
    expect(wrapper.findAll('.zone-card').length).toBeGreaterThan(0)
  })
})

describe('总览：返回数据身份校验（fail-closed，W1 技术债务整改）', { timeout: 20000 }, () => {
  it('同会话错误区域混入（返回快照区域标签与请求不符）：剔除、身份声明可见、汇总置空', async () => {
    swapProvider({
      ...fixtureProvider,
      async latestSnapshot(sessionId: string, zoneId: string) {
        if (zoneId === 'A') {
          const base = await fixtureProvider.latestSnapshot(sessionId, 'A')
          if (base.kind !== 'ok') return base
          // 请求 A 但返回标签错位的 X 记录（同会话错误区域混入）
          return { kind: 'ok' as const, snapshot: { ...base.snapshot, zoneId: 'X', counts: { ...base.snapshot.counts, headcount: 999 } } }
        }
        return fixtureProvider.latestSnapshot(sessionId, zoneId)
      },
    })
    const { wrapper } = await mountAt('/')
    await flushPromises()
    expect(wrapper.text()).toContain('S1/X') // 身份异常说明可见
    expect(wrapper.text()).toContain('同窗汇总 KPI 已置空')
    // 伪造人数不出现在任何卡片或 KPI；合法区域卡片仍可查看（A 无合法记录，剩 B/C/D）
    expect(wrapper.text()).not.toContain('999')
    expect(wrapper.findAll('.zone-card').length).toBe(3)
    expect(wrapper.find('.grid-kpi').text()).not.toContain('999')
  })

  it('质量报告返回身份不符：拒绝写入，局部提示可见', async () => {
    swapProvider({
      ...fixtureProvider,
      async qualityReport(sessionId: string) {
        const report = await fixtureProvider.qualityReport(sessionId)
        return { ...report, sessionId: 'SX' } // 伪造身份
      },
    })
    const { wrapper } = await mountAt('/')
    await flushPromises()
    expect(wrapper.text()).toContain('质量报告身份不符')
    expect(wrapper.text()).toContain('已拒绝展示')
    // 伪造会话的质量问题条目不得出现（区域卡 statusReason 属合法快照，不在此列）
    expect(wrapper.text()).not.toContain('区域 D 边缘节点心跳丢失')
  })

  it('历史趋势返回身份不符：拒绝展示并局部提示', async () => {
    swapProvider({
      ...fixtureProvider,
      async history(sessionId: string, zoneId: string) {
        const points = await fixtureProvider.history(sessionId, zoneId)
        return points.map((p) => ({ ...p, zoneId: 'ZZ' })) // 伪造身份
      },
    })
    const { wrapper } = await mountAt('/')
    await flushPromises()
    expect(wrapper.text()).toContain('历史返回身份不符')
    expect(wrapper.text()).toContain('已拒绝展示')
    // 总览数据不受影响
    expect(wrapper.find('.grid-kpi').text()).toContain('24')
  })
})

describe('总览：逐请求绑定身份核验（最小合并检查点）', { timeout: 20000 }, () => {
  it('合法区域 A/B 响应互换：绑定核验识别，汇总置空、其余合法卡片保留', async () => {
    swapProvider({
      ...fixtureProvider,
      async latestSnapshot(sessionId: string, zoneId: string) {
        // 响应互换：请求 A 返回 B 的快照，请求 B 返回 A 的快照（均属合法清单）
        const target = zoneId === 'A' ? 'B' : zoneId === 'B' ? 'A' : zoneId
        return fixtureProvider.latestSnapshot(sessionId, target)
      },
    })
    const { wrapper } = await mountAt('/')
    await flushPromises()
    expect(wrapper.text()).toContain('响应与请求不符')
    expect(wrapper.text()).toContain('同窗汇总 KPI 已置空')
    // A/B 记录全部隔离：卡片仅余合法 C/D，伪造互换值不展示
    expect(wrapper.findAll('.zone-card')).toHaveLength(2)
    const cardText = wrapper.findAll('.zone-card').map((c) => c.text()).join('')
    expect(cardText).not.toContain('区域 A')
    expect(cardText).not.toContain('区域 B')
    // 三个同窗汇总 KPI 恒 null，不输出 18+6 等误导值
    expect(wrapper.find('.grid-kpi').text()).not.toContain('24')
  })
})
