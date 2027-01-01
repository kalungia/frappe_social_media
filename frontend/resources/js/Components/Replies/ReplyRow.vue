<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import Avatar from '@/Components/DataDisplay/Avatar.vue'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import Input from '@/Components/Form/Input.vue'
import PaperAirplaneIcon from '@/Icons/PaperAirplaneMini.vue'
import SparklesIcon from '@/Icons/SparklesMini.vue'
import CheckIcon from '@/Icons/CheckMini.vue'
import ArrowPathIcon from '@/Icons/ArrowPathMini.vue'
import ExclamationCircleIcon from '@/Icons/ExclamationCircleMini.vue'
import StarIcon from '@/Icons/StarMini.vue'
import { relativeTime } from '@/Components/Replies/relativeTime'

const props = defineProps({
  reply: {
    type: Object,
    required: true
  },
  network: {
    type: String,
    required: true
  },
  drafting: {
    type: Object,
    required: true
  },
  now: {
    type: Number,
    required: true
  }
})

const emit = defineEmits(['posted', 'skipped', 'restored'])

const text = ref(props.reply.draft.text)
const editing = ref(false)
const dirty = ref(false)
const busy = ref('')
const error = ref(props.reply.error || '')
const lastAction = ref(props.reply.draft.status === 'Failed' ? 'redraft' : 'post')
const posted = ref(props.reply.posted)
const draftStatus = ref(props.reply.draft.status)
const suggestSkip = ref(props.reply.draft.suggest_skip)
const instruction = ref('')
const editor = ref(null)

watch(
  () => props.reply,
  reply => {
    if (!dirty.value && !editing.value) {
      text.value = reply.draft.text
    }
    draftStatus.value = reply.draft.status
    suggestSkip.value = reply.draft.suggest_skip
    posted.value = posted.value || reply.posted
    if (!busy.value) {
      error.value = reply.error || ''
    }
  }
)

const isOpen = computed(() => props.reply.status === 'To answer' && !posted.value)
const isDrafting = computed(() => draftStatus.value === 'Drafting')
const tooLong = computed(() => text.value.length > props.reply.max_length)
const starRating = computed(() => {
  const match = props.reply.text.match(/^(\d)-star rating/)
  return match ? Number(match[1]) : null
})

const startEditing = async () => {
  if (!isOpen.value) {
    return
  }
  editing.value = true
  suggestSkip.value = false
  await nextTick()
  editor.value?.focus()
  editor.value?.setSelectionRange(text.value.length, text.value.length)
}

const autosize = () => {
  if (editor.value) {
    editor.value.style.height = 'auto'
    editor.value.style.height = `${editor.value.scrollHeight}px`
  }
}

watch(editing, async value => {
  if (value) {
    await nextTick()
    autosize()
  }
})

const fail = (action, message) => {
  lastAction.value = action
  error.value = message || 'Something went wrong. Try again.'
}

const messageOf = e => {
  const data = e?.response?.data
  const errors = data?.errors ? Object.values(data.errors).flat() : []
  return errors[0] || data?.message || data?.exception || e?.message
}

const saveDraft = () => {
  editing.value = false
  if (!dirty.value) {
    return
  }
  axios
    .put(route('social.replies.save', { reply: props.reply.id }), { text: text.value })
    .then(() => (dirty.value = false))
    .catch(e => fail('save', messageOf(e)))
}

const post = () => {
  if (!text.value.trim() || tooLong.value || busy.value) {
    return
  }
  busy.value = 'post'
  error.value = ''
  axios
    .post(route('social.replies.post', { reply: props.reply.id }), { text: text.value.trim() })
    .then(response => {
      if (!response.data.ok) {
        fail('post', response.data.error)
        return
      }
      dirty.value = false
      editing.value = false
      posted.value = { text: text.value.trim(), at: new Date().toISOString() }
      emit('posted', props.reply)
    })
    .catch(e => fail('post', messageOf(e)))
    .finally(() => (busy.value = ''))
}

const skip = () => {
  busy.value = 'skip'
  axios
    .post(route('social.replies.skip', { reply: props.reply.id }))
    .then(() => emit('skipped', props.reply))
    .catch(e => fail('skip', messageOf(e)))
    .finally(() => (busy.value = ''))
}

const restore = () => {
  busy.value = 'restore'
  axios
    .post(route('social.replies.restore', { reply: props.reply.id }))
    .then(() => emit('restored', props.reply))
    .catch(e => fail('restore', messageOf(e)))
    .finally(() => (busy.value = ''))
}

const redraft = (change = '', close = null) => {
  busy.value = 'redraft'
  error.value = ''
  axios
    .post(route('social.replies.redraft', { reply: props.reply.id }), { instruction: change || instruction.value })
    .then(() => {
      draftStatus.value = 'Drafting'
      dirty.value = false
      instruction.value = ''
      close?.()
    })
    .catch(e => fail('redraft', messageOf(e)))
    .finally(() => (busy.value = ''))
}

const retry = () => ({ post, redraft, skip, restore, save: saveDraft })[lastAction.value]?.()

const QUICK_CHANGES = ['Friendlier', 'Shorter', 'More formal', 'Add a question']
</script>
<template>
  <div class="grid gap-s lg:grid-cols-2 lg:gap-base px-base py-base" data-reply-row>
    <div class="flex gap-s min-w-0">
      <Avatar :name="reply.author.name" :src="reply.author.avatar || ''" size="md" class="shrink-0" />
      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-baseline gap-x-xs text-sm">
          <span class="font-semibold text-fg-neutral-primary truncate">{{ reply.author.name }}</span>
          <span v-if="reply.author.handle && reply.author.handle !== reply.author.name" class="text-fg-neutral-secondary truncate">
            @{{ reply.author.handle }}
          </span>
          <span class="text-fg-neutral-secondary" :title="new Date(reply.commented_at).toLocaleString()">
            · {{ relativeTime(reply.commented_at, now) }}
          </span>
        </div>
        <div v-if="starRating" class="mt-xxs flex text-fg-warning" :aria-label="`${starRating} stars`">
          <StarIcon v-for="n in starRating" :key="n" class="size-4" />
        </div>
        <p v-if="reply.is_reply" class="mt-xxs text-xs text-fg-neutral-secondary">Replying to your answer</p>
        <p class="mt-xxs text-sm text-fg-neutral-primary whitespace-pre-line break-words">{{ reply.text }}</p>
      </div>
    </div>

    <div class="min-w-0">
      <div v-if="posted" class="rounded-default border border-border bg-container-success/40 p-s">
        <div class="flex items-center gap-xs text-xs font-semibold text-fg-success">
          <span class="inline-flex items-center gap-xxs rounded-full bg-container-success px-xs py-px">
            <CheckIcon class="size-3.5" />
            {{ reply.status === 'Answered' && !reply.posted?.at ? 'Answered' : 'Posted' }}
          </span>
          <span v-if="posted.at" class="font-normal text-fg-neutral-secondary">{{ relativeTime(posted.at, now) }}</span>
        </div>
        <p class="mt-xs text-sm text-fg-neutral-primary whitespace-pre-line break-words">{{ posted.text }}</p>
      </div>

      <div v-else-if="reply.status === 'Answered'" class="rounded-default border border-border p-s text-sm text-fg-neutral-secondary">
        Answered on {{ network }}.
      </div>

      <template v-else-if="reply.status === 'Skipped'">
        <div class="flex items-center justify-between gap-s rounded-default border border-dashed border-border p-s">
          <span class="text-sm text-fg-neutral-secondary">Skipped. No answer will be posted.</span>
          <SecondaryButton size="sm" :is-loading="busy === 'restore'" @click="restore">Move to To answer</SecondaryButton>
        </div>
      </template>

      <template v-else>
        <div
          v-if="isDrafting"
          class="rounded-default border border-border bg-container-neutral/60 p-s"
          aria-live="polite"
        >
          <div class="flex items-center gap-xs text-xs font-medium text-fg-accent">
            <SparklesIcon class="size-4 animate-pulse" />
            Drafting an answer…
          </div>
          <div class="mt-xs space-y-xs">
            <div class="h-3 w-11/12 rounded-full bg-container-neutral-strong animate-pulse" />
            <div class="h-3 w-2/3 rounded-full bg-container-neutral-strong animate-pulse" />
          </div>
        </div>

        <div
          v-else-if="suggestSkip && !editing"
          class="rounded-default border border-border bg-container-warning/50 p-s text-sm"
        >
          <p class="font-medium text-fg-warning">Suggest skipping{{ draftStatus && reply.draft.reason ? `: ${reply.draft.reason}` : '' }}</p>
          <p class="mt-xxs text-fg-neutral-secondary">This looks like spam or something that shouldn't get an answer.</p>
          <div class="mt-s flex flex-wrap gap-xs">
            <PrimaryButton size="sm" :is-loading="busy === 'skip'" @click="skip">Skip</PrimaryButton>
            <SecondaryButton size="sm" @click="startEditing">Answer anyway</SecondaryButton>
          </div>
        </div>

        <div v-else>
          <textarea
            v-if="editing"
            ref="editor"
            v-model="text"
            rows="2"
            aria-label="Your answer"
            class="w-full resize-none overflow-hidden rounded-default border border-border-focus bg-surface p-s text-sm shadow-input-focus outline-hidden"
            placeholder="Write your answer"
            @input="dirty = true; autosize()"
            @blur="saveDraft"
            @keydown.esc.prevent="saveDraft"
            @keydown.meta.enter.prevent="post"
            @keydown.ctrl.enter.prevent="post"
          />
          <button
            v-else-if="text"
            type="button"
            class="group w-full text-left rounded-default border border-border bg-container-neutral/50 p-s text-sm text-fg-neutral-primary whitespace-pre-line break-words hover:border-border-hover-neutral hover:bg-container-neutral transition-colors"
            title="Click to edit"
            @click="startEditing"
          >
            <span class="flex items-center gap-xxs text-xs font-medium text-fg-accent mb-xxs">
              <SparklesIcon class="size-3.5" />
              {{ dirty ? 'Your edit' : 'Drafted answer' }}
              <span class="ms-auto font-normal text-fg-neutral-secondary opacity-0 group-hover:opacity-100 transition-opacity">Click to edit</span>
            </span>
            {{ text }}
          </button>
          <div v-else class="rounded-default border border-dashed border-border p-s flex flex-wrap items-center gap-xs text-sm">
            <PrimaryButton v-if="drafting.enabled" size="sm" :is-loading="busy === 'redraft'" @click="redraft()">
              <template #icon><SparklesIcon /></template>
              Draft answer
            </PrimaryButton>
            <button type="button" class="text-fg-neutral-secondary hover:text-fg-neutral-primary underline decoration-dotted underline-offset-4" @click="startEditing">
              {{ drafting.enabled ? 'or write one' : 'Write an answer' }}
            </button>
          </div>

          <div v-if="text || editing" class="mt-xs flex flex-wrap items-center gap-xs">
            <PrimaryButton
              size="sm"
              :is-loading="busy === 'post'"
              :disabled="!text.trim() || tooLong"
              @mousedown.prevent
              @click="post"
            >
              <template #icon><PaperAirplaneIcon /></template>
              Post reply
            </PrimaryButton>
            <SecondaryButton size="sm" :is-loading="busy === 'skip'" @mousedown.prevent @click="skip">Skip</SecondaryButton>

            <Dropdown v-if="drafting.enabled" placement="bottom-start" width-classes="w-72" :closeable-on-content="false">
              <template #trigger>
                <PureButton size="sm" :is-loading="busy === 'redraft'" class="text-sm">
                  <template #icon><ArrowPathIcon /></template>
                  Redraft
                </PureButton>
              </template>
              <template #content="{ close }">
                <form class="p-s" @submit.prevent="redraft('', close)">
                  <p class="text-xs font-medium text-fg-neutral-secondary mb-xs">How should it change? (optional)</p>
                  <Input v-model="instruction" size="sm" placeholder="e.g. friendlier, mention the sale" maxlength="200" class="w-full" />
                  <div class="mt-xs flex flex-wrap gap-xxs">
                    <button
                      v-for="change in QUICK_CHANGES"
                      :key="change"
                      type="button"
                      class="rounded-full border border-border px-xs py-px text-xs hover:bg-container-neutral"
                      @click="redraft(change.toLowerCase(), close)"
                    >
                      {{ change }}
                    </button>
                  </div>
                  <PrimaryButton type="submit" size="sm" class="mt-s w-full justify-center">Redraft</PrimaryButton>
                </form>
              </template>
            </Dropdown>

            <span v-if="editing || tooLong" class="ms-auto text-xs" :class="tooLong ? 'text-fg-error' : 'text-fg-neutral-secondary'">
              {{ text.length }} / {{ reply.max_length }}
            </span>
          </div>
        </div>
      </template>

      <div v-if="error" class="mt-xs flex items-start gap-xs text-sm text-fg-error" role="alert">
        <ExclamationCircleIcon class="size-4 shrink-0 mt-0.5" />
        <span class="flex-1">{{ error }}</span>
        <button type="button" class="shrink-0 font-medium underline underline-offset-4" @click="retry">Retry</button>
      </div>
    </div>
  </div>
</template>
