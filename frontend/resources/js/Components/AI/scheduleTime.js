import { format, isToday, isTomorrow, parseISO } from 'date-fns'
import useSettings from '@/Composables/useSettings'

export function parseOffer(value) {
  const match = String(value || '').match(/(\d{4}-\d{2}-\d{2})[ T](\d{1,2}:\d{2})/)
  return match ? { date: match[1], time: match[2].padStart(5, '0') } : null
}

export function offerLabel(offer) {
  if (!offer) return ''
  const { timeFormat } = useSettings()
  const when = parseISO(`${offer.date}T${offer.time}`)
  const clock = format(when, timeFormat === 24 ? 'HH:mm' : 'h:mmaaa')
  if (isToday(when)) return clock
  if (isTomorrow(when)) return `tomorrow ${clock}`
  return `${format(when, 'EEE d MMM')}, ${clock}`
}
