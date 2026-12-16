/**
 * 展示层格式化：全工程唯一允许做数值舍入的地方。
 * 业务数据在 ViewModel 中始终保留计算精度，到这里才控制小数位数。
 * null（缺失）与 0（真实零值）的区分也在此强制：null 渲染为占位符，绝不输出 "0"。
 */

export const NULL_PLACEHOLDER = '—'

/** 人数：整数；null → — */
export function fmtCount(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : String(v)
}

/** 密度：2 位小数；null → — */
export function fmtDensity(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : v.toFixed(2)
}

/** 覆盖率：0–1 → 百分比整数；null → — */
export function fmtCoverage(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : `${Math.round(v * 100)}%`
}

/** 通用小数（候选指标原始值），保留 3 位；null → — */
export function fmtMetric(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : v.toFixed(3)
}

/** 百分比类派生诊断（D4 阶段参考偏离率等）：1 位小数；null → — */
export function fmtPercent(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : `${(v * 100).toFixed(1)}%`
}

/** 候选域分值 INMV（0–100 尺度）：1 位小数；null → — */
export function fmtInmv(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : v.toFixed(1)
}

/** 速度（m/s）：2 位小数；null → — */
export function fmtSpeed(v: number | null): string {
  return v === null ? NULL_PLACEHOLDER : v.toFixed(2)
}
