/**
 * 数据适配层接口（W1 只读契约形状，W2 由真实 GET 服务实现替换）。
 *
 * W1 仅允许 fixture provider 实现本接口；不实现 GET stub、不消费真实 M7。
 */
import type {
  DeviceInfo,
  HistoryPoint,
  QualityReport,
  SessionMeta,
  ZoneWindowSnapshot,
} from '../types/domain'

/**
 * 窗口拉取联合结果（四态分离合同）：
 * - ok      ：合法业务结果（status ∈ ok/not_evaluable/fault 由快照自身表达）；
 * - no_data ：合法业务空结果（该区域当前作用域无结果窗口），绝非错误/故障，
 *             调用方必须走独立空态展示，禁止落入错误处理路径。
 */
export type WindowFetchResult =
  | { kind: 'ok'; snapshot: ZoneWindowSnapshot }
  | { kind: 'no_data'; sessionId: string; zoneId: string; scopeId: string }

export interface DataProvider {
  readonly kind: 'fixture' | 'http'
  listSessions(): Promise<SessionMeta[]>
  listZones(sessionId: string): Promise<string[]>
  latestSnapshot(sessionId: string, zoneId: string): Promise<WindowFetchResult>
  /** 该区域历史窗口列表（含窗口身份，供历史页窗口选择） */
  listWindows(sessionId: string, zoneId: string): Promise<HistoryPoint[]>
  /** 指定窗口的快照：最新窗口返回完整域明细；历史窗口返回基础信息（域明细标注为历史回放） */
  snapshotByWindow(sessionId: string, zoneId: string, windowId: string): Promise<WindowFetchResult>
  /** 某区域全部窗口历史；缺失窗口以 headcount=null 表达，调用方不得填零 */
  history(sessionId: string, zoneId: string): Promise<HistoryPoint[]>
  /**
   * 质量报告：W1 为会话级 fixture；v0.3 合同为区域级，HTTP 实现内部逐区域
   * 查询合并为会话视图（不虚构跨区域统计）。可选 zoneId 用于区域级查询。
   */
  qualityReport(sessionId: string, zoneId?: string): Promise<QualityReport>
  devices(): Promise<DeviceInfo[]>
  /** 会话的可用配置身份列表（W2 HTTP：来自 /sessions） */
  listScopes(sessionId: string): Promise<string[]>
  /** 显式选择配置身份；未知身份必须抛错 */
  selectScope(sessionId: string, scopeId: string): Promise<void>
  /** 该会话当前生效的配置身份（W2 HTTP 按会话记忆；未实现可返回 null） */
  currentScope?(sessionId: string): string | null
}
