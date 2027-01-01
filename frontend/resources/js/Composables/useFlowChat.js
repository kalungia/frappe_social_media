import { computed, onBeforeUnmount, reactive } from 'vue'
import { call } from 'frappe-ui'
import { initSocket } from '../../../src/socket'
import { activePath, buildTurns } from '@/Components/AI/chatTurns'

const API = 'frappe.flow.api'
const SUBSCRIBE_TIMEOUT = 15000

export default function useFlowChat({ onRow = () => {} } = {}) {
  const state = reactive({
    session: null,
    rows: [],
    preview: { text: '', tool: null, toolId: null, since: null },
    running: false,
    loading: false,
    sending: false,
    error: null,
    notice: null,
    failed: null
  })

  let cursor = 0
  let socket = null
  let live = false
  let catchingUp = null

  const listeners = {
    'flow:event': (event) => {
      if (event?.session_id === state.session) apply(event)
    },
    'flow:resync': (notice) => {
      if (notice?.session === state.session) catchUp()
    },
    'flow:resubscribe': (notice) => {
      if (notice?.session === state.session) subscribe().then(catchUp)
    },
    connect: () => {
      if (state.session) subscribe().then(catchUp)
    }
  }

  const subscribe = () =>
    new Promise((resolve) => {
      const timer = setTimeout(() => resolve(false), SUBSCRIBE_TIMEOUT)
      socket.emit('flow:subscribe', state.session, (ack) => {
        clearTimeout(timer)
        resolve(ack?.subscribed === true)
      })
    })

  const open = async (session) => {
    if (state.session === session) return
    close()
    Object.assign(state, { session, rows: [], running: false, error: null, notice: null, failed: null, loading: true })
    resetPreview()
    cursor = 0
    live = false
    socket = initSocket()
    if (socket) {
      for (const [name, listener] of Object.entries(listeners)) socket.on(name, listener)
      await subscribe()
    }
    await catchUp()
    state.loading = false
    live = true
  }

  const close = () => {
    if (socket && state.session) {
      for (const [name, listener] of Object.entries(listeners)) socket.off(name, listener)
      socket.emit('flow:unsubscribe', state.session)
    }
    Object.assign(state, { session: null, rows: [], running: false, error: null, notice: null, failed: null })
    resetPreview()
  }

  const catchUp = () => {
    if (catchingUp) return catchingUp
    const session = state.session
    catchingUp = call(`${API}.entries`, { session, since: cursor, path: 'all' })
      .then((data) => {
        if (session !== state.session) return
        const rows = (data.entries || [])
          .filter((row) => typeof row.seq === 'number' && row.seq > cursor)
          .sort((a, b) => a.seq - b.seq)
        rows.forEach(keep)
        resetPreview()
        for (const event of data.preview || []) apply(event)
      })
      .catch((error) => {
        state.error = message(error, 'The conversation could not be loaded.')
      })
      .finally(() => {
        catchingUp = null
      })
    return catchingUp
  }

  const apply = (event) => {
    if (typeof event.seq === 'number') {
      if (event.seq <= cursor) return
      if (event.seq > cursor + 1) {
        catchUp()
        return
      }
      keep(event)
      return
    }
    if (event.subagent_id) return
    if (event.type === 'preview_replay_started') resetPreview()
    else if (event.type === 'text_delta') state.preview.text += event.text || ''
    else if (event.type === 'tool_call_started') Object.assign(state.preview, { tool: event.name, toolId: event.id, since: Date.now() / 1000 })
  }

  const keep = (row) => {
    cursor = row.seq
    state.rows.push(row)
    if (row.subagent_id) return
    if (row.type === 'run_started') state.running = true
    if (row.type === 'assistant_message') resetPreview()
    if (row.type === 'run_ended') {
      state.running = false
      resetPreview()
      if (live) call(`${API}.sync_session`, { session: state.session }).catch(() => {})
    }
    if (live) onRow(row)
  }

  const resetPreview = () => {
    Object.assign(state.preview, { text: '', tool: null, toolId: null, since: null })
  }

  const rows = computed(() => activePath(state.rows))
  const turns = computed(() => buildTurns(rows.value))

  const send = async (text, media = [], post = null, accounts = []) => {
    state.error = null
    state.notice = null
    state.failed = null
    state.sending = true
    try {
      const response = await axios.post(route('social.ai.send', { session: state.session }), { message: text, media, post, accounts })
      state.notice = response.data?.notice || null
      state.running = true
    } catch (error) {
      state.failed = { text, media, post, accounts }
      state.error = plainError(error, 'message', 'The message could not be sent.')
      catchUp()
    } finally {
      state.sending = false
    }
  }

  const resend = () => {
    const failed = state.failed
    if (!failed) return
    if (failed.retry) return retry(failed.post)
    return send(failed.text, failed.media, failed.post, failed.accounts)
  }

  const retry = async (post = null) => {
    const last = [...turns.value].reverse().find((turn) => turn.user)
    if (!last || state.running) return
    state.error = null
    state.notice = null
    try {
      await axios.post(route('social.ai.rewind', { session: state.session }), { target_seq: last.parent })
    } catch (error) {
      state.failed = { retry: true, post }
      state.error = plainError(error, 'message', 'The last message could not be sent again.')
      return
    }
    await send(last.user.text, last.user.media, post || last.user.draft, last.user.accounts)
  }

  const answer = async (answers) => {
    state.error = null
    state.notice = null
    try {
      await axios.post(route('social.ai.answer', { session: state.session }), { answers })
      state.running = true
    } catch (error) {
      state.error = plainError(error, 'answers', 'The answer could not be sent.')
      catchUp()
      throw error
    }
  }

  const stop = () => call(`${API}.abort`, { session: state.session }).catch(() => {})

  const suggestions = computed(() => {
    for (let i = rows.value.length - 1; i >= 0; i--) {
      const row = rows.value[i]
      if (row.type === 'replies_suggested') return row.replies || []
      if (row.type === 'user_message') return []
    }
    return []
  })

  onBeforeUnmount(close)

  return { state, rows, turns, suggestions, open, close, send, resend, retry, answer, stop }
}

function message(error, fallback) {
  const messages = error?.messages || error?.data?._server_messages
  const text = Array.isArray(messages) && messages.length ? String(messages[0]).replace(/<[^>]*>/g, '') : error?.message
  return friendly(text, fallback)
}

function plainError(error, field, fallback) {
  const data = error?.response?.data
  return friendly(data?.errors?.[field]?.[0] || data?.message, fallback)
}

const RAW = /flow server|traceback|exception|error \d{3}|^\s*\{/i

function friendly(text, fallback) {
  if (!text || RAW.test(String(text))) return fallback
  return String(text)
}
