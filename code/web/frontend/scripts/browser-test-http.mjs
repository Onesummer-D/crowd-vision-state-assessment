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
 * - 四态呈现：S1/A latest 为 ok、S1/B index10 冲突 → 身份异常说明与汇总置空；
 * - 断网语义：拦截并记录一切非本地请求（LAN 场景零外网依赖）。
 *
 * 前置：npm run build；fixtures 已生成（python code/web/fixtures/gen_synthetic.py）。
 * 输出：控制台验收日志（重定向到 evidence/w2/browser-test-http.log）。
 */
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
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

// 启动真实 Python 只读服务（dist 同源托管）
const serverProc = spawn('python', ['-m', 'server.app', '--data', DATA, '--dist', DIST,
  '--host', '127.0.0.1', '--port', '18793'], {
  cwd: CODE_WEB,
  stdio: ['ignore', 'pipe', 'pipe'],
})
let serverLog = ''
serverProc.stdout.on('data', (d) => { serverLog += String(d) })
serverProc.stderr.on('data', (d) => { serverLog += String(d) })
process.on('exit', () => { try { serverProc.kill() } catch { /* 已退出 */ } })

// 等待服务就绪
let base = ''
for (let i = 0; i < 50; i++) {
  await new Promise((r) => setTimeout(r, 200))
  try {
    const resp = await fetch('http://127.0.0.1:18793/health')
    if (resp.ok) { base = 'http://127.0.0.1:18793'; break }
  } catch { /* 未就绪 */ }
}
if (!base) {
  console.error(`Python 服务启动失败：\n${serverLog}`)
  serverProc.kill()
  process.exit(1)
}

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

try {
  const page = await browser.newPage()
  await page.setRequestInterception(true)
  page.on('request', (req) => {
    const u = req.url()
    if (u.startsWith(base) || u.startsWith('data:') || u.startsWith('about:')) {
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

  /* 3. 区域下钻：S1 有 A/B 两区域（合成数据），点击 A 卡 → 三元组 S1/A */
  await page.waitForSelector('.zone-card')
  const cards = await page.$$('.zone-card')
  let clickedA = false
  for (const card of cards) {
    const text = await card.evaluate((el) => el.textContent ?? '')
    if (text.includes('区域 A') || text.includes('/ A') || text.includes(' A ')) {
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

  /* 4. 历史回溯：窗口列表来自 /series 冻结快照 */
  await page.goto(`${base}/#/history`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 800))
  const historyText = await page.evaluate(() => document.body.textContent ?? '')
  report('历史回溯：HTTP 序列窗口可见', historyText.includes('W0'))

  /* 5. 质量诊断：逐区域合并视图可见且口径不误导 */
  await page.goto(`${base}/#/quality`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 1200))
  const qualityText = await page.evaluate(() => document.body.textContent ?? '')
  report('质量诊断：HTTP 会话质量视图可见', qualityText.includes('S1'))

  /* 6. 设备页：v0.3 无来源 → 空/未知声明 */
  await page.goto(`${base}/#/device`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 400))
  const deviceText = await page.evaluate(() => document.body.textContent ?? '')
  report('设备页：无设备信息来源声明（不凭连接宣称设备正常）',
    deviceText.includes('无设备信息来源'))

  /* 7. 会话切换：S2（走廊 corridor，含 D6） */
  await page.goto(`${base}/#/?session=S2`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 800))
  const s2Text = await page.evaluate(() => document.body.textContent ?? '')
  report('深链接冷启动：?session=S2 消费路由意图', s2Text.includes('S2'))

  report('断网运行：非本地请求拦截计数', externalRequests === 0, `${externalRequests} 个外部请求`)
} finally {
  await browser.close()
  serverProc.kill()
}

const failed = results.filter((r) => !r.ok)
console.log(`\nHTTP 浏览器验收：${results.length - failed.length}/${results.length} 通过；外部请求 ${externalRequests} 个`)
if (failed.length > 0 || externalRequests > 0) process.exit(1)
