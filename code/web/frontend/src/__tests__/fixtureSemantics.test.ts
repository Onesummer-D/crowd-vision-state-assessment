/**
 * fixture 科研语义与时间身份验收（限定收尾版）。
 * 依据 main 已验收 csi_applicability.py（M2）与 csi_inmv.py（M3）核对。
 */
import { describe, expect, it } from 'vitest'
import {
  applicabilityOf,
  historyOf,
  qualityOf,
  snapshots,
  zoneConfigs,
} from '../fixtures/demoFixtures'
import { fixtureProvider } from '../providers/fixtureProvider'

function snapshotOf(sessionId: string, zoneId: string) {
  const s = snapshots.find((x) => x.sessionId === sessionId && x.zoneId === zoneId)
  if (!s) throw new Error(`missing snapshot ${sessionId}/${zoneId}`)
  return s
}

describe('D4 速度域：严格采用已验收 M3 公式 100×clip((μ−v)/μ,0,1)', () => {
  it('S1/A：v=1.05、μ=1.2 → INMV=12.5（不得额外除以 0.5）', () => {
    const d4 = snapshotOf('S1', 'A').domains.find((d) => d.dimId === 'D4')
    expect(d4?.rawValue).toBe(1.05)
    expect(d4?.rawUnit).toBe('m/s')
    expect(d4?.d4Deviation).toBeCloseTo(0.125, 6)
    expect(d4?.inmv).toBeCloseTo(12.5, 6)
  })

  it('S2/A：v=1.1 → INMV=8.333333（未舍入存储）', () => {
    const d4 = snapshotOf('S2', 'A').domains.find((d) => d.dimId === 'D4')
    expect(d4?.inmv).toBeCloseTo(8.3333333, 6)
    expect(d4?.d4Deviation).toBeCloseTo(0.083333, 6)
  })
})

describe('D3 滞留域：单域双成分，原始值/参考界/归一化可手算复核', () => {
  it('S1/A：N_stag=7（界[0,20]→0.35）、growth=0.0132（界[0,0.04]→0.33）→ INMV=34.0', () => {
    const d3 = snapshotOf('S1', 'A').domains.find((d) => d.dimId === 'D3')
    expect(d3?.d3Components?.n_stag).toBe(7)
    expect(Number.isInteger(d3?.d3Components?.n_stag)).toBe(true)
    expect(d3?.d3Components?.growth_per_s).toBeCloseTo(0.0132, 6)
    expect(d3?.d3Components?.n_stag_bounds).toEqual([0, 20])
    expect(d3?.d3Components?.growth_bounds).toEqual([0, 0.04])
    // 成分分值与原始值/参考界严格对应（无取整后不对应的残留分值）
    expect(d3?.d3Components?.n_stag_norm).toBeCloseTo(7 / 20, 6)
    expect(d3?.d3Components?.growth_norm).toBeCloseTo(0.0132 / 0.04, 6)
    expect(d3?.inmv).toBeCloseTo(((7 / 20 + 0.0132 / 0.04) / 2) * 100, 6)
    expect(d3?.inmv).toBeCloseTo(34.0, 6)
  })

  it('全部快照 D3（若有成分）成分分值均可由原始值/参考界复算', () => {
    for (const s of snapshots) {
      const d3 = s.domains.find((d) => d.dimId === 'D3' && d.d3Components)
      if (!d3?.d3Components) continue
      const { n_stag, growth_per_s, n_stag_bounds, growth_bounds } = d3.d3Components
      if (n_stag !== null && n_stag_bounds) {
        expect(d3.d3Components.n_stag_norm).toBeCloseTo((n_stag - n_stag_bounds[0]) / (n_stag_bounds[1] - n_stag_bounds[0]), 6)
      }
      if (growth_per_s !== null && growth_bounds) {
        expect(d3.d3Components.growth_norm).toBeCloseTo((growth_per_s - growth_bounds[0]) / (growth_bounds[1] - growth_bounds[0]), 6)
      }
    }
  })
})

describe('D5/D6 命名与适用性（resultant_R / reverse_ratio，无量纲）', () => {
  it('S2/A corridor：D6=reverse_ratio 无量纲，适用且关键', () => {
    const d6 = snapshotOf('S2', 'A').domains.find((d) => d.dimId === 'D6')
    expect(d6?.label).toContain('逆向比例')
    expect(d6?.rawUnit).toBeNull()
    expect(d6?.rawValue).toBeCloseTo(0.18, 6)
    expect(snapshotOf('S2', 'A').applicableDims).toContain('D6')
    expect(snapshotOf('S2', 'A').criticalDims).toContain('D6')
  })

  it('open 区域：D6 结构不适用（not_applicable），不冒充 corridor 资格', () => {
    const d6 = snapshotOf('S1', 'A').domains.find((d) => d.dimId === 'D6')
    expect(d6?.eligibility).toBe('not_applicable')
    expect(snapshotOf('S1', 'A').applicableDims).not.toContain('D6')
    expect(snapshotOf('S1', 'A').criticalDims).not.toContain('D6')
  })

  it('D5 为方向集中度 resultant_R（待集成，保留适用性）', () => {
    const d5 = snapshotOf('S1', 'A').domains.find((d) => d.dimId === 'D5')
    expect(d5?.label).toContain('方向集中度')
    expect(d5?.eligibility).toBe('pending_config')
    expect(snapshotOf('S1', 'A').applicableDims).toContain('D5')
  })
})

describe('适用集合 A 与关键集合 Critical 按 M2（csi_applicability.py）核对', () => {
  it.each(snapshots.map((s) => [s.sessionId, s.zoneId] as const))(
    '%s/%s 快照集合与 M2 推导一致',
    (sessionId, zoneId) => {
      const s = snapshotOf(sessionId, zoneId)
      const m2 = applicabilityOf(sessionId, zoneId)
      expect(s.applicableDims).toEqual(m2.applicable)
      expect(s.criticalDims).toEqual(m2.critical)
    },
  )

  it('D1 恒适用恒关键；D4 适用但非关键', () => {
    for (const s of snapshots) {
      expect(s.applicableDims).toContain('D1')
      expect(s.criticalDims).toContain('D1')
      if (s.status === 'ok') expect(s.criticalDims).not.toContain('D4')
    }
  })

  it('D2/D5/D7 待决/未就绪不移出 A；D7 候选分值恒 null', () => {
    for (const s of snapshots) {
      expect(s.applicableDims).toContain('D2')
      expect(s.applicableDims).toContain('D5')
      expect(s.applicableDims).toContain('D7')
    }
    const d7 = snapshotOf('S1', 'A').domains.find((d) => d.dimId === 'D7')
    expect(d7?.eligibility).toBe('pending_config')
    expect(d7?.inmv).toBeNull()
    expect(snapshotOf('S1', 'A').scoredDims).not.toContain('D7')
  })

  it('集合关系：Critical ⊆ A 且 V_score ⊆ V ⊆ A，域 ID 唯一', () => {
    for (const s of snapshots) {
      const A = new Set(s.applicableDims)
      for (const d of s.criticalDims) expect(A.has(d)).toBe(true)
      expect(new Set(s.domains.map((d) => d.dimId)).size).toBe(s.domains.length)
      expect(new Set(s.applicableDims).size).toBe(s.applicableDims.length)
      const V = new Set(s.validDims)
      for (const d of s.scoredDims) {
        expect(V.has(d)).toBe(true)
        expect(A.has(d)).toBe(true)
      }
    }
  })

  it('区域四轴配置齐备（场景/阶段/用途/瓶颈/方向）', () => {
    for (const key of Object.keys(zoneConfigs)) {
      const cfg = zoneConfigs[key]
      expect(['open', 'corridor']).toContain(cfg.zoneType)
      expect(['true', 'false', 'unconfirmed']).toContain(cfg.bottleneck)
      expect(['entry', 'live', 'exit']).toContain(cfg.activityPhase)
      expect(['waiting', 'circulation']).toContain(cfg.regionPurpose)
      if (cfg.zoneType === 'corridor') expect(cfg.mainDirections?.vector.length).toBe(2)
    }
  })
})

describe('时间因果链：start ≤ last_observed ≤ end ≤ generated', () => {
  it('全部快照满足因果链', () => {
    for (const s of snapshots) {
      expect(s.windowStart <= (s.lastObservedAt ?? s.windowEnd)).toBe(true)
      if (s.lastObservedAt) expect(s.lastObservedAt <= s.windowEnd).toBe(true)
      expect(s.windowEnd <= s.generatedAt).toBe(true)
    }
  })

  it('no_data / fault 不继承末次观测时间', () => {
    for (const s of snapshots) {
      if (s.status === 'no_data' || s.status === 'fault') expect(s.lastObservedAt).toBeNull()
    }
  })

  it('历史序列保存真实窗口起止，生成时间在窗口结束之后', () => {
    for (const key of ['S1/A', 'S1/B', 'S1/C', 'S1/D', 'S2/A', 'S2/B']) {
      for (const p of historyOf(...(key.split('/') as [string, string]))) {
        expect(p.windowStart < p.windowEnd).toBe(true)
        expect(p.windowEnd <= p.generatedAt).toBe(true)
      }
    }
  })
})

describe('历史快照不回填最新窗口属性', () => {
  it('snapshotByWindow（历史窗口）：真实窗口起止、面积留空、域明细不回放', async () => {
    const res = await fixtureProvider.snapshotByWindow('S1', 'A', 'W034')
    expect(res.kind).toBe('ok')
    if (res.kind !== 'ok') return
    const snap = res.snapshot
    expect(snap.windowStart).toBe('2026-12-10T14:20:00+08:00')
    expect(snap.windowEnd).toBe('2026-12-10T14:25:00+08:00')
    expect(snap.windowEnd <= snap.generatedAt).toBe(true)
    expect(snap.counts.areaM2).toBeNull() // 不回填最新窗口面积
    expect(snap.frameCoverage).toBeNull()
    expect(snap.domains).toEqual([]) // 不回放，不冒充已完成评估的空集合
    expect(snap.statusReason).toContain('回放')
  })

  it('历史故障/无数据窗口状态如实回放', async () => {
    const faultRes = await fixtureProvider.snapshotByWindow('S1', 'D', 'W038')
    expect(faultRes.kind).toBe('ok')
    if (faultRes.kind !== 'ok') return
    expect(faultRes.snapshot.status).toBe('fault')
    expect(faultRes.snapshot.lastObservedAt).toBeNull()
    const gapRes = await fixtureProvider.snapshotByWindow('S1', 'A', 'W035')
    expect(gapRes.kind).toBe('ok')
    if (gapRes.kind !== 'ok') return
    expect(gapRes.snapshot.status).toBe('no_data')
    expect(gapRes.snapshot.counts.headcount).toBeNull()
  })
})

describe('质量报告计数语义', () => {
  it('okWindowCount 仅表示 status=ok 数据状态窗口数', () => {
    const q1 = qualityOf('S1')
    expect(q1.okWindowCount).toBe(1) // 仅 A
    expect(q1.otherWindowCount).toBe(3)
    const q2 = qualityOf('S2')
    expect(q2.okWindowCount).toBe(2) // A、B
    expect(q2.otherWindowCount).toBe(1)
  })

  it('质量问题不跨会话串用', () => {
    const q2 = qualityOf('S2')
    expect(q2.issues.every((i) => ['A', 'B', 'C'].includes(i.zoneId))).toBe(true)
    expect(q2.issues.some((i) => i.zoneId === 'D')).toBe(false)
  })
})
