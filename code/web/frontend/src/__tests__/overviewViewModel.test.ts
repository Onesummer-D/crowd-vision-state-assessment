import { describe, expect, it } from 'vitest'
import { buildOverview, STATUS_LABEL } from '../viewmodels/overviewViewModel'
import { snapshots } from '../fixtures/demoFixtures'

const s1 = snapshots.filter((s) => s.sessionId === 'S1')

describe('buildOverview KPI 口径', () => {
  const model = buildOverview('S1', s1)

  it('同步窗口才可求和：18 + 6 = 24（C 缺失、D 故障不计）', () => {
    expect(model.kpi.totalHeadcount.value).toBe(24)
    expect(model.kpi.totalHeadcount.caliber).toContain('求和')
  })

  it('峰值密度取最大值而非平均：max(0.857…, 0.48) ≈ 0.8571428571', () => {
    expect(model.kpi.peakDensity.value).toBeCloseTo(0.8571428571, 9)
    expect(model.kpi.peakDensity.caliber).toContain('最大值')
  })

  it('CSI 恒 null，口径说明正式指标未启用', () => {
    expect(model.kpi.csi.value).toBeNull()
    expect(model.kpi.csi.caliber).toContain('未启用')
  })

  it('有效帧覆盖为各区域平均：(0.98+0.44)/2 = 0.71', () => {
    expect(model.kpi.frameCoverage.value).toBeCloseTo(0.71, 9)
  })

  it('覆盖四态：ok / not_evaluable / no_data / fault 全部存在', () => {
    const statuses = model.zoneCards.map((c) => c.status)
    expect(new Set(statuses)).toEqual(new Set(['ok', 'not_evaluable', 'no_data', 'fault']))
  })

  it('不同步窗口禁止加总', () => {
    const mixed = buildOverview('S1', [s1[0], { ...s1[1], windowId: 'W099' }])
    expect(mixed.kpi.totalHeadcount.caliber).toContain('不同步') // syncNote 提示
    expect(mixed.syncNote).toContain('禁止')
  })
})

describe('STATUS_LABEL 四态文字双编码', () => {
  it('fault 标签存在（第四态不得遗漏）', () => {
    expect(STATUS_LABEL.fault).toBe('设备故障')
    expect(STATUS_LABEL.ok).toBe('数据可用')
    expect(STATUS_LABEL.not_evaluable).toBe('不可评估')
    expect(STATUS_LABEL.no_data).toBe('暂无数据')
  })
})
