const formatter = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })

const steps = [
  ['year', 365 * 24 * 3600],
  ['month', 30 * 24 * 3600],
  ['week', 7 * 24 * 3600],
  ['day', 24 * 3600],
  ['hour', 3600],
  ['minute', 60]
]

export const relativeTime = (iso, now = Date.now()) => {
  if (!iso) {
    return ''
  }

  const seconds = Math.round((new Date(iso).getTime() - now) / 1000)

  if (Math.abs(seconds) < 60) {
    return 'just now'
  }

  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) {
      return formatter.format(Math.round(seconds / size), unit)
    }
  }

  return 'just now'
}

export const shortRelativeTime = (iso, now = Date.now()) =>
  relativeTime(iso, now).replace(' minutes', ' min').replace(' minute', ' min').replace(' hours', 'h').replace(' hour', 'h')
