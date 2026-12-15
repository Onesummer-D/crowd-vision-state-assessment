/**
 * 数据适配层接口（W1 只读契约形状，W2 由真实 GET 服务实现替换）。
 *
 * W1 仅允许 fixture provider 实现本接口；不实现 GET stub、不消费真实 M7。
 * 接口形状刻意与 v0.2 草案对齐，v0.3 确认后再冻结字段。
 */
import type {
  DeviceInfo,
  HistoryPoint,
  QualityReport,
  SessionMeta,
  ZoneWindowSnapshot,
} from '../types/domain'

export interface DataProvider {
  readonly kind: 'fixture' | 'http'
  listSessions(): Promise<SessionMeta[]>
  listZones(sessionId: string): Promise<string[]>
  latestSnapshot(sessionId: string, zoneId: string): Promise<ZoneWindowSnapshot>
  /** 某区域全部窗口历史；缺失窗口以 headcount=null 表达，调用方不得填零 */
  history(sessionId: string, zoneId: string): Promise<HistoryPoint[]>
  qualityReport(sessionId: string): Promise<QualityReport>
  devices(): Promise<DeviceInfo[]>
}
