import { describe, expect, it } from 'vitest'
import {
  fmtCount,
  fmtCoverage,
  fmtDensity,
  fmtMetric,
  fmtPercent,
  NULL_PLACEHOLDER,
} from '../viewmodels/format'

describe('展示层格式化：null 与 0 严格区分', () => {
  it('null 渲染占位符，绝不输出 0', () => {
    expect(fmtCount(null)).toBe(NULL_PLACEHOLDER)
    expect(fmtDensity(null)).toBe(NULL_PLACEHOLDER)
    expect(fmtCoverage(null)).toBe(NULL_PLACEHOLDER)
    expect(fmtMetric(null)).toBe(NULL_PLACEHOLDER)
    expect(fmtPercent(null)).toBe(NULL_PLACEHOLDER)
  })

  it('真实零值照常渲染', () => {
    expect(fmtCount(0)).toBe('0')
    expect(fmtDensity(0)).toBe('0.00')
    expect(fmtCoverage(0)).toBe('0%')
    expect(fmtMetric(0)).toBe('0.000')
    expect(fmtPercent(0)).toBe('0.0%')
  })

  it('仅在展示层舍入：保留原值精度', () => {
    const v = 0.8571428571428571
    expect(fmtDensity(v)).toBe('0.86')
    expect(v).toBeCloseTo(0.8571428571, 9) // 原值未被改动
    expect(fmtMetric(v)).toBe('0.857')
  })

  it('D4 百分比 1 位小数', () => {
    expect(fmtPercent(0.125)).toBe('12.5%')
  })
})
