const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`
const mediaCount = (args) => (args?.media_ids || []).length || 1

const STEPS = {
  list_accounts: ['Checking your accounts', 'Checked your accounts'],
  get_brand_kit: ['Reading your brand kit', 'Read your brand kit'],
  create_draft: ['Saving the draft', 'Saved the draft'],
  update_draft: ['Updating the draft', 'Updated the draft'],
  get_draft: ['Reading the draft', 'Read the draft'],
  list_recent_posts: ['Looking at recent posts', 'Looked at recent posts'],
  remember: ['Saving a rule to your brand kit', 'Saved a rule to your brand kit'],
  update_brand_kit: ['Updating your brand kit', 'Updated your brand kit'],
  next_open_time: ['Finding a good time to post', 'Found a good time to post'],
  offer_schedule: ['Suggesting a time', 'Suggested a time'],
  ask_user: ['Asking you', 'Asked you'],
  list_media: ['Looking through your media', 'Looked through your media'],
  attach_media_to_draft: [(a) => `Adding ${plural(mediaCount(a), 'image')}`, (a) => `Added ${plural(mediaCount(a), 'image')}`],
  remove_media_from_draft: [(a) => `Removing ${plural(mediaCount(a), 'image')}`, (a) => `Removed ${plural(mediaCount(a), 'image')}`],
  make_graphic: ['Designing the graphic', 'Designed the graphic'],
  edit_graphic: ['Changing the graphic', 'Changed the graphic'],
  get_graphic: ['Looking at the image', 'Looked at the image'],
  edit_photo: ['Editing the photo', 'Edited the photo'],
  edit_photos: [(a) => `Editing ${plural(mediaCount(a), 'photo')}`, (a) => `Edited ${plural(mediaCount(a), 'photo')}`],
  search_stock_photos: ['Searching stock photos', 'Searched stock photos'],
  add_stock_photos: ['Saving stock photos', 'Saved stock photos']
}

const TIMED = ['assistant_message', 'tool_result', 'approval_required', 'run_ended', 'run_error']

export const MEDIA_TOOLS = ['make_graphic', 'edit_graphic', 'edit_photo', 'edit_photos']
export const DRAFT_TOOLS = ['create_draft', 'update_draft', 'attach_media_to_draft', 'remove_media_from_draft', 'add_stock_photos', ...MEDIA_TOOLS]
export const ASK_USER = 'ask_user'
export const OFFER_SCHEDULE = 'offer_schedule'
export const BRAND_TOOLS = ['remember', 'update_brand_kit']

const CARDS = { [ASK_USER]: 'question', [OFFER_SCHEDULE]: 'schedule' }

const ENDINGS = {
  max_turns: 'The writer stopped after too many steps.',
  budget: 'The writer hit its token budget.',
  length: 'The reply was cut short.',
  aborted: 'Stopped.',
  denied: 'Stopped: you said no.',
  error: 'Something went wrong.'
}

const CONTEXT = /^((\[[^\]\n]*\]\s*)+)\n/
const APPENDED = [/\n<today>[^\n]*<\/today>$/, /\n<memory>\n[\s\S]*?\n<\/memory>$/]

export function toolName(name) {
  return String(name || '').split('__').pop()
}

export function stepLabel(name, args, live = false) {
  const tool = toolName(name)
  const label = STEPS[tool]?.[live ? 0 : 1]
  if (typeof label === 'function') return label(args)
  return label || tool.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

export function rawText(content) {
  let text = typeof content === 'string'
    ? content
    : (content || []).filter((block) => block.type === 'text').map((block) => block.text).join('\n')
  for (const pattern of APPENDED) text = text.replace(pattern, '')
  return text
}

function parseUser(row) {
  const raw = rawText(row.content)
  const context = raw.match(CONTEXT)?.[1] || ''
  const ids = (key) => (context.match(new RegExp(`\\[${key}: ([^\\]]*)\\]`))?.[1] || '').split(',').map((id) => id.trim()).filter(Boolean)
  return {
    text: raw.replace(CONTEXT, '').trim(),
    raw,
    media: ids('media'),
    accounts: ids('accounts'),
    draft: ids('draft')[0] || null,
    ts: row.ts
  }
}

export function activePath(rows) {
  if (!rows.length) return []
  const bySeq = new Map(rows.map((row) => [row.seq, row]))
  let leaf = rows[rows.length - 1].seq
  let marker = bySeq.get(leaf)
  while (marker && marker.type === 'rewind' && marker.target_seq < leaf) {
    leaf = marker.target_seq
    marker = bySeq.get(leaf)
  }
  const path = []
  let seq = leaf
  while (seq && bySeq.has(seq)) {
    const row = bySeq.get(seq)
    path.push(row)
    seq = row.parent_seq
  }
  return path.reverse()
}

export const draftId = (content) => String(content || '').match(/^Draft (\S+?)[\s:]/m)?.[1] || null

export const mediaIds = (content) => [...String(content || '').matchAll(/^Media (\d+)/gm)].map((match) => match[1])

const answersOf = (content) =>
  String(content || '')
    .split('\n')
    .map((line) => line.split(' → '))
    .filter((parts) => parts.length === 2)
    .map(([question, answer]) => ({ question, answer }))

export function buildTurns(rows) {
  const turns = []
  let turn = null
  const start = (row) => {
    turn = { key: row.seq, seq: row.seq, parent: row.parent_seq ?? 0, user: null, steps: [], blocks: [], error: null, reason: null, waiting: false, start: row.ts, end: row.ts }
    turns.push(turn)
  }
  const block = (callId) => turn.blocks.find((item) => item.call?.id === callId)

  for (const row of rows) {
    if (row.subagent_id) continue
    if (row.type === 'user_message') {
      start(row)
      turn.user = parseUser(row)
      continue
    }
    if (!turn) start(row)
    if (row.ts && TIMED.includes(row.type)) turn.end = row.ts
    if (row.type === 'assistant_message') {
      for (const item of row.content || []) {
        if (item.type === 'text' && item.text.trim()) turn.blocks.push({ type: 'text', key: `${row.seq}-${turn.blocks.length}`, text: item.text.trim() })
        if (item.type === 'tool_call') {
          turn.steps.push({ id: item.id, name: toolName(item.name), args: item.arguments || {}, start: row.ts, end: null, done: false, failed: false, error: null })
        }
      }
      if (row.error_message) turn.error = row.error_message
    } else if (row.type === 'approval_required') {
      for (const call of row.calls || []) {
        const name = toolName(call.name)
        turn.blocks.push({ type: CARDS[name] || 'approval', key: call.id, call: { ...call, name }, answers: null, settled: false })
      }
    } else if (row.type === 'tool_result') {
      const name = toolName(row.name)
      const step = turn.steps.find((item) => item.id === row.tool_call_id)
      if (step) {
        Object.assign(step, { done: true, failed: !!row.is_error, end: row.ts })
        if (row.is_error) step.error = String(row.content || '').split('\n')[0]
      }
      const card = block(row.tool_call_id)
      if (card) {
        card.settled = true
        if (card.type === 'question' && !row.is_error) card.answers = answersOf(row.content)
        if (card.type === 'approval') card.denied = !!row.is_error
        if (card.type === 'schedule' && !row.is_error) card.answers = String(row.content || '')
      }
      const made = !row.is_error && MEDIA_TOOLS.includes(name) ? mediaIds(row.content) : []
      if (made.length) turn.blocks.push({ type: 'media', key: `media-${row.seq}`, ids: made })
      const post = !row.is_error && DRAFT_TOOLS.includes(name) ? draftId(row.content) : null
      if (post) {
        turn.blocks = turn.blocks.filter((item) => !(item.type === 'draft' && item.post === post))
        turn.blocks.push({ type: 'draft', key: `draft-${post}-${row.seq}`, post, version: row.seq })
      }
    } else if (row.type === 'run_error') {
      turn.error = row.message
    } else if (row.type === 'run_ended') {
      turn.reason = row.reason
      if (ENDINGS[row.reason] && !turn.error) turn.error = ENDINGS[row.reason]
    }
  }
  turns.forEach((item, index) => {
    const over = index < turns.length - 1 || (item.reason && item.reason !== 'paused')
    for (const card of item.blocks) {
      if (over && isCard(card) && !card.settled) Object.assign(card, { settled: true, stale: true })
    }
    item.waiting = item.blocks.some((card) => isCard(card) && !card.settled)
    item.drafts = [...new Set(item.blocks.filter((card) => card.type === 'draft').map((card) => card.post))]
  })
  return turns
}

export const isCard = (block) => ['question', 'approval', 'schedule'].includes(block.type)

export function duration(seconds) {
  if (seconds < 10) return `${Math.max(0.1, Math.round((seconds || 0) * 10) / 10)}s`
  const total = Math.round(seconds)
  if (total < 60) return `${total}s`
  return `${Math.floor(total / 60)}m ${total % 60}s`
}
