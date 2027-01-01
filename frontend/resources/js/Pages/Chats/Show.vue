<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { Head, router } from '@inertiajs/vue3'
import { useRailWhileMounted } from '@/Composables/useSidebarRail'
import useChatActivity from '@/Composables/useChatActivity'
import ChatPanel from '@/Components/AI/ChatPanel.vue'
import DraftWorkspace from '@/Components/AI/DraftWorkspace.vue'
import { draftId } from '@/Components/AI/chatTurns'

const props = defineProps({
  session: {
    type: String,
    required: true
  },
  title: {
    type: String,
    default: 'New chat'
  },
  drafts: {
    type: Array,
    default: () => []
  },
  post: {
    type: String,
    default: null
  }
})

useRailWhileMounted()

const drafts = ref([...props.drafts])
const selected = ref(props.post && props.drafts.includes(props.post) ? props.post : props.drafts.at(-1) || null)
const version = ref(0)
const chatOpen = ref(true)
const status = ref({ working: false, waiting: false })
const workspace = ref(null)

watch(
  () => props.session,
  () => {
    drafts.value = [...props.drafts]
    selected.value = props.drafts.at(-1) || null
  }
)

const refresh = (select = null) =>
  axios.get(route('social.ai.drafts', { session: props.session })).then((response) => {
    drafts.value = response.data.drafts
    if (select && drafts.value.includes(select)) selected.value = select
    else if (!drafts.value.includes(selected.value)) selected.value = drafts.value.at(-1) || null
    version.value++
  })

const onSaved = (tool, row) => refresh(draftId(row?.content))

const onChanged = (post) => refresh(post)

const onSchedule = async ({ post, date, time }) => {
  if (post && drafts.value.includes(post)) selected.value = post
  await nextTick()
  workspace.value?.schedule(date ? { date, time } : null)
}

const onSelectChat = (session) => router.visit(session ? route('social.chats.show', { session }) : route('social.chats.index'))

const { working: activity } = useChatActivity()
watch(
  () => status.value.working,
  (working, was) => {
    activity[props.session] = working
    if (was && !working) router.reload({ only: ['title', 'ai'], preserveScroll: true, preserveState: true })
  }
)

const writing = computed(() => status.value.working && !drafts.value.length)
</script>
<template>
  <Head :title="title" />

  <div class="grow min-h-0 flex">
    <section
      v-show="chatOpen"
      class="w-full lg:w-[420px] xl:w-[460px] shrink-0 min-h-0 flex flex-col border-e border-border bg-surface px-base pb-base"
      aria-label="Chat"
    >
      <ChatPanel
        :session="session"
        :post="selected"
        :drafts="drafts"
        placeholder="Reply…"
        @saved="onSaved"
        @select="onSelectChat"
        @select-draft="selected = $event"
        @schedule="onSchedule"
        @status="status = $event"
      >
        <template #header>
          <div class="shrink-0 h-nav flex items-center justify-between gap-s">
            <h1 class="min-w-0 truncate font-medium text-fg-neutral-primary" :title="title">{{ title }}</h1>
            <button type="button" class="shrink-0 text-sm text-link hover:underline" @click="chatOpen = false">Hide chat</button>
          </div>
        </template>
      </ChatPanel>
    </section>

    <div class="grow min-w-0 min-h-0" :class="{ 'hidden lg:block': chatOpen }">
      <DraftWorkspace
        ref="workspace"
        v-model="selected"
        :drafts="drafts"
        :version="version"
        :chat-open="chatOpen"
        :writing="writing"
        @toggle-chat="chatOpen = !chatOpen"
        @changed="onChanged"
      />
    </div>
  </div>
</template>
