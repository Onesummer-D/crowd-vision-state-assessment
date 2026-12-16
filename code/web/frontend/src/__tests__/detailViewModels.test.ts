import { describe, expect, it } from 'vitest'
import { buildQualityView, buildTrend, buildZoneDetail } from '../viewmodels/detailViewModels'
import { historyOf, qualityOf, snapshots } from '../fixtures/demoFixtures'

const zoneA = snapshots.find((s) => s.sessionId === 'S1' && s.zoneId === 'A')!
const zoneB = snapshots.find((s) => s.sessionId === 'S1' && s.zoneId === 'B')!
const zoneD = snapshots.find((s) => s.sessionId === 'S1' && s.zoneId === 'D')!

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
})

describe('域口径（P0.1）', () => {
  const detailA = buildZoneDetail(zoneA)

  it('INMV 为 0–100 尺度且非归一化 0–1', () => {
    const d1 = detailA.domains.find((d) => d.dimId === 'D1')!
    expect(d1.inmv).toBeGreaterThan(1)
    expect(d1.inmv).toBeLessThanOrEqual(100)
  })

  it('D3 为单域双成分：N_stag 非负整数，growth 有限', () => {
    const d3 = detailA.domains.find((d) => d.dimId === 'D3')!
    expect(Number.isInteger(d3.d3Components!.n_stag)).toBe(true)
    expect(d3.d3Components!.n_stag!).toBeGreaterThanOrEqual(0)
    expect(Number.isFinite(d3.d3Components!.growth_per_s!)).toBe(true)
  })

  it('D4 原始值为速度（m/s），偏离率分列且不重复百分号', () => {
    const d4 = detailA.domains.find((d) => d.dimId === 'D4')!
    expect(d4.rawUnit).toBe('m/s')
    expect(d4.d4Deviation).toBeCloseTo(0.125, 4)
  })

  it('D7 候选分值恒 null、标注 pending、不在 V_score', () => {
    const d7 = detailA.domains.find((d) => d.dimId === 'D7')!
    expect(d7.inmv).toBeNull()
    expect(d7.eligibility).toBe('pending_config')
    expect(d7.inVScore).toBe(false)
  })

  it('D2/D5 pending 占位无数值', () => {
    const d2 = detailA.domains.find((d) => d.dimId === 'D2')!
    expect(d2.rawValue).toBeNull()
    expect(d2.inmv).toBeNull()
  })

  it('D8 为独立趋势诊断（diagnostic_only），区别结构不适用、不参与评分', () => {
    const d8 = detailA.domains.find((d) => d.dimId === 'D8')!
    expect(d8.eligibility).toBe('diagnostic_only')
    expect(d8.eligibilityLabel).toBe('独立诊断')
    expect(d8.inmv).toBeNull()
    expect(d8.inA).toBe(false)
  })

  it('历史评分资格为不可用占位（null，未知），区别于真实空集合 0', () => {
    const historical = buildZoneDetail({
      ...zoneA,
      historicalReplay: true,
      validDims: [],
      scoredDims: [],
      domains: [],
    })
    expect(historical.validCount).toBeNull()
    expect(historical.scoredCount).toBeNull()
    expect(historical.setInfo).toContain('历史不回放，未知')
    expect(historical.setInfo).not.toContain('|V| = 0')
    // 真实空集合（当前窗口标定无效，V 确实为空）仍如实显示 0
    const detailB = buildZoneDetail(zoneB)
    expect(detailB.validCount).toBe(0)
    expect(detailB.scoredCount).toBe(0)
    expect(detailB.setInfo).toContain('|V| = 0')
    expect(detailB.setInfo).toContain('满足 V_score ⊆ V ⊆ A')
  })

  it('关键域为具体域编号', () => {
    expect(detailA.criticalDims.every((d) => /^D\d/.test(d))).toBe(true)
  })
})

describe('质量与提示语义', () => {
  it('标定无效区域：物理密度缺失、人数独立可靠', () => {
    const detailB = buildZoneDetail(zoneB)
    expect(detailB.peakDensity).toBeNull()
    expect(detailB.headcount).toBe(6)
    const d1b = detailB.domains.find((d) => d.dimId === 'D1')!
    expect(d1b.eligibility).toBe('degraded')
    expect(d1b.rawValue).toBeNull()
  })

  it('evidenceChecked=false 时人工核查提示被真正抑制', () => {
    const detailB = buildZoneDetail(zoneB)
    expect(zoneB.humanReview!.evidenceChecked).toBe(false)
    expect(detailB.humanReview).toBeNull()
    expect(detailB.humanReviewSuppressed).toContain('已抑制')
  })

  it('fault 不伪造末次观测时间与指标', () => {
    const detailD = buildZoneDetail(zoneD)
    expect(detailD.lastObservedAt).toBeNull()
    expect(detailD.headcount).toBeNull()
    expect(detailD.peakDensity).toBeNull()
  })
})

describe('质量报告按会话生成（P0.2 跨会话隔离）', () => {
  it('S1 报告含 B 标定 / C 无数据 / D 故障', () => {
    const q1 = qualityOf('S1')
    const codes = q1.issues.map((i) => i.code)
    expect(codes).toContain('calibration_invalid')
    expect(codes).toContain('no_window_data')
    expect(codes).toContain('device_fault')
  })

  it('S2 报告不串用 S1：无标定/故障，C 无数据来自 S2 自身', () => {
    const q2 = qualityOf('S2')
    const codes = q2.issues.map((i) => i.code)
    expect(codes).not.toContain('calibration_invalid')
    expect(codes).not.toContain('device_fault')
    const cIssue = q2.issues.find((i) => i.code === 'no_window_data')!
    expect(cIssue.zoneId).toBe('C')
  })

  it('生成时间取自该会话快照', () => {
    expect(qualityOf('S2').generatedAt).toContain('2026-12-12')
    expect(qualityOf('S1').generatedAt).toContain('2026-12-10')
  })

  it('buildQualityView 分类独立：设备故障与标定分开', () => {
    const v1 = buildQualityView(qualityOf('S1'))
    expect(v1.deviceFaults.length).toBe(1)
    expect(v1.calibrationIssues.length).toBe(1)
  })
})

describe('fixture 时间一致性', () => {
  it('生成时间晚于窗口起点（全部快照）', () => {
    for (const s of snapshots) {
      expect(new Date(s.generatedAt).getTime()).toBeGreaterThan(
        new Date(s.windowStart).getTime(),
      )
    }
  })

  it('历史窗口号属于该区域声明的窗口集合', () => {
    const ids = historyOf('S1', 'A').map((p) => p.windowId)
    expect(ids[0]).toBe('W031')
    expect(ids.at(-1)).toBe('W038')
  })
})
