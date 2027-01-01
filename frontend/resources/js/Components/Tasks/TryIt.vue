<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import Panel from '@/Components/Surface/Panel.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import Textarea from '@/Components/Form/Textarea.vue'
import SearchPicker from '@/Components/Tasks/SearchPicker.vue'
import { article } from '@/Composables/useTaskSummary'
import PlayIcon from '@/Icons/PlayMini.vue'
import SparklesIcon from '@/Icons/SparklesMini.vue'

const props = defineProps({
  task: {
    type: Object,
    required: true
  },
  aiEnabled: {
    type: Boolean,
    default: false
  }
})

const usesRecords = computed(
  () => props.task.ref_doctype && (props.task.trigger_type === 'Record event' || (props.task.trigger_type === 'Schedule' && props.task.pick_records))
)

const record = ref(null)
const recordLabel = ref('')
const body = ref('{\n  "title": "Blue mug",\n  "price": "12.00"\n}')

const loadRecords = query =>
  axios
    .get(route('social.tasks.records', { doctype: props.task.ref_doctype }), { params: { q: query } })
    .then(response => response.data.map(row => ({ value: row.name, label: row.title, hint: row.title !== row.name ? row.name : '' })))

const running = ref(false)
const result = ref(null)
const error = ref('')
let poll = null

const stop = () => {
  clearTimeout(poll)
  poll = null
}

onBeforeUnmount(stop)

const waitFor = (token, started = Date.now()) => {
  poll = setTimeout(async () => {
    try {
      const response = await axios.get(route('social.tasks.preview', { token }))
      const state = response.data

      if (state.status === 'done') {
        result.value = { ...result.value, draft: state.draft, ai_calls: state.ai_calls, tokens: state.tokens, pending: null }
        running.value = false
        return
      }

      if (state.status === 'failed' || state.status === 'missing') {
        error.value = state.error || 'The AI did not answer. Try again.'
        result.value = { ...result.value, pending: null }
        running.value = false
        return
      }
    } catch {
    }

    if (Date.now() - started > 120000) {
      error.value = 'The AI is taking too long. Try again in a moment.'
      running.value = false
      return
    }

    waitFor(token, started)
  }, 1500)
}

const run = async () => {
  stop()
  running.value = true
  error.value = ''
  result.value = null

  try {
    const sample = usesRecords.value ? { record: record.value } : props.task.trigger_type === 'Webhook' ? { body: body.value } : {}
    const response = await axios.post(route('social.tasks.try'), { task: props.task, sample })
    result.value = response.data

    if (response.data.pending) {
      waitFor(response.data.pending)
      return
    }
  } catch (e) {
    const errors = e.response?.data?.errors || {}
    error.value = Object.values(errors).flat()[0] || e.response?.data?.message || 'The preview could not be made.'
  }

  running.value = false
}

const sampleHint = computed(() => {
  if (props.task.trigger_type === 'Record event' && !props.task.ref_doctype) {
    return 'Pick a DocType first, then try it on one of its records.'
  }

  if (usesRecords.value) {
    return `${article(props.task.ref_doctype) === 'an' ? 'An' : 'A'} ${props.task.ref_doctype} to try it on. Leave empty for the latest one.`
  }

  if (props.task.trigger_type === 'Feed') {
    return 'Reads the feed now and writes from its newest item.'
  }

  if (props.task.trigger_type === 'Webhook') {
    return 'A sample JSON body, as the other system would send it.'
  }

  return 'Writes from the task’s instructions alone.'
})

const canRun = computed(() => {
  if (props.task.trigger_type === 'Feed') {
    return !!props.task.feed_url
  }

  if (props.task.trigger_type === 'Record event') {
    return !!props.task.ref_doctype
  }

  return true
})
</script>
<template>
  <Panel>
    <template #title>Try it</template>
    <template #description>{{ sampleHint }}</template>

    <div class="flex flex-col gap-s">
      <SearchPicker
        v-if="usesRecords"
        v-model="record"
        :selected-label="recordLabel"
        :load="loadRecords"
        :placeholder="`Search ${task.ref_doctype}`"
        input-label="Sample record"
        @pick="item => (recordLabel = item.label)"
      />
      <Textarea v-else-if="task.trigger_type === 'Webhook'" v-model="body" rows="4" class="font-mono text-xs" aria-label="Sample body" />

      <div>
        <PrimaryButton :disabled="running || !canRun" :is-loading="running" data-try-it @click="run">
          <template #icon>
            <PlayIcon />
          </template>
          {{ running ? (result?.pending ? 'Writing…' : 'Trying…') : 'Try it' }}
        </PrimaryButton>
      </div>

      <p v-if="error" class="text-sm text-fg-error" data-try-error>{{ error }}</p>

      <div v-if="result" class="flex flex-col gap-s" data-try-result>
        <div v-if="result.sample" class="text-sm text-fg-neutral-secondary">
          Sample: <span class="font-medium text-fg-neutral-primary">{{ result.sample.title }}</span>
          <template v-if="result.feed_count"> · newest of {{ result.feed_count }} items</template>
        </div>

        <Badge v-if="result.condition === true" variant="success" size="sm" class="self-start">The conditions hold for this sample</Badge>
        <Badge v-else-if="result.condition === false" variant="warning" size="sm" class="self-start">
          The conditions don’t hold for this sample: it would be skipped
        </Badge>

        <div class="rounded-default border border-border bg-container-neutral/40 p-s">
          <div class="mb-xs flex items-center gap-xs text-xs font-medium uppercase tracking-wide text-fg-neutral-secondary">
            <SparklesIcon v-if="result.via === 'ai'" class="size-4!" />
            {{ result.via === 'ai' ? 'Written by AI' : 'From your template' }}
          </div>
          <p v-if="result.pending" class="text-sm text-fg-neutral-secondary">The AI is writing…</p>
          <p v-else-if="result.draft" class="whitespace-pre-wrap text-sm" data-try-text>{{ result.draft.text || '(empty)' }}</p>
          <div v-for="version in result.draft?.versions || []" :key="version.account_id" class="mt-xs border-t border-border pt-xs text-sm">
            <span class="text-xs text-fg-neutral-secondary">Account {{ version.account_id }}:</span>
            <p class="whitespace-pre-wrap">{{ version.text }}</p>
          </div>
          <p v-if="result.ai_off && !aiEnabled" class="mt-xs text-xs text-fg-neutral-secondary">
            AI is off on this site, so the task uses its template.
          </p>
        </div>

        <p v-if="result.post_time" class="text-sm">Would be scheduled for <span class="font-medium">{{ result.post_time }}</span>.</p>
        <p v-else-if="task.output_mode === 'Schedule'" class="text-sm text-fg-warning">
          No time could be worked out for this sample, so it would stay a draft.
        </p>

        <div>
          <div class="mb-xxs text-xs font-medium uppercase tracking-wide text-fg-neutral-secondary">
            {{ result.via === 'ai' ? 'Sent to the AI' : 'Fields used' }}
          </div>
          <dl v-if="result.facts.length" class="rounded-default border border-border divide-y divide-border-light-neutral text-sm" data-try-facts>
            <div v-for="fact in result.facts" :key="fact.label" class="flex gap-s px-s py-xs">
              <dt class="w-32 shrink-0 text-fg-neutral-secondary">{{ fact.label }}</dt>
              <dd class="min-w-0 break-words">{{ fact.value }}</dd>
            </div>
          </dl>
          <p v-else class="text-sm text-fg-neutral-secondary">No fields: it writes from the instructions alone.</p>
          <p v-if="result.tokens" class="mt-xxs text-xs text-fg-neutral-secondary">
            {{ result.ai_calls }} AI call{{ result.ai_calls === 1 ? '' : 's' }}, {{ result.tokens.toLocaleString() }} tokens
          </p>
        </div>

        <div v-if="result.images.length" class="flex flex-wrap gap-xs">
          <img v-for="url in result.images" :key="url" :src="url" alt="" class="size-16 rounded-default object-cover border border-border" />
        </div>
      </div>
    </div>
  </Panel>
</template>
