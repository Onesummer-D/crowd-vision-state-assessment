/**
 * 离线验证：构建产物不得引用任何外部 URL（CDN/外网字体/远程接口）。
 * 用法：npm run build && npm run check:offline
 */
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const DIST = fileURLToPath(new URL('../dist', import.meta.url))
// 只检测会产生实际网络请求的引用形态；XML 命名空间（w3.org）、
// 错误文档链接（vuejs.org）与源码注释中的 URL 不构成外部依赖。
const PATTERNS = [
  /src\s*=\s*["']https?:\/\//i,
  /href\s*=\s*["']https?:\/\//i,
  /url\(\s*["']?https?:\/\//i,
  /\bfetch\(\s*["']https?:\/\//i,
  /@import\s+url\(/i,
  /import\(\s*["']https?:\/\//i,
]

function* walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) yield* walk(p)
    else if (/\.(js|css|html|map)$/.test(name)) yield p
  }
}

let failures = 0
for (const file of walk(DIST)) {
  const content = readFileSync(file, 'utf8')
  for (const re of PATTERNS) {
    if (re.test(content)) {
      console.error(`外部引用命中: ${file} (${re})`)
      failures++
    }
  }
}

if (failures > 0) {
  console.error(`check:offline FAILED (${failures} hits)`)
  process.exit(1)
}
console.log('check:offline OK — 构建产物无外部 URL 引用')
