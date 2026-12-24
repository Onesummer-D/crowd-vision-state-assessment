/**
 * W1 浏览器级验收测试（puppeteer-core 驱动本机 Edge，无新下载浏览器）。
 *
 * 覆盖（P0.4 复审清单）：
 * 区域下钻三元组 / 会话往返切换 / 历史窗口选择 / 真实零值与缺失 /
 * fault 无残留 / 未核验证据提示抑制 / D7 pending 无分值 /
 * 移动端 375/390 元素边界 / 键盘可达 / 断网运行（拦截全部非本地请求）。
 *
 * 前置：npm run build；本脚本自行静态托管 dist。
 * 输出：控制台验收日志（重定向到 evidence/browser-test.log）。
 */
import { createServer } from 'node:http'
import { readFileSync, existsSync, statSync } from 'node:fs'
import { join, extname } from 'node:path'
import { fileURLToPath } from 'node:url'
import puppeteer from 'puppeteer-core'

const DIST = fileURLToPath(new URL('../dist', import.meta.url))
const EDGE_CANDIDATES = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
]
const EDGE = EDGE_CANDIDATES.find((p) => existsSync(p))
if (!EDGE) {
  console.error('未找到 Edge，无法执行浏览器测试')
  process.exit(1)
}

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png' }

const server = createServer((req, res) => {
  const url = (req.url ?? '/').split('?')[0].split('#')[0]
  const path = join(DIST, url === '/' ? 'index.html' : url)
  if (!path.startsWith(DIST) || !existsSync(path) || !statSync(path).isFile()) {
    res.writeHead(404)
    res.end('not found')
    return
  }
  res.writeHead(200, { 'Content-Type': MIME[extname(path)] ?? 'application/octet-stream' })
  res.end(readFileSync(path))
})

await new Promise((r) => server.listen(0, '127.0.0.1', r))
const PORT = server.address().port
const BASE = `http://127.0.0.1:${PORT}`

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
  // 断网语义：拦截并记录一切非本地请求（LAN 访问场景不得有外网依赖）
  await page.setRequestInterception(true)
  page.on('request', (req) => {
    const u = req.url()
    if (u.startsWith(BASE) || u.startsWith('data:') || u.startsWith('about:')) {
      void req.continue()
    } else {
      externalRequests += 1
      void req.abort()
    }
  })
  page.on('pageerror', (e) => report('页面 JS 错误', false, String(e)))

  /* 1. 六页面桌面走查 */
  const routes = ['/', '/zone', '/history', '/quality', '/device', '/about']
  for (const r of routes) {
    await page.goto(`${BASE}/?mode=fixture#${r}`, { waitUntil: 'networkidle0' })
    const banner = await page.$('.prototype-banner')
    report(`页面走查 ${r}`, !!banner)
  }

  /* 2. 区域下钻三元组：点击总览区域 D 卡 → /zone?zone=D 且三元组含 D */
  await page.goto(`${BASE}/?mode=fixture#/`, { waitUntil: 'networkidle0' })
  await page.waitForSelector('.zone-card')
  const cards = await page.$$('.zone-card')
  let clicked = false
  for (const card of cards) {
    const text = await card.evaluate((el) => el.textContent ?? '')
    if (text.includes('设备故障')) {
      await card.click()
      clicked = true
      break
    }
  }
  await page.waitForFunction(() => location.hash.includes('/zone'), { timeout: 5000 }).catch(() => {})
  const zoneUrl = page.url()
  const triple = await page.$eval('.card .card-title', (el) => el.textContent ?? '').catch(() => '')
  report('区域卡片下钻（fault 卡）', clicked && zoneUrl.includes('zone=D') && triple.includes('/ D /'), zoneUrl)

  /* 3. fault 无残留：详情为 fault 且无伪造指标 */
  const faultText = await page.evaluate(() => document.body.textContent ?? '')
  report(
    'fault 详情无伪造指标/末次观测',
    faultText.includes('设备故障') && faultText.includes('—（fault/no_data 不伪造）'),
  )

  /* 3b. 下钻后连续操作：store 为唯一权威，旧 query 不得强制恢复旧选择 */
  await page.waitForSelector('#zone-select')
  await page.select('#zone-select', 'A')
  await new Promise((r) => setTimeout(r, 400))
  let zoneText = await page.evaluate(() => document.body.textContent ?? '')
  report(
    '下钻 S1/D 后切区域 A（不被旧 query 拉回）',
    zoneText.includes('三元组：S1 / A /') && !zoneText.includes('三元组：S1 / D /'),
  )
  await page.select('#global-session', 'S2')
  await new Promise((r) => setTimeout(r, 500))
  zoneText = await page.evaluate(() => document.body.textContent ?? '')
  report(
    '下钻后切会话 S2（不被旧路由拉回 S1）',
    zoneText.includes('三元组：S2 /') && !zoneText.includes('三元组：S1 /'),
  )

  /* 3c. no_data 区域 C 下钻：展示 no_data 窗口而非空态 */
  await page.goto(`${BASE}/?mode=fixture#/`, { waitUntil: 'networkidle0' })
  await page.waitForSelector('#global-session')
  await page.select('#global-session', 'S1') // 3b 末尾会话为 S2，切回 S1
  await new Promise((r) => setTimeout(r, 500))
  await page.waitForSelector('.zone-card')
  const cardsC = await page.$$('.zone-card')
  let clickedC = false
  for (const card of cardsC) {
    const text = await card.evaluate((el) => el.textContent ?? '')
    if (text.includes('暂无数据')) {
      await card.click()
      clickedC = true
      break
    }
  }
  await new Promise((r) => setTimeout(r, 500))
  const zoneCText = await page.evaluate(() => document.body.textContent ?? '')
  report(
    'no_data 区域 C 可下钻展示 no_data 窗口',
    clickedC && zoneCText.includes('三元组：S1 / C /') && zoneCText.includes('no_window_data'),
  )

  /* 4. 历史窗口选择：切 W034（真实 0）与 W035（缺失） */
  await page.goto(`${BASE}/?mode=fixture#/history`, { waitUntil: 'networkidle0' })
  await page.waitForSelector('#hist-window-select')
  // 3b 末尾会话为 S2：先切回 S1，再显式选择区域 A
  await page.select('#global-session', 'S1')
  await new Promise((r) => setTimeout(r, 500))
  await page.select('#hist-zone-select', 'A')
  await new Promise((r) => setTimeout(r, 500))
  await page.select('#hist-window-select', 'W034')
  await new Promise((r) => setTimeout(r, 500))
  let detailText = await page.evaluate(() => document.body.textContent ?? '')
  report('历史窗口 W034 真实零值', detailText.includes('W034') && detailText.includes('人数 0'))
  await page.select('#hist-window-select', 'W035')
  await new Promise((r) => setTimeout(r, 500))
  detailText = await page.evaluate(() => document.body.textContent ?? '')
  report('历史窗口 W035 缺失不填零', detailText.includes('W035') && detailText.includes('人数 —'))

  /* 4b. 历史窗口快速切换（无中间等待）：最终详情与最终选择一致 */
  await page.select('#hist-window-select', 'W034')
  await page.select('#hist-window-select', 'W038')
  await new Promise((r) => setTimeout(r, 500))
  detailText = await page.evaluate(() => document.body.textContent ?? '')
  report(
    '历史窗口快速切换后详情一致',
    detailText.includes('窗口详情：S1 / A / W038') && !detailText.includes('窗口详情：S1 / A / W034'),
  )

  /* 5. 会话往返切换：S1→S2→S1，质量问题不串会话（按消息文本判定，code 仅存在于展开行） */
  await page.goto(`${BASE}/?mode=fixture#/quality`, { waitUntil: 'networkidle0' })
  await page.waitForSelector('#global-session')
  await new Promise((r) => setTimeout(r, 400))
  const s1Text = await page.evaluate(() => document.body.textContent ?? '')
  const s1HasFault = s1Text.includes('边缘节点心跳丢失')
  await page.select('#global-session', 'S2')
  await new Promise((r) => setTimeout(r, 500))
  const s2Text = await page.evaluate(() => document.body.textContent ?? '')
  report(
    '会话切换 S1→S2 质量不串用',
    s1HasFault && !s2Text.includes('心跳丢失') && s2Text.includes('设备未布设'),
  )
  await page.select('#global-session', 'S1')
  await new Promise((r) => setTimeout(r, 500))
  const backText = await page.evaluate(() => document.body.textContent ?? '')
  report('会话往返 S2→S1 恢复', backText.includes('边缘节点心跳丢失'))

  /* 6. 证据抑制与 D7 pending：区域 B 详情 */
  await page.goto(`${BASE}/?mode=fixture#/zone?session=S1&zone=B`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 300))
  const zoneBText = await page.evaluate(() => document.body.textContent ?? '')
  report(
    '未核验证据提示被抑制（区域 B）',
    zoneBText.includes('已抑制') && !zoneBText.includes('候选分数异常提示（合成占位，未经核验）'),
  )
  report('标定无效物理密度缺失', zoneBText.includes('峰值密度（D1 原始量）') && !/0\.48/.test(zoneBText))

  await page.goto(`${BASE}/?mode=fixture#/zone?session=S1&zone=A`, { waitUntil: 'networkidle0' })
  await new Promise((r) => setTimeout(r, 300))
  const zoneAText = await page.evaluate(() => document.body.textContent ?? '')
  const d7InmvCell = await page.evaluate(() => {
    const rows = [...document.querySelectorAll('table.data tbody tr')]
    const row = rows.find((r) => (r.textContent ?? '').includes('在线停留下界'))
    return row?.querySelectorAll('td')[3]?.textContent?.trim() ?? ''
  })
  report('D7 pending 无候选分值（INMV 列为 —）', d7InmvCell === '—', `INMV="${d7InmvCell}"`)

  /* 7. 键盘可达：Tab 聚焦导航链接与选择器 */
  await page.goto(`${BASE}/?mode=fixture#/`, { waitUntil: 'networkidle0' })
  await page.keyboard.press('Tab')
  const focused = await page.evaluate(() => document.activeElement?.textContent ?? document.activeElement?.id ?? '')
  report('键盘 Tab 可达（导航/控件可聚焦）', focused.length > 0)

  /* 8. 移动端 375/390 元素边界：scrollWidth 不得超出视口 */
  for (const width of [375, 390]) {
    await page.setViewport({ width, height: 844 })
    for (const r of ['/', '/zone', '/history', '/quality']) {
      await page.goto(`${BASE}/?mode=fixture#${r}`, { waitUntil: 'networkidle0' })
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      report(`移动端 ${width}px 无横向溢出 ${r}`, overflow <= 0, `scrollWidth 超出 ${overflow}px`)
    }
  }

  report('断网运行：非本地请求拦截计数', externalRequests === 0, `${externalRequests} 个外部请求`)
} finally {
  await browser.close()
  server.close()
}

const failed = results.filter((r) => !r.ok)
console.log(`\n浏览器验收：${results.length - failed.length}/${results.length} 通过；外部请求 ${externalRequests} 个`)
if (failed.length > 0 || externalRequests > 0) process.exit(1)
