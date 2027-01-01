<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import useFlowChat from '@/Composables/useFlowChat'
import useNotifications from '@/Composables/useNotifications'
import ChatMessage from '@/Components/AI/ChatMessage.vue'
import ChatComposer from '@/Components/AI/ChatComposer.vue'
import ChatList from '@/Components/AI/ChatList.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import { BRAND_TOOLS, DRAFT_TOOLS, draftId, isCard, toolName } from '@/Components/AI/chatTurns'
import SparklesIcon from '@/Icons/Sparkles.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'
import ArrowDownMini from '@/Icons/ChevronDownMini.vue'

const props = defineProps({
  session: {
    type: String,
    default: null
  },
  post: {
    type: String,
    default: null
  },
  accounts: {
    type: Array,
    default: () => []
  },
  drafts: {
    type: Array,
    default: null
  },
  placeholder: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['started', 'saved', 'select', 'status', 'select-draft', 'schedule', 'brand'])

const { notify } = useNotifications()

const isDraftSaved = (row) => row.type === 'tool_result' && !row.is_error && DRAFT_TOOLS.includes(toolName(row.name)) && !!draftId(row.content)

const chat = useFlowChat({
  onRow(row) {
    if (isDraftSaved(row)) emit('saved', toolName(row.name), row)
    if (row.type === 'tool_result' && !row.is_error && BRAND_TOOLS.includes(toolName(row.name))) emit('brand')
    if (row.type === 'run_ended') list.value?.refresh()
  }
})

const { state, turns, suggestions } = chat

const openChat = async (session) => {
  await chat.open(session)
  if (!props.post && state.rows.some(isDraftSaved)) emit('saved', 'create_draft')
}

watch(
  () => props.session,
  (session) => (session ? openChat(session) : chat.close()),
  { immediate: true }
)

const live = computed(() => (state.running ? state.preview : null))
const waiting = computed(() => turns.value.at(-1)?.waiting)
const busy = computed(() => state.running || state.sending || answering.value)

const starting = ref(false)

watch(
  () => ({ working: state.running || state.sending || starting.value || state.loading, waiting: !!waiting.value }),
  (status) => emit('status', status),
  { immediate: true, deep: true }
)

const start = (prompt, media) => {
  starting.value = true
  axios
    .post(route('social.ai.start'), { prompt, post: props.post, accounts: props.accounts, media })
    .then((response) => {
      emit('started', response.data.session)
    })
    .catch((error) => {
      notify('error', error.response?.data?.errors?.prompt?.[0] || error.response?.data?.message || 'The writer could not start.')
    })
    .finally(() => {
      starting.value = false
    })
}

const send = ({ text, media = [] }) => {
  stick.value = true
  if (!state.session) return start(text || 'Use these images.', media)
  chat.send(text, media, props.post)
}

const answering = ref(false)
const answers = ref({})
const answer = (callId, value) => {
  const pending = turns.value.at(-1)?.blocks.filter((block) => isCard(block) && !block.settled) || []
  answers.value = { ...answers.value, [callId]: value }
  if (pending.some((block) => !(block.call.id in answers.value))) return
  answering.value = true
  chat
    .answer(answers.value)
    .catch(() => {})
    .finally(() => {
      answers.value = {}
      answering.value = false
    })
}

const retry = () => chat.retry(props.post)

const starters = ref([])
onMounted(() => {
  axios.get(route('social.ai.starters')).then((response) => (starters.value = response.data.starters)).catch(() => {})
})

const composer = ref(null)

const scroller = ref(null)
const content = ref(null)
const stick = ref(true)
const NEAR_BOTTOM = 48
let lastTop = 0

const onScroll = () => {
  const el = scroller.value
  const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM
  if (nearBottom) stick.value = true
  else if (el.scrollTop < lastTop) stick.value = false
  lastTop = el.scrollTop
}

const toBottom = (smooth = false) =>
  nextTick(() => {
    if (scroller.value) scroller.value.scrollTo({ top: scroller.value.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  })

let observer = null
onMounted(() => {
  observer = new ResizeObserver(() => stick.value && toBottom())
  if (content.value) observer.observe(content.value)
})
onBeforeUnmount(() => observer?.disconnect())

const list = ref(null)

const newChat = () => emit('select', null)

const onDeleted = (deleted) => {
  if (deleted.id === state.session) emit('select', null)
}

const askUserPending = computed(() => turns.value.at(-1)?.blocks.some((block) => block.type === 'question' && !block.settled))
const placeholder = computed(() => {
  if (askUserPending.value) return 'Or answer in your own words'
  if (props.placeholder) return props.placeholder
  if (state.session) return 'Ask for changes'
  return props.post ? 'Say what to change' : 'What should the post say?'
})

const sendOrAnswer = (message) => {
  const question = turns.value.at(-1)?.blocks.find((block) => block.type === 'question' && !block.settled)
  if (question && message.text) {
    const count = question.call.args?.questions?.length || 1
    return answer(question.call.id, { answers: Array(count).fill(message.text) })
  }
  send(message)
}
</script>
<template>
  <div class="h-full min-h-0 flex flex-col">
    <slot v-if="$slots.header" name="header" />
    <div v-else class="shrink-0 flex items-center justify-between gap-xs pb-xs">
      <ChatList ref="list" :session="state.session" @select="emit('select', $event)" @deleted="onDeleted" />
      <div class="flex items-center gap-xxs shrink-0">
        <PureButton v-tooltip="'New chat'" aria-label="New chat" :disabled="!state.session" @click="newChat">
          <template #icon><PencilSquareMini /></template>
        </PureButton>
        <slot name="actions" />
      </div>
    </div>

    <div class="relative grow min-h-0 flex flex-col">
      <div ref="scroller" class="grow min-h-0 overflow-y-auto flex flex-col text-sm pr-xxs" aria-live="polite" @scroll.passive="onScroll">
        <div ref="content" class="grow flex flex-col gap-m">
          <div v-if="!state.session && !starting" class="m-auto max-w-sm text-center flex flex-col items-center gap-s text-fg-neutral-secondary">
            <span class="inline-flex size-10 items-center justify-center rounded-full bg-primary-50 text-primary-500">
              <SparklesIcon />
            </span>
            <div>
              <div class="font-medium text-fg-neutral-primary">{{ post ? 'Change this post with AI' : 'Write a post with AI' }}</div>
              <p>{{ post ? 'Say what to change, like “make it shorter” or “add a question at the end”.' : 'Say what the post is about. Add photos with + and the writer puts them on the draft.' }}</p>
            </div>
            <div v-if="starters.length && !post" class="flex flex-col items-stretch gap-xs w-full">
              <button
                v-for="starter in starters"
                :key="starter"
                type="button"
                class="rounded-default border border-border bg-surface px-s py-xs text-left text-fg-neutral-primary hover:border-border-hover-neutral hover:bg-container-neutral transition-colors"
                @click="composer.fill(starter)"
              >
                {{ starter }}
              </button>
            </div>
          </div>

          <div v-if="state.loading || (starting && !state.session)" class="m-auto flex items-center gap-xs text-fg-neutral-secondary">
            <span class="flex gap-1" aria-hidden="true">
              <span class="size-1.5 rounded-full bg-current animate-bounce" />
              <span class="size-1.5 rounded-full bg-current animate-bounce [animation-delay:150ms]" />
              <span class="size-1.5 rounded-full bg-current animate-bounce [animation-delay:300ms]" />
            </span>
            {{ starting ? 'Starting…' : 'Loading the chat…' }}
          </div>

          <template v-if="!state.loading">
            <ChatMessage
              v-for="(turn, index) in turns"
              :key="turn.key"
              :turn="turn"
              :live="index === turns.length - 1 ? live : null"
              :last="index === turns.length - 1"
              :busy="busy"
              :current-post="post"
              :chips="!!drafts"
              :drafts="drafts || []"
              @answer="answer"
              @retry="retry"
              @select-draft="emit('select-draft', $event)"
              @schedule="emit('schedule', $event)"
            />
          </template>

          <div v-if="state.notice && !state.error" class="text-xs text-fg-neutral-secondary">{{ state.notice }}</div>

          <div v-if="state.error" class="flex items-center gap-xs text-fg-error">
            <span>{{ state.error }}</span>
            <PureButton v-if="state.failed" link-style @click="chat.resend()">Try again</PureButton>
          </div>
        </div>
      </div>

      <button
        v-if="!stick && turns.length"
        type="button"
        aria-label="Go to the latest message"
        class="absolute bottom-s left-1/2 -translate-x-1/2 inline-flex size-8 items-center justify-center rounded-full border border-border bg-surface shadow-card text-fg-neutral-secondary hover:text-fg-neutral-primary"
        @click="stick = true; toBottom(true)"
      >
        <ArrowDownMini class="size-4" />
      </button>
    </div>

    <div class="shrink-0 pt-s flex flex-col gap-xs">
      <div v-if="suggestions.length && !busy && !waiting" class="flex flex-wrap gap-xs">
        <button
          v-for="reply in suggestions"
          :key="reply"
          type="button"
          class="rounded-full border border-border bg-surface px-s py-xxs text-xs hover:border-border-hover-neutral transition-colors"
          @click="send({ text: reply })"
        >
          {{ reply }}
        </button>
      </div>

      <ChatComposer
        ref="composer"
        :running="state.running && !waiting"
        :disabled="starting || state.loading || state.sending || answering"
        :placeholder="placeholder"
        @send="sendOrAnswer"
        @stop="chat.stop()"
      />
    </div>
  </div>
</template>
