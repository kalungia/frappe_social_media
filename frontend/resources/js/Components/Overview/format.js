const number = new Intl.NumberFormat()
const compact = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 })

export const fmt = (value) => (value === null || value === undefined ? '—' : number.format(value))

export const short = (value) =>
  value === null || value === undefined ? '—' : Math.abs(value) >= 10000 ? compact.format(value) : number.format(value)

export const signed = (value) => {
  if (value === null || value === undefined) return '—'
  if (value > 0) return `+${number.format(value)}`
  if (value < 0) return `−${number.format(Math.abs(value))}`
  return '0'
}

const parseDay = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export const day = (iso) =>
  iso ? parseDay(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : ''

export const dayTime = (iso) => {
  if (!iso) return ''
  const date = new Date(iso)
  const sameYear = date.getFullYear() === new Date().getFullYear()
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' }),
    hour: 'numeric',
    minute: '2-digit'
  })
}

export const toneOf = (value) => (value > 0 ? 'up' : value < 0 ? 'down' : 'flat')

export const SERIES_COLORS = ['#4f46e5', '#0d9488', '#f59e0b', '#db2777', '#0ea5e9', '#7c3aed', '#65a30d', '#ea580c']
