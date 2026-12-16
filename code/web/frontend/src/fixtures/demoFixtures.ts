/**
 * 本地合成 fixture（synthetic/debug · 限定收尾整改版）。
 *
 * 数据身份纪律：
 * - 时间因果链：t_start ≤ t_last_observed ≤ t_end ≤ t_generated（winTimes 强制）；
 *   no_data / fault 窗口不继承任何末次观测时间（lastObservedAt=null）。
 * - 三个域集合在 fixture 层满足 V_score ⊆ V ⊆ A；A 与 Critical 按 main
 *   已验收 csi_applicability.py（M2）规则由区域配置推导，不随窗口质量缩水：
 *   - D1 恒适用、恒关键；
 *   - D2/D5 集成未就绪（pending_config）但保留在 A；
 *   - D3 瓶颈 true/unconfirmed 时关键；
 *   - D4 适用、当前 M2 未规定为关键域；
 *   - D6 仅 corridor 适用且关键，open 为结构不适用（not_applicable）；
 *   - D7 保留适用性（adapter/M3 接线 pending，候选分值恒 null）；
 *   - D8 恒 diagnostic_only，不入任何集合。
 * - INMV 全部为预先核验的合成常量（手算依据写在注释中），前端不在浏览器内
 *   重新计算归一化，不预先舍入业务值。
 * - qualityOf 由对应会话的真实 fixture 快照生成，禁止跨会话串用；
 *   status=ok 计数仅表示数据状态窗口数，不等于适用/有效评分窗口数。
 * - 全部数据手工编造，与真实采集与算法输出隔离。
 *   csi=null、level=null、formal_scoring_permitted=false 贯穿全部窗口。
 */
import type {
  DomainRecord,
  HistoryPoint,
  QualityReport,
  SessionMeta,
  ZoneWindowSnapshot,
} from '../types/domain'

export const FIXTURE_LABEL = 'synthetic / debug' as const

export const sessions: SessionMeta[] = [
  { sessionId: 'S1', label: '合成会话 S1（受控场景演示）', recordedAt: '2026-12-10T14:00:00+08:00', note: '四区域连续采集（5 分钟窗口），含 0/null/fault/not_evaluable 反例' },
  { sessionId: 'S2', label: '合成会话 S2（多窗口回放）', recordedAt: '2026-12-12T09:00:00+08:00', note: '三区域（C 未布设），10 分钟窗口' },
]

/* ---------- 区域四轴配置（与 main csi_applicability.py 词表一致） ---------- */

export interface ZoneConfig {
  zoneType: 'open' | 'corridor'
  bottleneck: 'true' | 'false' | 'unconfirmed'
  activityPhase: 'entry' | 'live' | 'exit'
  regionPurpose: 'waiting' | 'circulation'
  mode: 'debug' | 'formal'
  mainDirections?: { vector: [number, number]; version: string }
}

export const zoneConfigs: Record<string, ZoneConfig> = {
  'S1/A': { zoneType: 'open', bottleneck: 'true', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug' },
  'S1/B': { zoneType: 'open', bottleneck: 'true', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug' },
  // 瓶颈未确认：D3 保持关键（M2：bottleneck_unconfirmed 不解除关键性）
  'S1/C': { zoneType: 'open', bottleneck: 'unconfirmed', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug' },
  'S1/D': { zoneType: 'open', bottleneck: 'false', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug' },
  // corridor + 主方向已配置：D6 适用且关键
  'S2/A': { zoneType: 'corridor', bottleneck: 'true', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug', mainDirections: { vector: [1, 0], version: 'syn-md-0.1' } },
  'S2/B': { zoneType: 'open', bottleneck: 'false', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug' },
  'S2/C': { zoneType: 'open', bottleneck: 'unconfirmed', activityPhase: 'live', regionPurpose: 'waiting', mode: 'debug' },
}

/**
 * 按 M2（csi_applicability.py）推导适用集合 A 与关键集合 Critical。
 * D2/D5/D7 待决/未就绪保留适用性；D8 恒 diagnostic_only，不入 A。
 * entry + circulation + 非瓶颈通行区的 D3/D7 entry 诊断例外（M2
 * diagnostic_only）本批 fixture 未使用（全部区域 phase=live）。
 */
export function applicabilityOf(sessionId: string, zoneId: string): { applicable: string[]; critical: string[]; d6StructureNa: boolean } {
  const cfg = zoneConfigs[`${sessionId}/${zoneId}`]
  const applicable = cfg.zoneType === 'corridor' ? ['D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7'] : ['D1', 'D2', 'D3', 'D4', 'D5', 'D7']
  const critical = ['D1']
  if (cfg.bottleneck !== 'false') critical.push('D3')
  const d6StructureNa = cfg.zoneType !== 'corridor'
  if (!d6StructureNa) critical.push('D6')
  return { applicable, critical, d6StructureNa }
}

/* ---------- 时间工具：窗口起止与派生时间（因果链强制） ---------- */

function fmtHMS(totalSeconds: number): string {
  const h = Math.floor(totalSeconds / 3600)
  const m = Math.floor((totalSeconds % 3600) / 60)
  const s = totalSeconds % 60
  return [h, m, s].map((v) => String(v).padStart(2, '0')).join(':')
}

/**
 * 窗口时间与派生时间，必须满足：
 *   windowStart ≤ lastObservedAt ≤ windowEnd ≤ generatedAt
 * 生成时间 = 窗口结束后 30 s（结果文件写出时刻）；末次有效观测 = 窗口末 − 5 s。
 */
function winTimes(date: string, start: string, minutes: number) {
  const [h, m, sec] = start.split(':').map(Number)
  const base = h * 3600 + m * 60 + sec
  const end = base + minutes * 60
  return {
    windowStart: `${date}T${fmtHMS(base)}+08:00`,
    windowEnd: `${date}T${fmtHMS(end)}+08:00`,
    generatedAt: `${date}T${fmtHMS(end + 30)}+08:00`,
    lastObservedAt: `${date}T${fmtHMS(end - 5)}+08:00`,
  }
}

/* ---------- 域记录构造（INMV 为预先核验常量，手算依据见注释） ---------- */

function rec(partial: Partial<DomainRecord> & { dimId: string; label: string }): DomainRecord {
  return {
    eligibility: 'valid',
    rawValue: null,
    rawUnit: null,
    inmv: null,
    provenanceNote: null,
    ...partial,
  }
}

/**
 * 合成示例域记录（区域 A 型：open + 瓶颈）。
 * 手算依据（等权/线性映射仅用于 fixture 编造，前端不计算归一化）：
 * - D1：参考上界 2.0 人/m²（合成候选），INMV = peak/2.0×100（未舍入）；
 * - D3：成分参考界 N_stag∈[0,20]、growth_per_s∈[0,0.04]（合成候选），
 *   成分 0–1 分值与域 0–100 INMV 分开，域内等权；
 * - D4：阶段参考 μ=1.2 m/s（合成候选），INMV = 100×clip((μ−v)/μ,0,1)
 *   （与已验收 M3 csi_inmv.py 一致，不再额外除以 0.5）。
 */
function zoneADomains(peak: number, nStag: number, growth: number, medianMps: number): DomainRecord[] {
  const d1 = Math.round((peak / 2.0) * 1e9) / 1e7 // peak/2.0×100，保留精度
  const d3 = Math.round(((nStag / 20 + growth / 0.04) / 2) * 1000) / 10
  const d4 = Math.round(Math.max(0, Math.min(1, (1.2 - medianMps) / 1.2)) * 1000) / 10
  const dev = Math.round(Math.max(0, Math.min(1, (1.2 - medianMps) / 1.2)) * 1e6) / 1e6
  return [
    rec({ dimId: 'D1', label: '峰值密度（D1）', rawValue: peak, rawUnit: '人/m²', inmv: d1, provenanceNote: '候选归一化分值（0–100），参考上界 2.0 人/m²（合成）；非正式评分。' }),
    rec({
      dimId: 'D3', label: '滞留增长（D3，单域双成分）',
      rawValue: null, rawUnit: null, inmv: d3,
      provenanceNote: '域内成分等权：N_stag/20 与 growth/0.04 各为成分 0–1 分值，均值×100 为域分值（合成候选参考界）。',
      d3Components: {
        n_stag: nStag, // 非负整数滞留人数（合成）
        growth_per_s: growth, // 有限增长速率（合成）
        n_stag_norm: Math.round((nStag / 20) * 100) / 100,
        growth_norm: Math.round((growth / 0.04) * 100) / 100,
        n_stag_bounds: [0, 20],
        growth_bounds: [0, 0.04],
      },
    }),
    rec({ dimId: 'D4', label: '速度中位数（D4）', rawValue: medianMps, rawUnit: 'm/s', inmv: d4, d4Deviation: dev, provenanceNote: '阶段参考偏离率 clip((μ−v)/μ,0,1)，μ=1.2 m/s（合成候选）；与原始速度分列。' }),
    rec({ dimId: 'D7', label: '在线停留下界（D7）', eligibility: 'pending_config', rawValue: 42.5, rawUnit: 's', inmv: null, provenanceNote: '合成在线下界示例值；adapter / M3 接线 pending，候选分值恒 null，不进入 V_score' }),
    rec({ dimId: 'D2', label: '流量比（D2，待集成）', eligibility: 'pending_config', provenanceNote: '保留适用性（M2：待决映射不移出 A）；集成未就绪，本窗口无数值' }),
    rec({ dimId: 'D5', label: '方向集中度（D5，待集成）', eligibility: 'pending_config', provenanceNote: 'resultant_R，无量纲比例；保留适用性；集成未就绪，本窗口无数值' }),
    rec({ dimId: 'D6', label: '逆向比例（D6）', eligibility: 'not_applicable', provenanceNote: 'reverse_ratio，无量纲比例；open 区域结构不适用（M2），corridor 场景见会话 S2 区域 A' }),
    rec({ dimId: 'D8', label: '趋势诊断项（D8）', eligibility: 'not_applicable', provenanceNote: '独立趋势诊断（diagnostic_only），不入 A/V/V_score，不参与候选评分' }),
  ]
}

/* ---------- 最新窗口快照 ---------- */

export const snapshots: ZoneWindowSnapshot[] = [
  {
    sessionId: 'S1', zoneId: 'A', windowId: 'W038', status: 'ok', statusReason: null,
    ...winTimes('2026-12-10', '14:40:00', 5),
    counts: { headcount: 18, areaM2: 21.0, framesValid: 294, framesTotal: 300 },
    peakDensity: 0.8571428571, frameCoverage: 0.98,
    // 手算：D1 = 0.8571428571/2.0×100 = 42.85714286；D3 = ((7/20)+(0.0132/0.04))/2×100 = (0.35+0.33)/2×100 = 34.0；D4 = (1.2−1.05)/1.2×100 = 12.5
    domains: zoneADomains(0.8571428571, 7, 0.0132, 1.05),
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D7'],
    validDims: ['D1', 'D3', 'D4'],
    scoredDims: ['D1', 'D3', 'D4'],
    criticalDims: ['D1', 'D3'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S1', zoneId: 'B', windowId: 'W038', status: 'not_evaluable',
    statusReason: 'calibration_invalid：本窗口标定无效；人数观测独立可靠，物理密度无可靠标定依据',
    ...winTimes('2026-12-10', '14:40:00', 5),
    counts: { headcount: 6, areaM2: null, framesValid: 132, framesTotal: 300 },
    peakDensity: null, frameCoverage: 0.44,
    domains: [
      rec({ dimId: 'D1', label: '峰值密度（D1）', eligibility: 'degraded', provenanceNote: '标定无效：物理密度缺失，不展示无可靠依据的密度值' }),
      rec({ dimId: 'D3', label: '滞留增长（D3）', eligibility: 'missing' }),
      rec({ dimId: 'D4', label: '速度中位数（D4）', eligibility: 'missing' }),
    ],
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D7'],
    validDims: [],
    scoredDims: [],
    criticalDims: ['D1', 'D3'],
    // evidenceChecked=false：人工核查提示必须被真正抑制（设备/标定质量问题不冒充人群异常证据）
    humanReview: { reason: '候选分数异常提示（合成占位，未经核验）', evidenceChecked: false },
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S1', zoneId: 'C', windowId: 'W038', status: 'no_data',
    statusReason: 'no_window_data：该区域设备尚未布设，本窗口无数据（no_data 不继承任何末次观测时间）',
    ...winTimes('2026-12-10', '14:40:00', 5),
    lastObservedAt: null, // no_data 不伪造末次观测
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    domains: [],
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D7'],
    validDims: [], scoredDims: [],
    criticalDims: ['D1', 'D3'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S1', zoneId: 'D', windowId: 'W038', status: 'fault',
    statusReason: 'device_fault：边缘节点心跳丢失，本窗口无有效上报；不输出伪造指标',
    ...winTimes('2026-12-10', '14:40:00', 5),
    lastObservedAt: null, // fault 不伪造末次观测时间
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    domains: [],
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D7'],
    validDims: [], scoredDims: [],
    criticalDims: ['D1'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S2', zoneId: 'A', windowId: 'W012', status: 'ok', statusReason: null,
    ...winTimes('2026-12-12', '09:50:00', 10),
    counts: { headcount: 9, areaM2: 21.0, framesValid: 285, framesTotal: 300 },
    peakDensity: 0.4285714286, frameCoverage: 0.95,
    // corridor：D6 适用且关键（reverse_ratio，无量纲）；手算 D1=21.42857143、D4=(1.2−1.1)/1.2×100=8.33333333、D6 合成演示 18.0（参考界 [0,1]）
    domains: [
      rec({ dimId: 'D1', label: '峰值密度（D1）', rawValue: 0.4285714286, rawUnit: '人/m²', inmv: 21.4285714, provenanceNote: '候选归一化分值（0–100），参考上界 2.0 人/m²（合成）；非正式评分。' }),
      rec({ dimId: 'D3', label: '滞留增长（D3）', eligibility: 'missing', provenanceNote: '本窗口轨迹质量不足，D3 缺失（合成反例）' }),
      rec({ dimId: 'D4', label: '速度中位数（D4）', rawValue: 1.1, rawUnit: 'm/s', inmv: 8.3333333, d4Deviation: 0.083333, provenanceNote: '阶段参考偏离率 clip((μ−v)/μ,0,1)，μ=1.2 m/s（合成候选）。' }),
      rec({ dimId: 'D6', label: '逆向比例（D6）', rawValue: 0.18, rawUnit: null, inmv: 18.0, provenanceNote: 'reverse_ratio，无量纲比例；corridor 适用且关键；合成演示参考界 [0,1]，非正式评分。' }),
      rec({ dimId: 'D7', label: '在线停留下界（D7）', eligibility: 'pending_config', rawValue: 48.0, rawUnit: 's', inmv: null, provenanceNote: '合成在线下界示例值；adapter / M3 接线 pending' }),
      rec({ dimId: 'D2', label: '流量比（D2，待集成）', eligibility: 'pending_config', provenanceNote: '保留适用性（M2）；集成未就绪' }),
      rec({ dimId: 'D5', label: '方向集中度（D5，待集成）', eligibility: 'pending_config', provenanceNote: 'resultant_R，无量纲比例；保留适用性；集成未就绪' }),
      rec({ dimId: 'D8', label: '趋势诊断项（D8）', eligibility: 'not_applicable', provenanceNote: '独立趋势诊断（diagnostic_only），不入 A/V/V_score' }),
    ],
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7'],
    validDims: ['D1', 'D4', 'D6'],
    scoredDims: ['D1', 'D4', 'D6'],
    criticalDims: ['D1', 'D3', 'D6'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S2', zoneId: 'B', windowId: 'W012', status: 'ok', statusReason: null,
    ...winTimes('2026-12-12', '09:50:00', 10),
    counts: { headcount: 3, areaM2: 12.5, framesValid: 291, framesTotal: 300 },
    peakDensity: 0.24, frameCoverage: 0.97,
    domains: [
      rec({ dimId: 'D1', label: '峰值密度（D1）', rawValue: 0.24, rawUnit: '人/m²', inmv: 12.0, provenanceNote: '候选归一化分值（0–100），参考上界 2.0 人/m²（合成）；非正式评分。' }),
      rec({ dimId: 'D7', label: '在线停留下界（D7）', eligibility: 'pending_config', rawValue: 55.0, rawUnit: 's', inmv: null, provenanceNote: '合成在线下界示例值；adapter / M3 接线 pending' }),
      rec({ dimId: 'D8', label: '趋势诊断项（D8）', eligibility: 'not_applicable', provenanceNote: '独立趋势诊断（diagnostic_only），不入 A/V/V_score' }),
    ],
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D7'],
    validDims: ['D1'],
    scoredDims: ['D1'],
    criticalDims: ['D1'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S2', zoneId: 'C', windowId: 'W012', status: 'no_data',
    statusReason: 'no_window_data：该区域设备尚未布设，本窗口无数据（no_data 不继承任何末次观测时间）',
    ...winTimes('2026-12-12', '09:50:00', 10),
    lastObservedAt: null,
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    domains: [rec({ dimId: 'D1', label: '峰值密度（D1）', eligibility: 'missing' })],
    applicableDims: ['D1', 'D2', 'D3', 'D4', 'D5', 'D7'],
    validDims: [], scoredDims: [],
    criticalDims: ['D1', 'D3'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
]

/* ---------- 历史序列（真实窗口起止；缺失留 null） ---------- */

function hp(sessionId: string, zoneId: string, windowId: string, date: string, start: string, minutes: number, status: HistoryPoint['status'], headcount: number | null, peakDensity: number | null): HistoryPoint {
  const t = winTimes(date, start, minutes)
  return {
    sessionId, zoneId, windowId,
    windowStart: t.windowStart, windowEnd: t.windowEnd,
    generatedAt: t.generatedAt,
    status, headcount, peakDensity,
  }
}

const S1A: HistoryPoint[] = [
  hp('S1', 'A', 'W031', '2026-12-10', '14:05:00', 5, 'ok', 4, 0.1904761905),
  hp('S1', 'A', 'W032', '2026-12-10', '14:10:00', 5, 'ok', 7, 0.3333333333),
  hp('S1', 'A', 'W033', '2026-12-10', '14:15:00', 5, 'ok', 12, 0.5714285714),
  hp('S1', 'A', 'W034', '2026-12-10', '14:20:00', 5, 'ok', 0, 0),
  hp('S1', 'A', 'W035', '2026-12-10', '14:25:00', 5, 'no_data', null, null),
  hp('S1', 'A', 'W036', '2026-12-10', '14:30:00', 5, 'ok', 16, 0.7619047619),
  hp('S1', 'A', 'W037', '2026-12-10', '14:35:00', 5, 'ok', 21, 1.0),
  hp('S1', 'A', 'W038', '2026-12-10', '14:40:00', 5, 'ok', 18, 0.8571428571),
]

const S1B: HistoryPoint[] = [
  hp('S1', 'B', 'W033', '2026-12-10', '14:15:00', 5, 'ok', 5, 0.4),
  hp('S1', 'B', 'W034', '2026-12-10', '14:20:00', 5, 'ok', 8, 0.64),
  hp('S1', 'B', 'W035', '2026-12-10', '14:25:00', 5, 'fault', null, null),
  hp('S1', 'B', 'W036', '2026-12-10', '14:30:00', 5, 'ok', 4, 0.32),
  hp('S1', 'B', 'W037', '2026-12-10', '14:35:00', 5, 'not_evaluable', 6, null),
  hp('S1', 'B', 'W038', '2026-12-10', '14:40:00', 5, 'not_evaluable', 6, null),
]

// S1/C 设备未布设：历史全部为 no_data（无观测值），保证可下钻展示 no_data 窗口
const S1C: HistoryPoint[] = [
  hp('S1', 'C', 'W037', '2026-12-10', '14:35:00', 5, 'no_data', null, null),
  hp('S1', 'C', 'W038', '2026-12-10', '14:40:00', 5, 'no_data', null, null),
]

const S1D: HistoryPoint[] = [
  hp('S1', 'D', 'W037', '2026-12-10', '14:35:00', 5, 'fault', null, null),
  hp('S1', 'D', 'W038', '2026-12-10', '14:40:00', 5, 'fault', null, null),
]

const S2A: HistoryPoint[] = [
  hp('S2', 'A', 'W008', '2026-12-12', '09:10:00', 10, 'ok', 2, 0.0952380952),
  hp('S2', 'A', 'W009', '2026-12-12', '09:20:00', 10, 'ok', 5, 0.2380952381),
  hp('S2', 'A', 'W010', '2026-12-12', '09:30:00', 10, 'ok', 0, 0),
  hp('S2', 'A', 'W011', '2026-12-12', '09:40:00', 10, 'ok', 11, 0.5238095238),
  hp('S2', 'A', 'W012', '2026-12-12', '09:50:00', 10, 'ok', 9, 0.4285714286),
]

const S2B: HistoryPoint[] = [
  hp('S2', 'B', 'W010', '2026-12-12', '09:30:00', 10, 'fault', null, null),
  hp('S2', 'B', 'W011', '2026-12-12', '09:40:00', 10, 'ok', 3, 0.24),
  hp('S2', 'B', 'W012', '2026-12-12', '09:50:00', 10, 'ok', 3, 0.24),
]

const HISTORY: Record<string, HistoryPoint[]> = {
  'S1/A': S1A, 'S1/B': S1B, 'S1/C': S1C, 'S1/D': S1D, 'S2/A': S2A, 'S2/B': S2B,
}

export function historyOf(sessionId: string, zoneId: string): HistoryPoint[] {
  return HISTORY[`${sessionId}/${zoneId}`] ?? []
}

/* ---------- 质量报告：由对应会话快照生成（禁止跨会话串用） ---------- */

export function qualityOf(sessionId: string): QualityReport {
  const zones = snapshots.filter((s) => s.sessionId === sessionId)
  const issues: QualityReport['issues'] = []
  for (const z of zones) {
    if (z.status === 'not_evaluable') {
      issues.push({
        zoneId: z.zoneId, severity: 'critical', code: 'calibration_invalid',
        message: `区域 ${z.zoneId} 本窗口标定无效`,
        impact: '物理密度缺失；人数观测独立可靠；V = ∅，不产生候选分值',
        exclusionReason: '标定无效窗口排除出有效域集合 V',
      })
    }
    if (z.status === 'no_data') {
      issues.push({
        zoneId: z.zoneId, severity: 'warning', code: 'no_window_data',
        message: `区域 ${z.zoneId} 本窗口无数据（设备未布设）`,
        impact: '该窗口不进入任何统计分母',
        exclusionReason: null,
      })
    }
    if (z.status === 'fault') {
      issues.push({
        zoneId: z.zoneId, severity: 'critical', code: 'device_fault',
        message: `区域 ${z.zoneId} 边缘节点心跳丢失（设备故障）`,
        impact: '本窗口无有效上报，不输出伪造指标',
        exclusionReason: null,
      })
    }
    const d7 = z.domains.find((d) => d.dimId === 'D7' && d.eligibility === 'pending_config')
    if (d7 && z.status === 'ok') {
      issues.push({
        zoneId: z.zoneId, severity: 'info', code: 'dwell_adapter_pending',
        message: 'D7 独立在线统计已完成，adapter / M3 接线仍 pending',
        impact: '仅展示合成在线下界示例，候选分值恒 null，不进入 V_score',
        exclusionReason: null,
      })
    }
  }
  const latest = zones.map((z) => z.generatedAt).sort().at(-1) ?? ''
  return {
    sessionId, zoneId: '*', windowId: 'latest',
    generatedAt: latest,
    // status=ok 仅表示数据状态正常窗口数，不等于适用窗口或有效评分窗口
    okWindowCount: zones.filter((s) => s.status === 'ok').length,
    otherWindowCount: zones.filter((s) => s.status !== 'ok').length,
    issues,
  }
}

export const devices = [
  { deviceId: 'edge-01', role: '边缘推理节点', model: 'RK3588（规划部署目标）', status: 'unknown' as const, note: 'W1 原型未接入真实设备，状态为占位展示' },
  { deviceId: 'cam-A', role: '区域 A 相机', model: '合成占位', status: 'unknown' as const, note: 'synthetic fixture 来源，非真实设备' },
]
