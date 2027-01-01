<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { duration, stepLabel } from '@/Components/AI/chatTurns'
import ChevronDownMini from '@/Icons/ChevronDownMini.vue'
import CheckMini from '@/Icons/CheckMini.vue'
import XMarkMini from '@/Icons/XMarkMini.vue'
import CircleLoading from '@/Icons/CircleLoading.vue'

const props = defineProps({
  steps: {
    type: Array,
    required: true
  },
  start: {
    type: Number,
    default: null
  },
  end: {
    type: Number,
    default: null
  },
  waiting: {
    type: Boolean,
    default: false
  },
  live: {
    type: Object,
    default: null
  }
})

const open = ref(false)

const now = ref(Date.now() / 1000)
let timer = null
watch(
  () => !!props.live,
  (live) => {
    clearInterval(timer)
    if (live) timer = setInterval(() => (now.value = Date.now() / 1000), 1000)
  },
  { immediate: true }
)
onBeforeUnmount(() => clearInterval(timer))

const count = computed(() => `${props.steps.length} ${props.steps.length === 1 ? 'step' : 'steps'}`)

const current = computed(() => {
  if (!props.live) return ''
  const running = [...props.steps].reverse().find((step) => !step.done)
  if (running) return stepLabel(running.name, running.args, true)
  if (props.live.tool) return stepLabel(props.live.tool, {}, true)
  if (props.live.text) return 'Writing'
  return 'Thinking'
})

const summary = computed(() => {
  if (props.live) return 'Getting to work…'
  if (props.waiting) return `Waiting for your answer · ${count.value}`
  return `Worked for ${duration((props.end || 0) - (props.start || 0))} · ${count.value}`
})

const stepTime = (step) => {
  if (step.done) return duration((step.end || step.start) - step.start)
  return props.live ? duration(now.value - step.start) : ''
}

const failures = computed(() => props.steps.filter((step) => step.failed).length)
</script>
<template>
  <div class="text-xs text-fg-neutral-secondary">
    <button
      type="button"
      class="inline-flex max-w-full items-center gap-xxs rounded-default py-xxs hover:text-fg-neutral-primary transition-colors"
      :aria-expanded="open"
      @click="open = !open"
    >
      <span v-if="live" class="inline-flex size-3.5 shrink-0 animate-spin text-primary-500 [&>svg]:size-full"><CircleLoading /></span>
      <span class="shrink-0 font-medium" :class="{ 'text-fg-neutral-primary': live }">{{ summary }}</span>
      <span v-if="live" class="truncate">{{ current }}…</span>
      <span v-else-if="failures" class="shrink-0 text-fg-error">· {{ failures }} failed</span>
      <ChevronDownMini v-if="steps.length" :class="{ 'rotate-180': open }" class="size-4 shrink-0 transition-transform" />
    </button>

    <ol v-if="open && steps.length" class="mt-xxs ml-1.5 pl-s border-l border-border flex flex-col gap-xxs">
      <li v-for="step in steps" :key="step.id" class="flex flex-col">
        <div class="flex items-center gap-xxs">
          <XMarkMini v-if="step.failed" class="size-4 shrink-0 text-fg-error" />
          <CheckMini v-else-if="step.done" class="size-4 shrink-0 text-fg-success" />
          <span v-else class="inline-flex size-3.5 m-px shrink-0 animate-spin [&>svg]:size-full"><CircleLoading /></span>
          <span class="grow min-w-0 truncate" :class="{ 'text-fg-neutral-primary': !step.done }">
            {{ stepLabel(step.name, step.args, !step.done) }}
          </span>
          <span class="shrink-0 tabular-nums">{{ stepTime(step) }}</span>
        </div>
        <div v-if="step.error" class="ml-5 text-fg-error break-words">{{ step.error }}</div>
      </li>
    </ol>
  </div>
</template>
