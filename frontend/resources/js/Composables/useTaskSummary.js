const OP_WORDS = {
  '=': 'is',
  '!=': 'is not',
  '>': 'is more than',
  '>=': 'is at least',
  '<': 'is less than',
  '<=': 'is at most',
  'is set': 'is filled in',
  'is not set': 'is empty',
  contains: 'contains',
  in: 'is one of'
}

const BECOMES_WORDS = {
  '=': 'becomes',
  '!=': 'stops being',
  '>': 'goes above',
  '>=': 'reaches',
  '<': 'drops below',
  '<=': 'drops to',
  'is set': 'gets filled in',
  'is not set': 'is cleared',
  contains: 'comes to contain',
  in: 'becomes one of'
}

const EVENT_WORDS = {
  Created: 'is created',
  Updated: 'is updated',
  Submitted: 'is submitted',
  Cancelled: 'is cancelled',
  Deleted: 'is deleted'
}

const DAY_NAMES = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday', sat: 'Saturday', sun: 'Sunday' }

export const WEEKDAYS = Object.keys(DAY_NAMES)

export const article = word => (/^[aeiou]/i.test(word || '') ? 'an' : 'a')

const listWords = items => {
  if (items.length <= 1) {
    return items.join('')
  }

  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`
}

const label = (labels, fieldname) => labels?.[fieldname] || (fieldname || '').replace(/_/g, ' ')

const conditionWords = (task, labels) => {
  const rows = (task.conditions || []).filter(row => row.fieldname)
  const words = task.becomes_true ? BECOMES_WORDS : OP_WORDS
  const parts = rows.map(row => {
    const value = ['is set', 'is not set'].includes(row.operator) ? '' : ` ${row.value === '' ? '""' : row.value}`

    return `${label(labels, row.fieldname)} ${words[row.operator] || row.operator}${value}`
  })

  if ((task.condition_expression || '').trim()) {
    parts.push('a custom condition holds')
  }

  return parts
}

const at = time => (time ? ` at ${String(time).slice(0, 5)}` : '')

const host = url => {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url || 'a feed'
  }
}

export const scheduleWords = task => {
  if (task.frequency === 'Daily') {
    return `Every day${at(task.run_time)}`
  }

  if (task.frequency === 'Monthly') {
    return `On day ${task.month_day || 1} of every month${at(task.run_time)}`
  }

  if (task.frequency === 'Cron') {
    return task.cron ? `On the schedule “${task.cron}”` : 'On a custom schedule'
  }

  const days = (task.weekdays || 'mon')
    .split(',')
    .map(day => day.trim())
    .filter(day => DAY_NAMES[day])
    .map(day => DAY_NAMES[day])

  return `Every ${listWords(days.length ? days : ['Monday'])}${at(task.run_time)}`
}

export const triggerSentence = (task, labels = {}) => {
  const doctype = task.ref_doctype || 'record'
  let sentence

  if (task.trigger_type === 'Schedule') {
    sentence = scheduleWords(task)

    if (task.pick_records && task.ref_doctype) {
      const count = Number(task.pick_count) || 1
      sentence += `, for ${count === 1 ? `one ${doctype}` : `${count} ${doctype} records`}`
    }
  } else if (task.trigger_type === 'Feed') {
    const every = { '15 minutes': 'every 15 minutes', Hourly: 'hourly', Daily: 'daily' }[task.feed_interval] || 'hourly'
    sentence = `When ${task.feed_url ? `${host(task.feed_url)} publishes` : 'a feed gets'} a new item (checked ${every})`
  } else if (task.trigger_type === 'Webhook') {
    sentence = 'When another system calls this task’s webhook'
  } else if (task.event === 'Field changes') {
    const fields = (task.watch_fields || []).map(f => label(labels, f))
    sentence = `When ${fields.length ? listWords(fields) : 'a chosen field'} change${fields.length === 1 ? 's' : ''} on ${article(doctype)} ${doctype}`
  } else {
    sentence = `When ${article(doctype)} ${doctype} ${EVENT_WORDS[task.event] || 'changes'}`
  }

  const conditions = conditionWords(task, labels)

  if (conditions.length && (task.trigger_type === 'Record event' || task.pick_records || ['Feed', 'Webhook'].includes(task.trigger_type))) {
    sentence += ` and ${listWords(conditions)}`
  }

  if (task.record_scope === 'Specific records' && (task.records || []).length && task.trigger_type !== 'Feed' && task.trigger_type !== 'Webhook') {
    const count = task.records.length
    sentence += ` (only ${count === 1 ? 'one chosen record' : `${count} chosen records`})`
  }

  return sentence
}

export const outputSentence = (task, labels = {}) => {
  if (task.output_mode === 'Post now') {
    return 'Post right away'
  }

  if (task.output_mode === 'Schedule') {
    switch (task.schedule_mode) {
      case 'Hours after the event':
        return `Schedule ${Number(task.delay_hours) || 1} hour${Number(task.delay_hours) === 1 ? '' : 's'} later`
      case 'From a date field': {
        const offset = Number(task.date_offset_hours) || 0
        const field = task.date_field ? label(labels, task.date_field) : 'a date field'

        if (!offset) {
          return `Schedule at the record’s ${field}`
        }

        const hours = Math.abs(offset)
        const amount = hours % 24 === 0 ? `${hours / 24} day${hours === 24 ? '' : 's'}` : `${hours} hour${hours === 1 ? '' : 's'}`

        return `Schedule ${amount} ${offset < 0 ? 'before' : 'after'} the record’s ${field}`
      }
      case 'Time of day':
        return `Schedule for the next ${String(task.time_of_day || '09:00').slice(0, 5)}`
      default:
        return 'Schedule in the next free slot'
    }
  }

  return 'Draft for approval'
}

export const runStatusVariant = status =>
  ({ Posted: 'success', Scheduled: 'info', Drafted: 'neutral', Queued: 'warning', Skipped: 'light', Failed: 'error' })[status] || 'neutral'
