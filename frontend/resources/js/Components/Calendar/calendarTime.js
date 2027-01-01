import { addDays, addMonths, endOfMonth, endOfWeek, format, parseISO, startOfMonth, startOfWeek } from 'date-fns'

export const VIEWS = [
  { value: '4days', label: '4 days', days: 4, columns: 4 },
  { value: 'week', label: 'Week', days: 7, columns: 7 },
  { value: '2weeks', label: '2 weeks', days: 14, columns: 7 },
  { value: 'month', label: 'Month', days: null, columns: 7 }
]

export const viewOf = value => VIEWS.find(view => view.value === value) || VIEWS[1]

export const WEEKDAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export const weekdayName = date => WEEKDAY_NAMES[(parseISO(date).getDay() + 6) % 7]

const toMinutes = hhmm => {
  const [hour, minute] = String(hhmm).split(':').map(Number)
  return hour * 60 + minute
}

export { toMinutes }

export const compactTime = (hhmm, timeFormat = 12) => {
  if (!hhmm) return ''
  const [hour, minute] = hhmm.split(':').map(Number)

  if (Number(timeFormat) === 24) {
    return `${hour}:${String(minute).padStart(2, '0')}`
  }

  const suffix = hour < 12 ? 'a' : 'p'
  const h12 = hour % 12 || 12

  return minute ? `${h12}:${String(minute).padStart(2, '0')}${suffix}` : `${h12}${suffix}`
}

export const longTime = (hhmm, timeFormat = 12) => {
  if (!hhmm) return ''
  return format(parseISO(`2000-01-01T${hhmm}`), Number(timeFormat) === 24 ? 'HH:mm' : 'h:mm a')
}

export const dayLabel = (date, today) => {
  if (date === today) return 'Today'
  if (date === format(addDays(parseISO(today), 1), 'yyyy-MM-dd')) return 'Tomorrow'
  return format(parseISO(date), 'EEE, MMM d')
}

export const whenLabel = (date, time, today, timeFormat = 12) => {
  if (!date) return 'No time set'
  const day = parseISO(date)
  const diff = Math.round((day - parseISO(today)) / 86400000)
  let prefix

  if (diff === 0) prefix = 'Today'
  else if (diff === 1) prefix = 'Tomorrow'
  else if (diff > 1 && diff < 7) prefix = format(day, 'EEE')
  else prefix = format(day, day.getFullYear() === parseISO(today).getFullYear() ? 'MMM d' : 'MMM d, yyyy')

  return `${prefix} ${longTime(time, timeFormat)}`
}

export const viewDays = (type, start, weekStartsOn = 1) => {
  const view = viewOf(type)
  const from = parseISO(start)

  if (view.days) {
    return Array.from({ length: view.days }, (_, index) => format(addDays(from, index), 'yyyy-MM-dd'))
  }

  const first = startOfWeek(startOfMonth(from), { weekStartsOn })
  const last = endOfWeek(endOfMonth(from), { weekStartsOn })
  const days = []

  for (let day = first; day <= last; day = addDays(day, 1)) {
    days.push(format(day, 'yyyy-MM-dd'))
  }

  return days
}

export const shiftStart = (type, start, direction) => {
  const view = viewOf(type)
  const from = parseISO(start)

  return format(view.days ? addDays(from, direction * view.days) : addMonths(from, direction), 'yyyy-MM-dd')
}

export const rangeLabel = (type, start, today) => {
  const view = viewOf(type)
  const from = parseISO(start)

  if (!view.days) return format(from, 'MMMM yyyy')

  const to = addDays(from, view.days - 1)
  const thisYear = parseISO(today).getFullYear()
  const sameMonth = from.getMonth() === to.getMonth() && from.getFullYear() === to.getFullYear()
  const year = to.getFullYear() !== thisYear || from.getFullYear() !== to.getFullYear() ? `, ${to.getFullYear()}` : ''
  return `${format(from, 'MMM d')} to ${format(to, sameMonth ? 'd' : 'MMM d')}${year}`
}

export const takenSlots = (times, posts) => {
  const taken = new Set()
  const minutes = posts
    .filter(post => post.status !== 'FAILED' && post.scheduled_at?.time)
    .map(post => toMinutes(post.scheduled_at.time))

  times.forEach((time, index) => {
    const start = toMinutes(time)
    const next = times[index + 1] ? toMinutes(times[index + 1]) : Infinity
    const end = Math.min(start + 60, next)

    if (minutes.some(minute => minute >= start && minute < end)) {
      taken.add(time)
    }
  })

  return taken
}
