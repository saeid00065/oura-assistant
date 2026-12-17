import type { Num } from './api'

export const COLORS = {
  readiness: '#2dd4bf',
  sleep: '#818cf8',
  activity: '#fbbf24',
  hrv: '#34d399',
  heart: '#f87171',
  temp: '#fb923c',
  deep: '#4f46e5',
  rem: '#a78bfa',
  light: '#c7d2fe',
  awake: '#64748b',
  muted: '#8b97b0',
  line: '#243049',
}

/** Decimal clock hours (may exceed 24 for after-midnight) to "HH:MM". */
export function clock(h: Num): string {
  if (h == null) return '–'
  const total = Math.round((((h % 24) + 24) % 24) * 60)
  return `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export function hoursMin(h: Num): string {
  if (h == null) return '–'
  const m = Math.round(h * 60)
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`
}

export function num(v: Num, digits = 0): string {
  if (v == null) return '–'
  return v.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function metric(v: Num, unit: string): string {
  switch (unit) {
    case 'clock': return clock(v)
    case 'h': return hoursMin(v)
    case 'score': return num(v)
    case 'steps': return num(v)
    case '°C': return v == null ? '–' : `${v > 0 ? '+' : ''}${v.toFixed(2)} °C`
    case 'ms': case 'bpm': case 'kcal': case 'min': return `${num(v)} ${unit}`
    case '%': return `${num(v)}%`
    case 'level': return v == null ? '–' : RESILIENCE[Math.round(v) - 1] ?? num(v)
    case 'years': return v == null ? '–' : `${num(v)} yrs`
    case 'ml/kg/min': return v == null ? '–' : `${num(v)} ml/kg/min`
    default: return num(v, 1)
  }
}

const RESILIENCE = ['Limited', 'Adequate', 'Solid', 'Strong', 'Exceptional']

export function shortDate(iso: string): string {
  return new Date(iso + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function longDate(iso: string): string {
  return new Date(iso + 'T00:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })
}

export function scoreColor(v: Num): string {
  if (v == null) return COLORS.muted
  if (v >= 85) return '#34d399'
  if (v >= 70) return '#2dd4bf'
  if (v >= 60) return '#fbbf24'
  return '#f87171'
}

export function scoreLabel(v: Num): string {
  if (v == null) return 'No data'
  if (v >= 85) return 'Optimal'
  if (v >= 70) return 'Good'
  if (v >= 60) return 'Fair'
  return 'Pay attention'
}

export function rolling(values: Num[], window: number): Num[] {
  return values.map((_, i) => {
    const slice = values.slice(Math.max(0, i - window + 1), i + 1).filter((v): v is number => v != null)
    return slice.length ? slice.reduce((a, b) => a + b, 0) / slice.length : null
  })
}
