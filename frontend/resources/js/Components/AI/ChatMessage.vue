<script setup>
import { computed } from 'vue'
import Clipboard from '@/Util/Clipboard'
import useChatMedia from '@/Composables/useChatMedia'
import useLightbox from '@/Composables/useLightbox'
import ChatSteps from '@/Components/AI/ChatSteps.vue'
import ChatMarkdown from '@/Components/AI/ChatMarkdown.vue'
import QuestionCard from '@/Components/AI/QuestionCard.vue'
import ApprovalCard from '@/Components/AI/ApprovalCard.vue'
import DraftCard from '@/Components/AI/DraftCard.vue'
import ChatImages from '@/Components/AI/ChatImages.vue'
import DraftChips from '@/Components/AI/DraftChips.vue'
import ScheduleCard from '@/Components/AI/ScheduleCard.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import ClipboardMini from '@/Icons/ClipboardMini.vue'
import ArrowPathMini from '@/Icons/ArrowPathMini.vue'

const props = defineProps({
  turn: {
    required: true,
    type: Object
  },
  live: {
    type: Object,
    default: null
  },
  last: {
    type: Boolean,
    default: false
  },
  busy: {
    type: Boolean,
    default: false
  },
  currentPost: {
    type: String,
    default: null
  },
  chips: {
    type: Boolean,
    default: false
  },
  drafts: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['answer', 'retry', 'select-draft', 'schedule'])

const draftBlocks = computed(() => props.turn.blocks.filter((block) => block.type === 'draft'))

const { itemsFor, load } = useChatMedia()
const { open } = useLightbox()

const userMedia = computed(() => {
  const ids = props.turn.user?.media || []
  if (ids.length) load(ids)
  return itemsFor(ids)
})

const texts = computed(() => props.turn.blocks.filter((block) => block.type === 'text').map((block) => block.text))

const time = (ts) => (ts ? new Date(ts * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '')

const copy = () => Clipboard.setSuccessMessage('Copied').setErrorMessage('Could not copy').copy(texts.value.join('\n\n'))

const showSteps = computed(() => props.turn.steps.length || props.live)
</script>
<template>
  <div class="flex flex-col gap-s">
    <div v-if="turn.user" class="group self-end max-w-[85%] flex flex-col items-end gap-xxs">
      <div v-if="userMedia.length" class="flex flex-wrap justify-end gap-xxs">
        <button
          v-for="(item, index) in userMedia"
          :key="item.id"
          type="button"
          class="size-16 cursor-zoom-in"
          :aria-label="`View ${item.name}`"
          @click="open(userMedia, index)"
        >
          <img :src="item.thumb_url || item.url" :alt="item.name" class="size-full rounded-default object-cover bg-container-neutral ring-1 ring-inset ring-border" />
        </button>
      </div>
      <div v-if="turn.user.text" class="rounded-[1.25rem] bg-container-neutral px-base py-xs leading-relaxed whitespace-pre-wrap break-words">{{ turn.user.text }}</div>
      <time class="text-xs text-fg-neutral-secondary opacity-0 group-hover:opacity-100 transition-opacity">{{ time(turn.user.ts) }}</time>
    </div>

    <ChatSteps v-if="showSteps" :steps="turn.steps" :start="turn.start" :end="turn.end" :live="live" :waiting="turn.waiting" />

    <template v-for="block in turn.blocks" :key="block.key">
      <ChatMarkdown v-if="block.type === 'text'" :text="block.text" class="leading-relaxed" />

      <div v-else-if="block.stale" class="self-end text-xs text-fg-neutral-secondary">No longer waiting for an answer.</div>

      <template v-else-if="block.type === 'question'">
        <div v-if="block.answers" class="self-end max-w-[85%] rounded-default bg-container-neutral px-s py-xs flex flex-col gap-xxs">
          <div v-for="(item, index) in block.answers" :key="index">
            <span class="text-fg-neutral-secondary">{{ item.question }}</span>
            <div class="font-medium">{{ item.answer }}</div>
          </div>
        </div>
        <div v-else-if="block.settled" class="self-end text-xs text-fg-neutral-secondary">You skipped the questions.</div>
        <QuestionCard
          v-else
          :questions="block.call.args?.questions || []"
          :disabled="busy || !last"
          @answer="emit('answer', block.call.id, { answers: $event })"
        />
      </template>

      <template v-else-if="block.type === 'approval'">
        <div v-if="block.settled" class="text-xs text-fg-neutral-secondary">{{ block.denied ? 'You said no.' : 'You said yes.' }}</div>
        <ApprovalCard v-else :call="block.call" :disabled="busy || !last" @answer="emit('answer', block.call.id, { approve: $event })" />
      </template>

      <template v-else-if="block.type === 'schedule'">
        <div v-if="block.settled" class="self-end max-w-[85%] rounded-[1.25rem] bg-container-neutral px-base py-xs">
          {{ block.answers?.startsWith('Not now') ? 'Not now' : block.answers?.includes('picking') ? 'I’ll pick a time' : 'Schedule it' }}
        </div>
        <ScheduleCard
          v-else
          :call="block.call"
          :disabled="busy || !last"
          @answer="emit('answer', block.call.id, $event)"
          @schedule="emit('schedule', $event)"
        />
      </template>

      <ChatImages v-else-if="block.type === 'media'" :ids="block.ids" />

      <DraftCard v-else-if="block.type === 'draft' && !chips" :post="block.post" :version="block.version" :current="currentPost" />
    </template>

    <DraftChips
      v-if="chips && draftBlocks.length && !live"
      :items="draftBlocks"
      :drafts="drafts"
      :selected="currentPost"
      @select="emit('select-draft', $event)"
    />

    <div v-if="live?.text" class="relative">
      <ChatMarkdown :text="live.text" />
      <span class="inline-block w-1.5 h-4 align-middle bg-fg-neutral-secondary animate-pulse" aria-hidden="true" />
    </div>

    <div v-if="turn.error && !live" class="flex items-center gap-xs text-fg-error">
      <span>{{ turn.error }}</span>
      <PureButton v-if="last && !busy" link-style @click="emit('retry')">Try again</PureButton>
    </div>

    <div v-if="!live && !turn.waiting && (texts.length || last)" class="flex items-center gap-xxs text-fg-neutral-secondary -mt-xxs">
      <PureButton v-if="texts.length" v-tooltip="'Copy'" aria-label="Copy reply" @click="copy">
        <template #icon><ClipboardMini class="size-4" /></template>
      </PureButton>
      <PureButton v-if="last && !busy && turn.user && !turn.error" v-tooltip="'Ask again'" aria-label="Ask again" @click="emit('retry')">
        <template #icon><ArrowPathMini class="size-4" /></template>
      </PureButton>
      <time class="text-xs">{{ time(turn.end) }}</time>
    </div>
  </div>
</template>
