/**
 * W2 HTTP 联调浏览器验收测试（puppeteer-core 驱动本机 Edge）。
 *
 * 与 W1 browser-test.mjs 的区别：前端由真实 Python 只读服务托管（dist + API 同源），
 * provider 默认 http 模式，覆盖前后端联调主路径。
 *
 * 覆盖：
 * - 六页面走查（HTTP 数据源，synthetic/debug 标注可见）；
 * - 服务连接状态声明（已连接/未连接）；
 * - 区域下钻三元组（S1/A、S1/B）、历史窗口选择、质量诊断、设备页空来源声明；
 * - 四态与保守聚合：S1/A latest 为 ok；S1/B 序列冲突（latest 显式 500）→
 *   该区域 fault 卡可见、同窗汇总 KPI 置空、合法区域卡仍可查看；
 * - 配置身份（scope）切换：顶栏下拉真实切换，页面数据随配置身份重载且无旧数据残留；
 * - 历史分页：独立 600 窗口数据集（第二服务实例）验证冻结快照自动翻页后的
 *   完整窗口列表渲染；
 * - no_data 空态：已登记合法区域在当前 scope 完全没有结果窗口时，
 *   第四态独立展示（非故障、非错误路径，区别于 status=no_data 窗口文件）；
 * - 视口 375/390/桌面无横向溢出；
 * - 连接失败无回退：服务终止后页面可见连接错误，绝不静默回退 fixture 数据；
 * - 断网语义：拦截并记录一切非本地请求（LAN 场景零外网依赖）。
 *
 * 前置：npm run build；fixtures 已生成（python code/web/fixtures/gen_synthetic.py）。
 * 输出：控制台验收日志（重定向到 evidence/w2/browser-test-http.log）。
 */
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import puppeteer from 'puppeteer-core'

const FRONTEND_ROOT = dirname(fileURLToPath(new URL('.', import.meta.url)))
const CODE_WEB = join(FRONTEND_ROOT, '..')
const DIST = join(FRONTEND_ROOT, 'dist')
const DATA = join(CODE_WEB, 'fixtures', 'server-data')

const EDGE_CANDIDATES = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
]
const EDGE = EDGE_CANDIDATES.find((p) => existsSync(p))
if (!EDGE) {
  console.error('未找到 Edge，无法执行浏览器测试')
  process.exit(1)
}
if (!existsSync(DATA)) {
  console.error(`合成数据不存在：${DATA}，请先运行 python code/web/fixtures/gen_synthetic.py`)
  process.exit(1)
}

function startServer(dataDir, port) {
  const proc = spawn('python', ['-m', 'server.app', '--data', dataDir, '--dist', DIST,
    '--host', '127.0.0.1', '--port', String(port)], {
    cwd: CODE_WEB,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let log = ''
  proc.stdout.on('data', (d) => { log += String(d) })
  proc.stderr.on('data', (d) => { log += String(d) })
  return { proc, log: () => log }
}

async function waitReady(port, server) {
  for (let i = 0; i < 75; i++) {
    await new Promise((r) => setTimeout(r, 200))
    try {
      const resp = await fetch(`http://127.0.0.1:${port}/health`)
      if (resp.ok) return `http://127.0.0.1:${port}`
    } catch { /* 未就绪 */ }
  }
  console.error(`Python 服务启动失败（端口 ${port}）：\n${server.log()}`)
  server.proc.kill()
  process.exit(1)
}

// 主服务：仓库合成数据集
const main = startServer(DATA, 18793)
process.on('exit', () => { try { main.proc.kill() } catch { /* 已退出 */ } })
const base = await waitReady(18793, main)

const results = []
let externalRequests = 0

function report(name, ok, detail = '') {
  results.push({ name, ok, detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ` — ${detail}` : ''}`)
}

const browser = await puppeteer.launch({
  executablePath: EDGE,
  headless: true,
  args: ['--no-first-run', '--disable-gpu'],
})

// 历史分页用独立数据集（600 窗口单区域），生成到临时目录
const PG_DATA = mkdtempSync(join(tmpdir(), 'w2-paging-'))
const genScript = join(PG_DATA, 'gen_paging.py')
await import('node:fs').then((fs) => fs.writeFileSync(genScript, `
# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, ${JSON.stringify(CODE_WEB).replace(/\\\\/g, '/')} + '/fixtures')
import gen_synthetic as g
out = sys.argv[1]
wins = g.gen_zone_windows('PG', 'A', g.SCOPE_A_ID, g.CONFIG_A,
                          'csi-candidate-0.1', 'csi-rules-v3.1', 600, 'open')
g.validate_dataset(wins)
g._write_windows(out, 'PG', 'A', wins)
# no_data 空态会话：区域 A/B 均已登记，仅 A 有结果窗口（B 完全无文件）
nd_wins = g.gen_zone_windows('ND', 'A', g.SCOPE_A_ID, g.CONFIG_A,
                             'csi-candidate-0.1', 'csi-rules-v3.1', 3, 'open')
g.validate_dataset(nd_wins)
g._write_windows(out, 'ND', 'A', nd_wins)
g._write_manifest(out, [{
    'session_id': 'PG', 'label': '分页验收会话（600 窗口）',
    'recorded_at': '2026-12-18T12:00:00+08:00',
    'note': 'synthetic 历史分页验收数据集',
    'time_basis': 'video_relative', 'run_mode': 'replay',
    'zones': ['A'],
    'scopes': [g.scope_meta('候选配置 A（10s 窗）', 'csi-candidate-0.1',
                            'csi-rules-v3.1', g.CONFIG_A, g.SCOPE_A_ID)],
}, {
    'session_id': 'ND', 'label': 'no_data 空态验收会话',
    'recorded_at': '2026-12-24T15:00:00+08:00',
    'note': 'synthetic：已登记区域 B 在当前 scope 无结果窗口（第四态验收）',
    'time_basis': 'video_relative', 'run_mode': 'replay',
    'zones': ['A', 'B'],
    'scopes': [g.scope_meta('候选配置 A（10s 窗）', 'csi-candidate-0.1',
                            'csi-rules-v3.1', g.CONFIG_A, g.SCOPE_A_ID)],
}])
print('paging dataset ok')
`))
const genRun = spawnSync('python', [genScript, PG_DATA], { encoding: 'utf-8' })
if (genRun.status !== 0) {
  console.error(`分页数据集生成失败：\n${genRun.stderr}`)
  process.exit(1)
}

const paging = startServer(PG_DATA, 18794)
let pagingBase = ''
try {
  pagingBase = await waitReady(18794, paging)
} catch {
  pagingBase = ''
}

// 允许两个本地服务地址；其余一律记为外部请求并拦截。
// 断连反例：阻断全部本地请求（等效服务终止），不计入外部请求统计。
let blockLocal = false
const LOCAL_PREFIXES = [base, pagingBase].filter(Boolean)

try {
  const page = await browser.newPage()
  await page.setRequestInterception(true)
  page.on('request', (req) => {
    const u = req.url()
    // 断连反例仅阻断 API：静态资源照常提供，模拟"服务终止但前端可加载"
    if (blockLocal && /\/(api\/)?(sessions|result|series|quality|health)/.test(new URL(u).pathname)) {
      void req.abort()
      return
    }
    if (LOCAL_PREFIXES.some((p) => u.startsWith(p)) || u.startsWith('data:') || u.startsWith('about:')) {
      void req.continue()
    } else {
      externalRequests += 1
      void req.abort()
    }
  })
  page.on('pageerror', (e) => report('页面 JS 错误', false, String(e)))

  /* 1. 六页面走查（HTTP 模式） */
  const routes = ['/', '/zone', '/history', '/quality', '/device', '/about']
  for (const r of routes) {
    await page.goto(`${base}/#${r}`, { waitUntil: 'networkidle0' })
    const banner = await page.$('.prototype-banner')
    const bodyText = await page.evaluate(() => document.body.textContent ?? '')
    report(`HTTP 页面走查 ${r}`, !!banner && bodyText.includes('synthetic'))
  }

  /* 2. 服务连接状态声明 */
  await page.goto(`${base}/#/`, { waitUntil: 'networkidle0' })
  const overviewText = await page.evaluate(() => document.body.textContent ?? '')
  report('服务连接状态：已连接声明可见', overviewText.includes('已连接'))

  /* 3. 四态与保守聚合：S1/A ok 卡 + S1/B 冲突 → 汇总置空 + fault 卡可见 */
  await page.goto(`${base}/#/`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 800))
  const s1Text = await page.evaluate(() => document.body.textContent ?? '')
  const cards = await page.$$('.zone-card')
  const cardTexts = await Promise.all(cards.map((c) => c.evaluate((el) => el.textContent ?? '')))
  const hasA = cardTexts.some((t) => t.includes('区域 A'))
  const hasBfault = cardTexts.some((t) => t.includes('区域 B') && t.includes('设备故障'))
  report('四态/冲突：S1/A 合法卡可见', hasA)
  report('四态/冲突：S1/B 冲突 fault 卡可见（latest 显式 500 不回退）', hasBfault)
  report('四态/冲突：同窗汇总 KPI 已置空', s1Text.includes('同窗汇总 KPI 已置空'))

  /* 4. 区域卡片下钻：S1/A 三元组 */
  let clickedA = false
  for (const card of cards) {
    const text = await card.evaluate((el) => el.textContent ?? '')
    if (text.includes('区域 A')) {
      await card.click()
      clickedA = true
      break
    }
  }
  await page.waitForFunction(() => location.hash.includes('/zone'), { timeout: 5000 }).catch(() => {})
  await new Promise((r) => setTimeout(r, 600))
  const zoneText = await page.evaluate(() => document.body.textContent ?? '')
  report('区域卡片下钻（HTTP：S1/A 三元组）',
    clickedA && page.url().includes('zone=A') && zoneText.includes('三元组：S1 / A /'),
    page.url())

  /* 5. 历史回溯：窗口列表来自 /series 冻结快照 */
  await page.goto(`${base}/#/history`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 800))
  const historyText = await page.evaluate(() => document.body.textContent ?? '')
  report('历史回溯：HTTP 序列窗口可见', historyText.includes('W0'))

  /* 6. 历史分页：600 窗口数据集跨冻结快照翻页后完整渲染 */
  if (pagingBase) {
    await page.goto(`${pagingBase}/#/history`, { waitUntil: 'networkidle0' })
    await new Promise((r) => setTimeout(r, 1500))
    const optCount = await page.evaluate(() =>
      document.querySelectorAll('#hist-window-select option').length)
    const lastOpt = await page.evaluate(() => {
      const opts = document.querySelectorAll('#hist-window-select option')
      return opts.length ? (opts[opts.length - 1].textContent ?? '') : ''
    })
    report('历史分页：600 窗口跨快照翻页后完整渲染（2 页 × 500/100）',
      optCount === 600, `option 数 ${optCount}，末窗 ${lastOpt.slice(0, 12)}`)
  } else {
    report('历史分页：600 窗口跨快照翻页后完整渲染（2 页 × 500/100）', false, '分页服务未启动')
  }

  /* 6b. no_data 空态：已登记合法区域（ND/B）在当前 scope 完全没有结果窗口时，
   * 明确展示第四态空态卡（非故障、非错误路径、不置空汇总） */
  if (pagingBase) {
    await page.goto(`${pagingBase}/#/`, { waitUntil: 'networkidle0' })
    await page.select('#global-session', 'ND')
    await new Promise((r) => setTimeout(r, 1200))
    const ndText = await page.evaluate(() => document.body.textContent ?? '')
    const ndCards = await page.$$('.zone-card')
    const ndCardTexts = await Promise.all(
      ndCards.map((c) => c.evaluate((el) => el.textContent ?? '')))
    const hasNdA = ndCardTexts.some((t) => t.includes('区域 A'))
    const hasNdBNoData = ndCardTexts.some(
      (t) => t.includes('区域 B') && t.includes('暂无数据') && t.includes('无结果窗口'))
    report('no_data 空态：已登记无结果区域（ND/B）第四态独立展示（非故障/非错误路径）',
      hasNdA && hasNdBNoData && !ndText.includes('同窗汇总 KPI 已置空'),
      `卡片数 ${ndCards.length}`)
    // 区分语义：no_data 不得混入错误清单或身份异常提示
    report('no_data 空态：不进入错误清单、不构成身份异常',
      !ndText.includes('身份异常') || ndText.includes('合法空结果'))
  } else {
    report('no_data 空态：已登记无结果区域（ND/B）第四态独立展示（非故障/非错误路径）',
      false, '分页服务未启动')
  }

  /* 7. 质量诊断：逐区域合并视图可见且口径不误导 */
  await page.goto(`${base}/#/quality`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 1200))
  const qualityText = await page.evaluate(() => document.body.textContent ?? '')
  report('质量诊断：HTTP 会话质量视图可见', qualityText.includes('S1'))

  /* 8. 设备页：v0.3 无来源 → 空/未知声明 */
  await page.goto(`${base}/#/device`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 400))
  const deviceText = await page.evaluate(() => document.body.textContent ?? '')
  report('设备页：无设备信息来源声明（不凭连接宣称设备正常）',
    deviceText.includes('无设备信息来源'))

  /* 9. 深链接冷启动：?session=S2 消费路由意图 */
  await page.goto(`${base}/#/?session=S2`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 800))
  const s2Text = await page.evaluate(() => document.body.textContent ?? '')
  report('深链接冷启动：?session=S2 消费路由意图', s2Text.includes('S2'))

  /* 10. 配置身份（scope）切换：顶栏下拉真实切换并重载（S1 有 A/B 两配置身份） */
  await page.goto(`${base}/#/`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 800))
  const scopeSelectExists = (await page.$('#global-scope')) !== null
  report('配置身份：多身份时下拉入口可见', scopeSelectExists)
  if (scopeSelectExists) {
    // 配置 A 下 S1/B 序列冲突 → 汇总置空；以此为基线，切换后必须整体重载
    await page.waitForFunction(
      () => document.body.textContent?.includes('同窗汇总 KPI 已置空') ?? false,
      { timeout: 8000 }).catch(() => {})
    const before = await page.evaluate(() => document.body.textContent ?? '')
    await page.select('#global-scope', 'sc-76206603ad7b7de0') // 配置 B（8s 窗）
    await page.waitForFunction(() => document.body.textContent?.includes('W003') ?? false,
      { timeout: 8000 }).catch(() => {})
    await new Promise((r) => setTimeout(r, 400))
    const after = await page.evaluate(() => document.body.textContent ?? '')
    report('配置身份切换：内容随配置 B 重载（冲突视图 → W003，无旧数据残留）',
      before.includes('同窗汇总 KPI 已置空') && after.includes('W003')
        && !after.includes('同窗汇总 KPI 已置空'),
      after.includes('W003') ? '已重载为配置 B 视图' : '未检测到 W003')
  }

  /* 11. 视口 375/390/桌面：无横向溢出 */
  for (const width of [375, 390, 1280]) {
    await page.setViewport({ width, height: 800 })
    await page.goto(`${base}/#/`, { waitUntil: 'networkidle0' })
    await new Promise((r) => setTimeout(r, 600))
    const overflow = await page.evaluate(() =>
      document.scrollingElement
        ? document.scrollingElement.scrollWidth - document.scrollingElement.clientWidth
        : 0)
    report(`响应式：视口 ${width}px 无横向溢出`, overflow <= 1, `溢出 ${overflow}px`)
  }
  await page.setViewport({ width: 1280, height: 800 })

  /* 12. 连接失败无回退：阻断全部本地请求（等效断连/服务终止）后重新加载，
   * 页面必须可见连接错误，不得静默回退 fixture */
  blockLocal = true
  await page.reload({ waitUntil: 'networkidle0' }).catch(() => {})
  await new Promise((r) => setTimeout(r, 1500))
  const downText = await page.evaluate(() => document.body.textContent ?? '')
  report('连接失败：可见连接错误说明', downText.includes('本地服务未连接'))
  report('连接失败：不回退 fixture 数据（无 W1 演示口径）',
    !downText.includes('受控场景演示'))

  report('断网运行：非本地请求拦截计数', externalRequests === 0, `${externalRequests} 个外部请求`)
} finally {
  await browser.close()
  try { main.proc.kill() } catch { /* 已退出 */ }
  try { paging.proc.kill() } catch { /* 已退出 */ }
  rmSync(PG_DATA, { recursive: true, force: true })
}

const failed = results.filter((r) => !r.ok)
console.log(`\nHTTP 浏览器验收：${results.length - failed.length}/${results.length} 通过；外部请求 ${externalRequests} 个`)
if (failed.length > 0 || externalRequests > 0) process.exit(1)
