/**
 * 本地合成 fixture（synthetic/debug）。
 *
 * 全部数据为手工编造的研究演示数据，与任何真实采集、任何算法输出隔离。
 * W1 纪律：csi=null、level=null、formal_scoring_permitted=false 贯穿全部窗口；
 * 不实现模拟综合评分/等级；不自行计算 INMV/CSI/阈值。
 *
 * 反例覆盖（验收 8 条第 4 条）：≥2 会话 × 2 区域 × 多窗口。
 * 四态覆盖：A=ok、B=not_evaluable、C=no_data、D=fault。
 */
import type {
  CandidateMetric,
  DeviceInfo,
  HistoryPoint,
  QualityReport,
  SessionMeta,
  ZoneWindowSnapshot,
} from '../types/domain'

export const FIXTURE_LABEL = 'synthetic / debug' as const

export const sessions: SessionMeta[] = [
  { sessionId: 'S1', label: '合成会话 S1（受控场景演示）', recordedAt: '2026-12-10T14:00:00+08:00', note: '三区域连续采集，含质量反例' },
  { sessionId: 'S2', label: '合成会话 S2（多窗口回放）', recordedAt: '2026-12-12T09:30:00+08:00', note: '用于历史回溯与断点演示' },
]

function m(dimId: string, label: string, raw: number | null, score: number | null, unit = '', degraded = false, pending = false): CandidateMetric {
  return { dimId, label, valueRaw: raw, valueScore: score, unit, degraded, pendingIntegration: pending }
}

/**
 * 快照覆盖四态。数值保留计算精度（如 0.857142…），展示层才舍入。
 * D4 阶段参考偏离率口径：clip((μ−v)/μ, 0, 1)×100%（μ 为阶段参考速度）。
 * D7：独立在线统计已完成（dwell 下界数值来自离线统计产物），adapter/M3 接线 pending。
 */
export const snapshots: ZoneWindowSnapshot[] = [
  {
    sessionId: 'S1', zoneId: 'A', windowId: 'W038', status: 'ok', statusReason: null,
    generatedAt: '2026-12-10T14:26:40+08:00', lastObservedAt: '2026-12-10T14:26:30+08:00',
    counts: { headcount: 18, areaM2: 21.0, framesValid: 294, framesTotal: 300 },
    peakDensity: 0.8571428571, frameCoverage: 0.98,
    metrics: [
      m('D1', '峰值密度（D1）', 0.8571428571, 0.42, '人/m²'),
      m('D3', '双成分 D3·滞留成分', 6.6666666667, 0.55, '人'),
      m('D3b', '双成分 D3·增长成分', 0.0119047619, 0.31, '人/s'),
      m('D4', '阶段参考偏离率（D4）', 0.125, 0.38, '%'),
      m('D7', '在线停留下界（D7）', 42.5, 0.61, 's', false, true),
      m('D2', 'D2（待集成）', null, null, '', false, true),
      m('D5', 'D5（待集成）', null, null, '', false, true),
      m('D8', '关键域诊断（D8）', null, null, '', true),
    ],
    applicableDims: ['D1', 'D3', 'D3b', 'D4'],
    keyDims: ['入口通道'],
    humanReview: null,
    formalScoringPermitted: false, csi: null, level: null,
  },
  {
    sessionId: 'S1', zoneId: 'B', windowId: 'W038', status: 'not_evaluable',
    statusReason: 'calibration_invalid：本窗口标定无效，原始观测保留展示，不产生候选分值',
    generatedAt: '2026-12-10T14:26:40+08:00', lastObservedAt: '2026-12-10T14:26:30+08:00',
    counts: { headcount: 6, areaM2: 12.5, framesValid: 132, framesTotal: 300 },
    peakDensity: 0.48, frameCoverage: 0.44,
    metrics: [
      m('D1', '峰值密度（D1）', 0.48, null, '人/m²', true),
    ],
    applicableDims: [],
    keyDims: [],
    humanReview: { reason: '标定无效已由人工复核确认（复核单 R-20261210-02）', evidenceChecked: true },
    formalScoringPermitted: false, csi: null, level: null,
  },
  {
    sessionId: 'S1', zoneId: 'C', windowId: 'W038', status: 'no_data',
    statusReason: 'no_window_data：本窗口无数据（设备尚未布设到该区域）',
    generatedAt: '2026-12-10T14:26:40+08:00', lastObservedAt: '2026-12-10T14:26:30+08:00',
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    metrics: [],
    applicableDims: [], keyDims: [], humanReview: null,
    formalScoringPermitted: false, csi: null, level: null,
  },
  {
    sessionId: 'S1', zoneId: 'D', windowId: 'W038', status: 'fault',
    statusReason: 'device_fault：边缘节点心跳丢失，最近窗口无有效上报',
    generatedAt: '2026-12-10T14:26:40+08:00', lastObservedAt: '2026-12-10T14:10:02+08:00',
    counts: { headcount: null, areaM2: 20.0, framesValid: 0, framesTotal: 0 },
    peakDensity: null, frameCoverage: null,
    metrics: [],
    applicableDims: [], keyDims: [],
    humanReview: null,
    formalScoringPermitted: false, csi: null, level: null,
  },
  {
    sessionId: 'S2', zoneId: 'A', windowId: 'W012', status: 'ok', statusReason: null,
    generatedAt: '2026-12-12T09:44:10+08:00', lastObservedAt: '2026-12-12T09:44:00+08:00',
    counts: { headcount: 9, areaM2: 21.0, framesValid: 285, framesTotal: 300 },
    peakDensity: 0.4285714286, frameCoverage: 0.95,
    metrics: [
      m('D1', '峰值密度（D1）', 0.4285714286, 0.2, '人/m²'),
      m('D4', '阶段参考偏离率（D4）', 0.0833333333, 0.22, '%'),
      m('D7', '在线停留下界（D7）', 55.0, 0.5, 's', false, true),
    ],
    applicableDims: ['D1', 'D4'], keyDims: ['入口通道'],
    humanReview: null,
    formalScoringPermitted: false, csi: null, level: null,
  },
  {
    sessionId: 'S2', zoneId: 'B', windowId: 'W012', status: 'ok', statusReason: null,
    generatedAt: '2026-12-12T09:44:10+08:00', lastObservedAt: '2026-12-12T09:44:00+08:00',
    counts: { headcount: 3, areaM2: 12.5, framesValid: 291, framesTotal: 300 },
    peakDensity: 0.24, frameCoverage: 0.97,
    metrics: [m('D1', '峰值密度（D1）', 0.24, 0.11, '人/m²')],
    applicableDims: ['D1'], keyDims: [],
    humanReview: null,
    formalScoringPermitted: false, csi: null, level: null,
  },
]

/** 历史序列：含真实 0 值窗口与缺失窗口（null 留断点，禁止填零） */
export function historyOf(sessionId: string, zoneId: string): HistoryPoint[] {
  if (sessionId === 'S1' && zoneId === 'A') {
    return [
      { sessionId, zoneId, windowId: 'W031', windowStart: '14:05:00', generatedAt: '2026-12-10T14:05:10+08:00', status: 'ok', headcount: 4, peakDensity: 0.1904761905 },
      { sessionId, zoneId, windowId: 'W032', windowStart: '14:10:00', generatedAt: '2026-12-10T14:10:10+08:00', status: 'ok', headcount: 7, peakDensity: 0.3333333333 },
      { sessionId, zoneId, windowId: 'W033', windowStart: '14:15:00', generatedAt: '2026-12-10T14:15:10+08:00', status: 'ok', headcount: 12, peakDensity: 0.5714285714 },
      { sessionId, zoneId, windowId: 'W034', windowStart: '14:20:00', generatedAt: '2026-12-10T14:20:10+08:00', status: 'ok', headcount: 0, peakDensity: 0 },
      { sessionId, zoneId, windowId: 'W035', windowStart: '14:25:00', generatedAt: '2026-12-10T14:25:10+08:00', status: 'no_data', headcount: null, peakDensity: null },
      { sessionId, zoneId, windowId: 'W036', windowStart: '14:30:00', generatedAt: '2026-12-10T14:30:10+08:00', status: 'ok', headcount: 16, peakDensity: 0.7619047619 },
      { sessionId, zoneId, windowId: 'W037', windowStart: '14:35:00', generatedAt: '2026-12-10T14:35:10+08:00', status: 'ok', headcount: 21, peakDensity: 1.0 },
      { sessionId, zoneId, windowId: 'W038', windowStart: '14:40:00', generatedAt: '2026-12-10T14:26:40+08:00', status: 'ok', headcount: 18, peakDensity: 0.8571428571 },
    ]
  }
  if (sessionId === 'S1' && zoneId === 'B') {
    return [
      { sessionId, zoneId, windowId: 'W033', windowStart: '14:15:00', generatedAt: '2026-12-10T14:15:10+08:00', status: 'ok', headcount: 5, peakDensity: 0.4 },
      { sessionId, zoneId, windowId: 'W034', windowStart: '14:20:00', generatedAt: '2026-12-10T14:20:10+08:00', status: 'ok', headcount: 8, peakDensity: 0.64 },
      { sessionId, zoneId, windowId: 'W035', windowStart: '14:25:00', generatedAt: '2026-12-10T14:25:10+08:00', status: 'fault', headcount: null, peakDensity: null },
      { sessionId, zoneId, windowId: 'W036', windowStart: '14:30:00', generatedAt: '2026-12-10T14:30:10+08:00', status: 'ok', headcount: 4, peakDensity: 0.32 },
      { sessionId, zoneId, windowId: 'W038', windowStart: '14:40:00', generatedAt: '2026-12-10T14:26:40+08:00', status: 'not_evaluable', headcount: 6, peakDensity: 0.48 },
    ]
  }
  if (sessionId === 'S2' && zoneId === 'A') {
    return [
      { sessionId, zoneId, windowId: 'W008', windowStart: '09:10:00', generatedAt: '2026-12-12T09:10:10+08:00', status: 'ok', headcount: 2, peakDensity: 0.0952380952 },
      { sessionId, zoneId, windowId: 'W009', windowStart: '09:20:00', generatedAt: '2026-12-12T09:20:10+08:00', status: 'ok', headcount: 5, peakDensity: 0.2380952381 },
      { sessionId, zoneId, windowId: 'W010', windowStart: '09:30:00', generatedAt: '2026-12-12T09:30:10+08:00', status: 'ok', headcount: 0, peakDensity: 0 },
      { sessionId, zoneId, windowId: 'W011', windowStart: '09:40:00', generatedAt: '2026-12-12T09:40:10+08:00', status: 'ok', headcount: 11, peakDensity: 0.5238095238 },
      { sessionId, zoneId, windowId: 'W012', windowStart: '09:50:00', generatedAt: '2026-12-12T09:44:10+08:00', status: 'ok', headcount: 9, peakDensity: 0.4285714286 },
    ]
  }
  return []
}

export function qualityOf(sessionId: string): QualityReport {
  const zones = snapshots.filter((s) => s.sessionId === sessionId)
  const excluded = zones.filter((s) => s.status !== 'ok').length
  return {
    sessionId, zoneId: '*', windowId: 'latest',
    generatedAt: '2026-12-10T14:26:40+08:00',
    applicableWindowCount: zones.length - excluded,
    excludedWindowCount: excluded,
    issues: [
      { zoneId: 'B', severity: 'critical', code: 'calibration_invalid', message: '区域 B 本窗口标定无效', exclusionReason: '标定无效窗口排除出候选分值集合' },
      { zoneId: 'C', severity: 'warning', code: 'no_window_data', message: '区域 C 本窗口无数据', exclusionReason: null },
      { zoneId: 'D', severity: 'critical', code: 'device_fault', message: '区域 D 边缘节点心跳丢失（设备故障）', exclusionReason: null },
      { zoneId: 'A', severity: 'info', code: 'dwell_adapter_pending', message: 'D7 独立在线统计已完成，adapter / M3 接线仍 pending', exclusionReason: null },
    ],
  }
}

export const devices: DeviceInfo[] = [
  { deviceId: 'edge-01', role: '边缘推理节点', model: 'RK3588（规划部署目标）', status: 'unknown', note: 'W1 原型未接入真实设备，状态为占位展示' },
  { deviceId: 'cam-A', role: '区域 A 相机', model: '合成占位', status: 'unknown', note: 'synthetic fixture 来源，非真实设备' },
]
