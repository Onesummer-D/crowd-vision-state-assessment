/**
 * W1 证据截图采集（puppeteer-core 驱动本机 Edge，无新下载浏览器）。
 *
 * 前置：npm run build。本脚本自行静态托管 dist（临时端口），
 * 覆盖写入 ../evidence/，文件名与 README 验收清单一一对应。
 *
 * 桌面 1280x900：六页面；移动端 390x844 / 375x812：各两页。
 */
import { createServer } from 'node:http'
import { readFileSync, existsSync, statSync } from 'node:fs'
import { join, extname } from 'node:path'
import { fileURLToPath } from 'node:url'
import puppeteer from 'puppeteer-core'

const DIST = fileURLToPath(new URL('../dist', import.meta.url))
const OUT = fileURLToPath(new URL('../../evidence', import.meta.url))
const EDGE_CANDIDATES = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
]
const EDGE = EDGE_CANDIDATES.find((p) => existsSync(p))
if (!EDGE) {
  console.error('未找到 Edge，无法采集截图')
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
const BASE = `http://127.0.0.1:${server.address().port}`

const SHOTS = [
  ['01-overview-desktop.png', '/#/', 1280, 900],
  ['02-zone-desktop.png', '/#/zone?session=S1&zone=A', 1280, 900],
  ['03-history-desktop.png', '/#/history', 1280, 900],
  ['04-quality-desktop.png', '/#/quality', 1280, 900],
  ['05-device-desktop.png', '/#/device', 1280, 900],
  ['06-about-desktop.png', '/#/about', 1280, 900],
  ['07-overview-mobile-390.png', '/#/', 390, 844],
  ['08-zone-mobile-390.png', '/#/zone?session=S1&zone=A', 390, 844],
  ['09-overview-mobile-375.png', '/#/', 375, 812],
  ['10-quality-mobile-375.png', '/#/quality', 375, 812],
]

const browser = await puppeteer.launch({
  executablePath: EDGE,
  headless: true,
  args: ['--no-first-run', '--disable-gpu'],
})

try {
  const page = await browser.newPage()
  for (const [file, route, width, height] of SHOTS) {
    await page.setViewport({ width, height, deviceScaleFactor: 1 })
    await page.goto(`${BASE}${route}`, { waitUntil: 'networkidle0' })
    await page.waitForSelector('.prototype-banner', { timeout: 5000 })
    await new Promise((r) => setTimeout(r, 350))
    const target = join(OUT, file)
    await page.screenshot({ path: target })
    const kb = (statSync(target).size / 1024).toFixed(1)
    console.log(`OK  ${file}  ${width}x${height}  ${kb} kB  <- ${route}`)
  }
} finally {
  await browser.close()
  server.close()
}
