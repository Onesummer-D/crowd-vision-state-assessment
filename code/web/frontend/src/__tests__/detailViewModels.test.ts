import { describe, expect, it } from 'vitest'
import { buildQualityView, buildTrend, buildZoneDetail } from '../viewmodels/detailViewModels'
import { historyOf, qualityOf, snapshots } from '../fixtures/demoFixtures'

describe('buildTrend 历史序列', () => {
  const trend = buildTrend(historyOf('S1', 'A'))

  it('缺失窗口保留 null（留断点），禁止填零', () => {
    expect(trend.headcounts.some((v) => v === null)).toBe(true)
    expect(trend.gapWindows).toBeGreaterThan(0)
  })

  it('真实 0 值窗口存在且与缺失区分', () => {
    expect(trend.headcounts).toContain(0)
    expect(trend.zeroWindows).toBeGreaterThan(0)
  })

  it('序列长度与源点一致', () => {
    expect(trend.headcounts.length).toBe(historyOf('S1', 'A').length)
  })
})

describe('buildZoneDetail 语义', () => {
  const zoneA = buildZoneDetail(snapshots.find((s) => s.zoneId === 'A')!)
  const zoneB = buildZoneDetail(snapshots.find((s) => s.zoneId === 'B')!)

  it('D7 接线 pending 标注', () => {
    const d7 = zoneA.metrics.find((m) => m.dimId === 'D7')!
    expect(d7.pendingIntegration).toBe(true)
  })

  it('D2/D5 pending 占位无数值', () => {
    const d2 = zoneA.metrics.find((m) => m.dimId === 'D2')!
    expect(d2.valueRaw).toBeNull()
    expect(d2.valueScore).toBeNull()
  })

  it('degraded 值可展示但不进入适用集合', () => {
    const d1b = zoneB.metrics.find((m) => m.dimId === 'D1')!
    expect(d1b.degraded).toBe(true)
    expect(d1b.valueRaw).not.toBeNull()
    expect(d1b.inApplicableSet).toBe(false)
  })

  it('适用集合覆盖信息 |V|/|A| 仅作说明', () => {
    expect(zoneA.coverageInfo).toContain('|A| = 4')
  })

  it('人工核查：有已核验证据才展示', () => {
    expect(zoneB.humanReview?.evidenceChecked).toBe(true)
    expect(zoneA.humanReview).toBeNull()
    expect(zoneA.humanReviewNote).toBeNull()
  })
})

describe('buildQualityView', () => {
  const q = buildQualityView(qualityOf('S1'))

  it('设备故障独立列出', () => {
    expect(q.deviceFaults.length).toBe(1)
    expect(q.deviceFaults[0].code).toBe('device_fault')
  })

  it('双资格分层计数正确', () => {
    expect(q.applicableWindowCount + q.excludedWindowCount).toBe(4)
    expect(q.excludedWindowCount).toBe(3)
  })
})
