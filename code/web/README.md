# Web 工作线（code/web/）

人群视觉感知与状态评估系统的本地监测工作台。**当前为 W1 静态原型**：只读观察界面，
全部数据为本地合成 fixture（synthetic/debug），无后端服务、无真实设备接入。

## 边界与纪律（W1）

- `csi=null`、`level=null`、`formal_scoring_permitted=false` 贯穿全部演示窗口；
  不提供任何模拟综合评分或人群等级，不自行计算 INMV/CSI/阈值。
- 四态（数据可用 / 不可评估 / 暂无数据 / 设备故障）为服务与评估语义，非人群等级；
  `fault` 为强制第四态。
- 真实零值与缺失值区分（0 是观测值，"—" 是缺失）；趋势缺失留断点不填零。
- 数据质量、设备故障、人群状态三者独立表达；人工核查提示独立于等级。
- 保留计算精度，仅在展示层（`viewmodels/format.ts`）控制小数位数。
- 区分原始值 V、参与分值 V_score、适用集合 A 与关键域；|V|/|A| 仅作覆盖信息。
- 数据来源 / 运行方式 / 算法用途三维独立声明（`types/domain.ts` 的 DemoContext）。
- 无自动控制、告警推送、用户管理、事故预测功能。

## 目录

```text
code/web/
├── docs/          W0 设计审查回填版文档（01–05）
├── evidence/      W1 验收证据（页面截图：桌面 + 375/390px 移动端；浏览器测试日志）
└── frontend/      Vue 3 + Vite + TypeScript + ECharts（按需模块引入）原型
    ├── src/components/    AppShell / StatusBadge / KpiCard / TrendChart / SourceTag
    ├── src/pages/         监测总览 / 区域详情 / 历史回溯 / 质量诊断 / 设备信息 / 关于
    ├── src/viewmodels/    独立 ViewModel 层 + 展示层格式化（唯一舍入入口）
    ├── src/providers/     数据适配层接口（types.ts）+ fixture provider（W1 唯一实现）
    ├── src/fixtures/      本地合成数据（synthetic/debug，与算法输出隔离）
    ├── src/state/         全局上下文（会话/区域选择、加载与错误态、请求代次守卫）
    └── src/__tests__/     Vitest 单元与组件测试
```

## 本地运行

```bash
cd code/web/frontend
npm ci          # 锁文件可复现
npm run dev     # 开发预览
npm run build   # 类型检查 + 生产构建（vue-tsc --noEmit && vite build）
npm test        # 85 个单元/组件/语义/页面级测试（vitest）
npm run test:browser    # 浏览器级验收（puppeteer-core 驱动本机 Edge，自托管 dist）
npm run capture:evidence # 证据截图采集（覆盖 ../evidence/）
npm run check:offline   # 构建产物无外部 URL 引用
```

## W1 验收记录（2026-12-16，限定收尾整改后）

环境：Node v24.21.0 / npm 11.12.1（Windows 11，本机 Edge 无头）。

| 验收项 | 结果 |
| --- | --- |
| 锁文件 + npm ci / build / typecheck / test 可复现 | npm ci 重装后 build/typecheck/test 全部通过 |
| 单元/组件/语义测试 | vitest **85/85 通过**（含 fixture 语义/时间因果 20 项） |
| 页面级流程反例（jsdom + 真实路由 + 可控延迟/失败 provider） | 下钻 S1/D 后切区域 A/切会话 S2 不被旧 query 拉回、延迟旧请求不覆盖、失败无残留、no_data 区域 C 下钻、非法 query 回退 |
| 页面级浏览器测试 | `test:browser` **29/29 通过**（六页面走查、下钻三元组、下钻后连续操作、历史快速切换、fault 无残留、历史真实零值/缺失、S1→S2→S1 往返、未核验证据抑制、D7 pending 无分值、键盘可达、375/390px 无横向溢出），**非本地请求拦截 0 个**，日志见 `evidence/browser-test.log` |
| 六页面可交互、控件真实可用 | 顶栏全局会话切换、区域卡下钻（带 session/zone）、区域/历史页窗口选择器、质量行展开定位均真实驱动数据加载 |
| 异步乱序防护 | 每页统一请求代次守卫；异步返回先核验代次再写入；路由离开使旧请求失效；含可控延迟反例测试 |
| 四态/零值/null/过期语义 | 四态卡齐全（含 fault 强制第四态）；0 与 — 区分；趋势缺失留断点；回放数据标"历史"不套实时过期 |
| 科研语义（D4/D5/D6 合同修正） | D4 严格采用 M3 公式 100×clip((μ−v)/μ,0,1)（v=1.05、μ=1.2 → 12.5，不再额外除以 0.5）；D3 成分含参考界可手算（7/20=0.35、0.0132/0.04=0.33 → 34.0）；D5=resultant_R、D6=reverse_ratio 无量纲；A/Critical 按 main csi_applicability.py 核对（D2/D5/D7 保留适用性，D6 仅 corridor 关键）；degraded 不入 V；D8 恒 diagnostic_only |
| 时间身份 | 全部快照满足 start ≤ 末次观测 ≤ end ≤ 生成时间；no_data/fault 不伪造末次观测；HistoryPoint 保存真实窗口起止；历史快照不回填最新窗口面积/域明细 |
| ≥2 会话 × 多区域多窗口反例 | S1（A–D 四区域四态）/ S2（A–C 三区域），多窗口历史，含故障、缺失、not_evaluable、no_data |
| 移动端响应式 | 真实修复 390px 溢出（移除全局 overflow-x:hidden 掩盖）；桌面 1280 + 390px + 375px 截图共 10 张（`evidence/01–10`），由 `capture:evidence` 脚本采集 |
| 导航选中态 / 信息层级 | router-link-active 选中态；顶栏全局上下文（会话下拉 + 回放标注）；KPI 口径次级文字 |
| 键盘可达 | 原生 select / router-link / 统一 :focus-visible 样式；浏览器测试含 Tab 走查断言 |
| 断网构建产物 + 体积 | check:offline 通过；ECharts 改 `echarts/core` 按需引入后 dist JS **609.11 kB（gzip 210.46 kB）** |
| 不触碰公共 CI | 本 PR 不含 CI 改动 |

## 后续阶段（不在本 PR）

- W2：Python stdlib 只读 GET 服务实现 `providers/types.ts`，JSON + 内存索引仅为过渡；
  保留存储抽象，阶段五本地数据库要求不取消。
- W3：按 v0.3（双方签认后）对齐字段，消费 M7 真实输出。
- W4：RK3588 板端静态托管部署与局域网访问联调。
