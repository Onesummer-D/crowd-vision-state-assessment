/**
 * v0.3 HTTP 载荷 → 前端领域类型映射（W2）。
 *
 * 纪律：
 * - 服务透传 v0.3 载荷，本模块只做字段搬运与类型收窄，不做任何归一化/评分计算；
 * - 保留计算精度，仅把时间戳转成展示字符串（相对秒 → mm:ss.s）；
 * - null（缺失）与 0（真实零值）原样保留；detail_missing 的 V/V_score 映射为
 *   未知占位（historicalReplay + 说明），绝不误读为真实空集合；
 * - csi / level 恒 null、formalScoringPermitted 恒 false：对非法载荷（非空
 *   csi/level、非 false 许可）显式抛错，绝不以映射层钳制掩盖。
 */
import type {
  DomainEligibility,
  DomainRecord,
  HistoryPoint,
  ZoneStatus,
  ZoneWindowSnapshot,
} from '../types/domain'

/** 窗口身份：W + 三位序号（与 W1 fixture 的 W038 形态一致） */
export function windowIdOf(index: number): string {
  return `W${String(index).padStart(3, '0')}`
}

/** 视频相对秒 → 展示字符串 mm:ss.s；null → 占位 */
export function fmtRelTs(ts: number | null | undefined): string {
  if (ts === null || ts === undefined || !Number.isFinite(ts)) return '—'
  const m = Math.floor(ts / 60)
  const s = ts - m * 60
  return `${String(m).padStart(2, '0')}:${s.toFixed(1).padStart(4, '0')}`
}

/** Unix 生成时刻 → ISO 字符串（freshnessOf 兼容） */
export function fmtGeneratedAt(gen: number | null | undefined): string {
  if (!gen || !Number.isFinite(gen)) return '—'
  return new Date(gen * 1000).toISOString()
}

const ELIGIBILITY_BY_STATE: Record<string, DomainEligibility> = {
  valid: 'valid',
  degraded: 'degraded',
  missing: 'missing',
  config_not_ready: 'config_not_ready',
  pending_config: 'pending_config',
  diagnostic_only: 'diagnostic_only',
  not_applicable: 'not_applicable',
}

const VALID_ZONE_STATUSES: readonly string[] = ['ok', 'not_evaluable', 'no_data', 'fault']

/** 窗口状态词表核验：非法状态一律抛错，不静默猜测 */
function statusOf(p: Record<string, unknown>): ZoneStatus {
  const st = p.status
  if (!VALID_ZONE_STATUSES.includes(st as string)) {
    throw new Error(`非法窗口状态：${String(st)}（仅允许 ok/not_evaluable/no_data/fault）`)
  }
  return st as ZoneStatus
}

/** 正式评分纪律：非空 csi/level、非 false 许可一律抛错（不以钳制掩盖非法载荷） */
function assertFormalDiscipline(p: Record<string, unknown>): void {
  if (p.csi !== null && p.csi !== undefined) {
    throw new Error(`载荷含非空 csi=${String(p.csi)}：W2 正式评分未开通，已拒绝`)
  }
  if (p.level !== null && p.level !== undefined) {
    throw new Error(`载荷含非空 level=${String(p.level)}：W2 正式评分未开通，已拒绝`)
  }
  if (p.formal_scoring_permitted !== false) {
    throw new Error(
      `载荷 formal_scoring_permitted=${String(p.formal_scoring_permitted)}：必须为 false，已拒绝`,
    )
  }
}

/**
 * 各域原始展示值的显式取数字段（rawValue 口径与 W1 fixture 一致）：
 * 禁止“取第一个数值”的猜测式映射，未列出的域（如 D3 走成分结构）为 null。
 */
const RAW_VALUE_KEY: Record<string, string> = {
  D1: 'peak_per_m2',
  D4: 'person_median_mps',
  D6: 'reverse_ratio',
  D7: 'median_lower_bound_s',
  D8: 'slope_per_min',
}

function eligibilityOf(state: string | undefined, dim: string): DomainEligibility {
  const key = state ?? ''
  const mapped = ELIGIBILITY_BY_STATE[key]
  if (!mapped) {
    throw new Error(`未知域资格状态：${key || '(缺失)'}（dim=${dim}），拒绝默认 not_applicable`)
  }
  return mapped
}

interface MetricPayload {
  dim?: string
  name?: string
  raw?: Record<string, unknown> | null
  inmv?: number | null
  state?: string
  source?: string
  provenance?: string
  note?: string
  local_eligible?: boolean
  scoring_eligible?: boolean
  components?: Array<{
    component?: string
    raw?: number | null
    bounds?: [number, number]
    component_score?: number | null
  }>
  deviation?: { deviation_ratio?: number | null }
  adapter_wiring?: { state?: string; detail?: string }
  online_stats?: { available?: boolean }
  [k: string]: unknown
}

function mapMetric(m: MetricPayload): DomainRecord | null {
  const dim = m.dim
  if (!dim) return null
  const raw = m.raw ?? null
  const key = RAW_VALUE_KEY[dim]
  const rawValue =
    key && raw && typeof raw[key] === 'number' && Number.isFinite(raw[key] as number)
      ? (raw[key] as number)
      : null
  // 域级双资格（local_eligible / scoring_eligible）：出现则必须是严格布尔，
  // 缺失仅允许于 D8（独立诊断域不参与资格判定）；绝不以猜测式默认值掩盖
  for (const key of ['local_eligible', 'scoring_eligible'] as const) {
    const v = m[key]
    if (v !== undefined && typeof v !== 'boolean') {
      throw new Error(`域 ${dim} 的 ${key} 非法：${String(v)}（必须是布尔），已拒绝`)
    }
  }
  const rec: DomainRecord = {
    dimId: dim,
    label: m.name ?? dim,
    eligibility: eligibilityOf(m.state, dim),
    rawValue,
    rawUnit: (raw?.unit as string | undefined) ?? null,
    inmv: typeof m.inmv === 'number' && Number.isFinite(m.inmv) ? m.inmv : null,
    localEligible: m.local_eligible ?? null,
    scoringEligible: m.scoring_eligible ?? null,
  }
  if (dim === 'D3' && Array.isArray(m.components)) {
    const comp = (name: string) => m.components!.find((c) => c.component === name)
    const n = comp('N_stag')
    const g = comp('growth_per_s')
    rec.d3Components = {
      n_stag: n?.raw ?? null,
      growth_per_s: g?.raw ?? null,
      n_stag_norm: n?.component_score ?? null,
      growth_norm: g?.component_score ?? null,
      n_stag_bounds: n?.bounds,
      growth_bounds: g?.bounds,
    }
  }
  if (dim === 'D4' && m.deviation) {
    const r = m.deviation.deviation_ratio
    rec.d4Deviation = typeof r === 'number' && Number.isFinite(r) ? r : null
  }
  if (dim === 'D7') {
    const bits: string[] = []
    if (m.adapter_wiring?.state) bits.push(`adapter：${m.adapter_wiring.state}`)
    if (m.online_stats?.available) bits.push('在线统计可用（adapter/M3 接线 pending）')
    rec.provenanceNote = bits.length ? bits.join('；') : '在线统计口径'
  }
  return rec
}

function statusReasonOf(p: Record<string, unknown>): string | null {
  const ner = p.not_evaluable_reason
  if (ner && typeof ner === 'object' && (ner as { detail?: string }).detail) {
    return (ner as { detail: string }).detail
  }
  const df = p.device_fault
  if (df && typeof df === 'object') {
    const c = df as { component?: string; detail?: string }
    return `设备故障：${c.component ?? '未知组件'}（${c.detail ?? '无详情'}）`
  }
  if (p.detail_note && typeof p.detail_note === 'string') return p.detail_note
  return null
}

/** 服务端 200/no_data（无任何结果窗口）与错误 fault 载荷的区分由 provider 完成 */
export function isEmptyPayload(body: Record<string, unknown>): boolean {
  return body.status === 'no_data' && body.identity !== undefined
}

export function mapWindow(
  sessionId: string,
  zoneId: string,
  p: Record<string, unknown>,
): ZoneWindowSnapshot {
  const wid = (p.window_id ?? {}) as { index?: number; last_valid_ts?: number }
  const counts = (p.counts ?? {}) as Record<string, unknown>
  const sets = (p.domain_sets ?? {}) as Record<string, unknown>
  const quality = (p.quality ?? null) as Record<string, unknown> | null
  const metrics = Array.isArray(p.metrics) ? (p.metrics as MetricPayload[]) : []
  const diags = Array.isArray(p.diagnostics) ? (p.diagnostics as MetricPayload[]) : []

  const num = (v: unknown): number | null =>
    typeof v === 'number' && Number.isFinite(v) ? v : null
  const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])
  const detailMissing = Boolean(p.detail_missing)

  const headcount = num(counts.headcount)
  const areaM2 = num(counts.area_m2)
  const framesValid = num(counts.frames_valid)
  const framesTotal = num(counts.frames_total)

  return {
    sessionId,
    zoneId,
    windowId: windowIdOf(typeof wid.index === 'number' ? wid.index : -1),
    status: statusOf(p),
    statusReason: statusReasonOf(p),
    windowStart: fmtRelTs((p.window_id as { start_ts?: number }).start_ts),
    windowEnd: fmtRelTs((p.window_id as { end_ts?: number }).end_ts),
    generatedAt: fmtGeneratedAt(num(p.generated_at)),
    lastObservedAt:
      typeof wid.last_valid_ts === 'number' ? fmtRelTs(wid.last_valid_ts) : null,
    counts: { headcount, areaM2, framesValid, framesTotal },
    peakDensity: num(counts.peak_density),
    frameCoverage:
      quality && typeof quality.valid_frame_coverage === 'number'
        ? (quality.valid_frame_coverage as number)
        : null,
    domains: [...metrics, ...diags]
      .map(mapMetric)
      .filter((d): d is DomainRecord => d !== null),
    applicableDims: strs(sets.A),
    // detail_missing：V/V_score 未知（null），不得误读为真实空集合；
    // 其余窗口按服务端保存的资格如实回放（含历史窗口）
    validDims: detailMissing ? [] : (sets.V === null ? [] : strs(sets.V)),
    scoredDims: detailMissing ? [] : (sets.V_score === null ? [] : strs(sets.V_score)),
    criticalDims: strs(sets.critical),
    historicalReplay: detailMissing || undefined,
    rawGateState: typeof p.raw_gate_state === 'string' ? p.raw_gate_state : null,
    finalQualification: typeof p.final_qualification === 'string' ? p.final_qualification : null,
    ...mapTripleDim(p),
    ...mapHumanReview(p),
    ...assertFormalSnapshot(p),
  }
}

/** 正式评分字段：核验通过后以恒 null/false 落入领域类型（类型层保证） */
function assertFormalSnapshot(
  p: Record<string, unknown>,
): Pick<ZoneWindowSnapshot, 'csi' | 'level' | 'formalScoringPermitted'> {
  assertFormalDiscipline(p)
  return { csi: null, level: null, formalScoringPermitted: false }
}

/** 数据来源 / 运行方式 / 算法用途三独立维度（载荷顶层字段）；语义非法时抛错，不静默猜测 */
function mapTripleDim(p: Record<string, unknown>): Pick<ZoneWindowSnapshot, 'origin' | 'runMode' | 'purpose'> {
  const origin = p.data_origin
  if (origin !== 'synthetic' && origin !== 'authorized') {
    throw new Error(`非法数据来源身份：${String(origin)}（仅允许 synthetic/authorized）`)
  }
  const runMode = p.run_mode
  if (runMode !== 'replay' && runMode !== 'live') {
    throw new Error(`非法运行方式身份：${String(runMode)}（仅允许 replay/live）`)
  }
  const purpose = p.purpose
  if (purpose !== 'debug' && purpose !== 'candidate') {
    throw new Error(`非法算法用途身份：${String(purpose)}（仅允许 debug/candidate）`)
  }
  return { origin, runMode, purpose }
}

/**
 * 人工核查：必须 evidence_checked=true 且 recommended=true 才展示；
 * 否则抑制展示并说明原因，绝不因候选分数自行产生提示。
 */
function mapHumanReview(
  p: Record<string, unknown>,
): Pick<ZoneWindowSnapshot, 'humanReview' | 'humanReviewSuppressed'> {
  const hr = p.human_review as
    | { recommended?: boolean; evidence_checked?: boolean; note?: string }
    | null
  if (!hr) return { humanReview: null }
  // 全局故障期间证据不可靠：即使双布尔为真也不得提升为人工核查提示
  if (p.status === 'fault') {
    return {
      humanReview: null,
      humanReviewSuppressed: '设备故障期间证据不可靠，人工核查提示按纪律抑制展示',
    }
  }
  if (hr.recommended === true && hr.evidence_checked === true) {
    return {
      humanReview: { reason: hr.note ?? '人工核查提示（已核验证据）', evidenceChecked: true },
    }
  }
  const why =
    hr.recommended === true && hr.evidence_checked !== true
      ? '人工核查提示未核验证据（evidence_checked=false），按纪律抑制展示'
      : '服务端未推荐人工核查'
  return { humanReview: null, humanReviewSuppressed: why }
}

/** series 点 → HistoryPoint（headcount=null 保持断点语义） */
export function mapPoint(
  sessionId: string,
  zoneId: string,
  pt: Record<string, unknown>,
): HistoryPoint {
  return {
    sessionId,
    zoneId,
    windowId: windowIdOf(typeof pt.index === 'number' ? pt.index : -1),
    windowStart: fmtRelTs(pt.start_ts as number | null),
    windowEnd: fmtRelTs(pt.end_ts as number | null),
    generatedAt: fmtGeneratedAt(
      typeof pt.generated_at === 'number' ? pt.generated_at : null,
    ),
    status: statusOf(pt),
    headcount:
      typeof pt.headcount === 'number' && Number.isFinite(pt.headcount)
        ? pt.headcount
        : null,
    peakDensity:
      typeof pt.peak_density === 'number' && Number.isFinite(pt.peak_density)
        ? pt.peak_density
        : null,
  }
}

/** 从 Wxxx 窗口身份解析序号 */
export function indexOfWindowId(windowId: string): number {
  const m = /^W(\d+)$/.exec(windowId)
  if (!m) throw new Error(`非法窗口身份：${windowId}`)
  return parseInt(m[1], 10)
}
