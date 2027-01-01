<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Head, Link, router, usePage } from '@inertiajs/vue3'
import { initSocket } from '../../../src/socket'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Panel from '@/Components/Surface/Panel.vue'
import AiSetupHint from '@/Components/AI/AiSetupHint.vue'
import SourceSection from '@/Components/Ideas/SourceSection.vue'
import IdeaRow from '@/Components/Ideas/IdeaRow.vue'
import ArrowPathIcon from '@/Icons/ArrowPathMini.vue'
import useNotifications from '@/Composables/useNotifications'

const props = defineProps({
  sections: { type: Array, required: true },
  own: { type: Array, default: () => [] },
  updated_at: { type: String, default: null },
  updating: { type: Boolean, default: false },
  networks: { type: Array, default: () => [] }
})

const page = usePage()
const { notify } = useNotifications()
const ai = computed(() => page.props.ai?.enabled)

const busy = ref(props.updating)
watch(() => props.updating, (value) => (busy.value = value))
const working = ref(null)

const ago = (iso) => {
  if (!iso) return ''
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (seconds < 60) return 'just now'
  const units = [
    ['day', 86400],
    ['hour', 3600],
    ['minute', 60]
  ]
  const [unit, size] = units.find(([, s]) => seconds >= s)
  return new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' }).format(-Math.floor(seconds / size), unit)
}

const reload = () => router.reload({ only: ['sections', 'own', 'updated_at', 'updating', 'networks'] })

const update = () => {
  lastError = ''
  busy.value = true
  axios.post(route('social.ideas.update')).catch((error) => {
    busy.value = false
    notify('error', error.response?.data?.message || 'Ideas could not be updated.')
  })
}

const draft = (idea, provider = null) => {
  working.value = idea.id
  axios
    .post(route('social.ideas.draft', { idea: idea.id }), { provider })
    .then(({ data }) => {
      if (data.session) router.visit(route('social.chats.show', { session: data.session }))
      else router.visit(route('social.posts.create', { body: data.body }))
    })
    .catch((error) => {
      working.value = null
      notify('error', error.response?.data?.message || 'The draft could not start.')
    })
}

const setStatus = (idea, status) => {
  working.value = idea.id
  axios
    .put(route('social.ideas.status', { idea: idea.id }), { status })
    .then(() => {
      if (status === 'Dismissed') notify('success', 'Idea dismissed')
      reload()
    })
    .finally(() => (working.value = null))
}

const add = (payload) => {
  axios
    .post(route('social.ideas.store'), payload)
    .then(reload)
    .catch((error) => notify('error', error.response?.data?.errors?.hook || 'The idea could not be added.'))
}

const ownIdea = ref('')
const addOwn = () => {
  const hook = ownIdea.value.trim()
  if (!hook) return
  add({ hook })
  ownIdea.value = ''
}

let lastError = ''
const onUpdated = (message) => {
  busy.value = false
  if (message?.error && message.error !== lastError) notify('error', message.error)
  lastError = message?.error || ''
  if (!message?.error) reload()
}

let socket = null
onMounted(() => {
  socket = initSocket()
  socket?.on('social_media_ideas_updated', onUpdated)
})
onBeforeUnmount(() => socket?.off('social_media_ideas_updated', onUpdated))
</script>
<template>
  <Head title="Ideas" />

  <div class="w-full mx-auto">
    <PageHeader title="Ideas">
      <div v-if="ai" class="flex items-center gap-s">
        <span v-if="updated_at && !busy" class="hidden sm:inline text-sm text-fg-neutral-secondary">Updated {{ ago(updated_at) }}</span>
        <button
          type="button"
          :disabled="busy"
          class="inline-flex h-8 items-center gap-xs rounded-default px-s text-sm text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary disabled:cursor-default disabled:hover:bg-transparent"
          @click="update"
        >
          <ArrowPathIcon class="size-4" :class="{ 'animate-spin': busy }" />
          {{ busy ? 'Thinking…' : 'Update' }}
        </button>
      </div>
    </PageHeader>

    <div class="w-full max-w-5xl mx-auto row-px row-py flex flex-col gap-base">
      <AiSetupHint v-if="!ai" :ai="$page.props.ai" />

      <p class="text-fg-neutral-secondary">
        Ideas grow from what you already have: what your business does, the posts that did well, and the rules you keep.
      </p>

      <SourceSection
        v-for="section in sections"
        :key="section.key"
        :section="section"
        :networks="networks"
        :updating="busy"
        :ai-enabled="ai"
        :busy="working"
        @draft="draft"
        @status="setStatus"
        @add="add"
      />

      <Panel v-if="!sections.length">
        <div class="text-sm text-fg-neutral-secondary">
          Tell us what your business does in the Brand kit and ideas will grow from it.
        </div>
      </Panel>

      <Panel>
        <template #title>I have my own idea</template>
        <div v-if="own.length" class="mb-s divide-y divide-border-light-neutral">
          <IdeaRow
            v-for="idea in own"
            :key="idea.id"
            :idea="idea"
            :networks="networks"
            :busy="working === idea.id"
            @draft="(provider) => draft(idea, provider)"
            @status="(status) => setStatus(idea, status)"
          />
        </div>
        <form class="flex gap-xs" @submit.prevent="addOwn">
          <input
            v-model="ownIdea"
            type="text"
            maxlength="500"
            placeholder="What do you want to post about?"
            aria-label="Your own idea"
            class="h-10 min-w-0 grow rounded-default border border-border bg-surface px-s text-sm focus:border-primary-500 focus:outline-hidden"
          />
          <button type="submit" :disabled="!ownIdea.trim()" class="h-10 rounded-default bg-primary-500 px-base text-sm font-medium text-white disabled:opacity-50">
            Add
          </button>
        </form>
      </Panel>

      <div class="text-right">
        <Link :href="route('social.brandKit.index', { tab: 'voice' })" class="text-sm font-medium text-primary-500 hover:underline">
          Update brand kit →
        </Link>
      </div>
    </div>
  </div>
</template>
