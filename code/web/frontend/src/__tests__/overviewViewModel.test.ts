import { describe, expect, it } from 'vitest'
import { buildOverview, STATUS_LABEL } from '../viewmodels/overviewViewModel'
import { checkSetInclusion } from '../viewmodels/detailViewModels'
import { snapshots } from '../fixtures/demoFixtures'

const s1 = snapshots.filter((s) => s.sessionId === 'S1')
const s2 = snapshots.filter((s) => s.sessionId === 'S2')

describe('集合包含关系：全部快照满足 V_score ⊆ V ⊆ A', () => {
  it.each(snapshots.map((s) => [`${s.sessionId}/${s.zoneId}`, s] as const))(
    '%s 无违规',
    (_name, snap) => {
      expect(checkSetInclusion(snap)).toEqual([])
      const A = snap.applicableDims.length
      const V = snap.validDims.length
      const VS = snap.scoredDims.length
      expect(VS).toBeLessThanOrEqual(V)
      expect(V).toBeLessThanOrEqual(A)
    },
  )

  it('违规检测本身可用：伪造 V⊄A 被捕获', () => {
    const bad = { ...snapshots[0], validDims: ['D1', 'D9'] }
    expect(checkSetInclusion(bad).length).toBeGreaterThan(0)
  })
})

describe('buildOverview KPI 口径（P0.2）', () => {
  const model = buildOverview('S1', s1)

  it('已观测区域人数：A+B 两区域 18+6=24，口径注明 2/4 与未覆盖区域', () => {
    expect(model.kpi.observedHeadcount.value).toBe(24)
    expect(model.kpi.observedHeadcount.caliber).toContain('2/4')
    expect(model.observedZones).toBe(2)
    expect(model.uncoveredZones.sort()).toEqual(['C', 'D'])
  })

  it('峰值密度只取可靠值：B 标定无效密度缺失，max = A 的 0.857…', () => {
    expect(model.kpi.maxPeakDensity.value).toBeCloseTo(0.8571428571, 9)
    expect(model.kpi.maxPeakDensity.caliber).toContain('1/4')
  })

  it('帧覆盖平均仅含可用值：(0.98+0.44)/2 = 0.71，注明 2/4', () => {
    expect(model.kpi.avgFrameCoverage.value).toBeCloseTo(0.71, 9)
    expect(model.kpi.avgFrameCoverage.caliber).toContain('2/4')
  })

  it('CSI 恒 null', () => {
    expect(model.kpi.csi.value).toBeNull()
  })

  it('四态齐全', () => {
    const statuses = model.zoneCards.map((c) => c.status)
    expect(new Set(statuses)).toEqual(new Set(['ok', 'not_evaluable', 'no_data', 'fault']))
  })

  it('多区域已观测时给出未去重声明（不宣称已证实重叠）', () => {
    expect(model.overlapNote).toContain('未做跨区域去重核验')
    expect(model.overlapNote).not.toContain('存在观测范围重叠')
  })

  it('不同步窗口禁止加总（同会话不同窗口号）', () => {
    const mixed = buildOverview('S1', [s1[0], { ...s1[1], windowId: 'W099' }])
    expect(mixed.kpi.observedHeadcount.value).toBeNull()
    expect(mixed.kpi.observedHeadcount.caliber).toContain('不同步')
    expect(mixed.syncNote).toContain('禁止')
  })

  it('跨会话快照混入被剔除：汇总 KPI 置空（保守合同），身份声明可见', () => {
    const mixed = buildOverview('S1', [s1[0], s2[0]])
    expect(mixed.kpi.observedHeadcount.value).toBeNull()
    expect(mixed.kpi.maxPeakDensity.value).toBeNull()
    expect(mixed.kpi.avgFrameCoverage.value).toBeNull()
    expect(mixed.identityNote).toContain(`S2/${s2[0].zoneId}`)
    expect(mixed.identityAnomaly).toBe(true)
  })

  it('错误会话（请求 S1、快照全为 S2）：全部同窗汇总 KPI 置空', () => {
    const wrong = buildOverview('S1', s2)
    expect(wrong.kpi.observedHeadcount.value).toBeNull()
    expect(wrong.kpi.maxPeakDensity.value).toBeNull()
    expect(wrong.kpi.avgFrameCoverage.value).toBeNull()
    expect(wrong.identityAnomaly).toBe(true)
    expect(wrong.syncNote).toContain('禁止')
  })

  it('错误会话记录剔除：合法区域卡片仍可单独查看，但汇总 KPI 置空（保守合同）', () => {
    const wrong = buildOverview('S1', [...s1, s2[0]])
    expect(wrong.identityNote).toContain(`${s2[0].sessionId}/${s2[0].zoneId}`)
    // S2/A 被剔除，S1 合法区域卡片保留
    expect(wrong.zoneCards).toHaveLength(s1.length)
    expect(wrong.zoneCards.find((c) => c.zoneId === 'A')?.headcount).toBe(s1[0].counts.headcount)
    // 存在身份异常：即使其余数据同步，三个汇总 KPI 一律置空
    expect(wrong.kpi.observedHeadcount.value).toBeNull()
    expect(wrong.kpi.maxPeakDensity.value).toBeNull()
    expect(wrong.kpi.avgFrameCoverage.value).toBeNull()
  })

  it('同会话错误区域（legalZones 清单外）被拒绝：卡片剔除、汇总置空', () => {
    const wrong = buildOverview('S1', [...s1, { ...s1[0], zoneId: 'X' }], ['A', 'B', 'C', 'D'])
    expect(wrong.identityNote).toContain('S1/X')
    expect(wrong.zoneCards.some((c) => c.zoneId === 'X')).toBe(false)
    expect(wrong.kpi.observedHeadcount.value).toBeNull()
    expect(wrong.identityAnomaly).toBe(true)
  })

  it('重复区域冲突：全部记录隔离（不保留首项），且输入顺序交换结果一致', () => {
    const forged = { ...s1[0], counts: { ...s1[0].counts, headcount: 999 } }
    for (const input of [
      [s1[0], forged, ...s1.slice(1)],
      [forged, s1[0], ...s1.slice(1)],
    ]) {
      const dup = buildOverview('S1', input)
      // 冲突区域 A 全部记录隔离：无区域 A 卡片，其余合法区域保留
      expect(dup.zoneCards.some((c) => c.zoneId === 'A')).toBe(false)
      expect(dup.zoneCards).toHaveLength(s1.length - 1)
      // 三个汇总 KPI 置空，顺序交换不得改变结论
      expect(dup.kpi.observedHeadcount.value).toBeNull()
      expect(dup.kpi.maxPeakDensity.value).toBeNull()
      expect(dup.kpi.avgFrameCoverage.value).toBeNull()
      expect(dup.identityAnomaly).toBe(true)
      expect(dup.identityNote).toContain('冲突')
    }
  })

  it('合法区域响应互换（逐请求绑定）：仅查清单无法识别，绑定后全部隔离、汇总置空', () => {
    // s1[0]=A、s1[1]=B；输入 [B 记录, A 记录] 对应请求 [A, B]——A/B 均属合法清单
    const swapped = buildOverview('S1', [s1[1], s1[0]], ['A', 'B', 'C', 'D'], ['A', 'B'])
    expect(swapped.identityAnomaly).toBe(true)
    expect(swapped.identityNote).toContain('响应与请求不符')
    expect(swapped.zoneCards).toHaveLength(0) // A/B 记录全部隔离
    expect(swapped.kpi.observedHeadcount.value).toBeNull()
    expect(swapped.kpi.maxPeakDensity.value).toBeNull()
    expect(swapped.kpi.avgFrameCoverage.value).toBeNull()
  })

  it('逐请求绑定与响应一一对应且无异常：不触发身份异常，聚合正常', () => {
    const ok = buildOverview('S1', [s1[0], s1[1]], ['A', 'B', 'C', 'D'], ['A', 'B'])
    expect(ok.identityAnomaly).toBe(false)
    expect(ok.identityNote).toBeNull()
    expect(ok.kpi.observedHeadcount.value).toBe(18 + 6)
    expect(ok.zoneCards).toHaveLength(2)
  })

  it('混窗时峰值密度与平均覆盖率也不得输出误导性数值', () => {
    const mixed = buildOverview('S1', [s1[0], { ...s1[1], windowId: 'W099' }])
    expect(mixed.kpi.observedHeadcount.value).toBeNull()
    expect(mixed.kpi.maxPeakDensity.value).toBeNull()
    expect(mixed.kpi.avgFrameCoverage.value).toBeNull()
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
