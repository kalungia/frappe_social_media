<script setup>
import { computed } from 'vue'
import { Link, router, usePage } from '@inertiajs/vue3'
import useSidebarRail from '@/Composables/useSidebarRail'
import useChatActivity from '@/Composables/useChatActivity'
import MenuItem from '@/Components/Sidebar/MenuItem.vue'
import ChatIcon from '@/Icons/ChatBubbleLeftRight.vue'
import PlusMini from '@/Icons/PlusMini.vue'
import CircleLoading from '@/Icons/CircleLoading.vue'

const { sidebar } = useSidebarRail()

const page = usePage()
const recent = computed(() => page.props.ai?.recent || [])
const { working } = useChatActivity()
const isRunning = (chat) => (chat.id in working ? working[chat.id] : chat.running)

const current = computed(() => (page.component === 'Chats/Show' ? page.props.session : null))
</script>
<template>
  <div class="flex flex-col">
    <div class="group/chats relative">
      <MenuItem :url="route('social.chats.index')" :active="$page.component === 'Chats/Index'" label="Chats">
        <template #icon>
          <ChatIcon />
        </template>
        Chats
      </MenuItem>
      <button
        v-if="!sidebar.rail"
        v-tooltip="'New chat'"
        type="button"
        aria-label="New chat"
        class="absolute end-0 top-1/2 -translate-y-1/2 inline-flex size-7 items-center justify-center rounded-default text-fg-neutral-secondary hover:bg-container-neutral-strong hover:text-fg-neutral-primary"
        @click="router.visit(route('social.chats.index'))"
      >
        <PlusMini class="size-4" />
      </button>
    </div>

    <div v-if="recent.length" :class="{ 'xl:hidden': sidebar.rail }" class="flex flex-col ms-[1.25rem] ps-xs border-s border-border mt-xxs gap-px">
      <Link
        v-for="chat in recent"
        :key="chat.id"
        :href="route('social.chats.show', { session: chat.id })"
        :title="chat.title"
        :class="chat.id === current ? 'bg-container-neutral-strong text-fg-neutral-primary' : 'text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary'"
        class="flex items-center gap-xs rounded-default px-xs py-1 text-sm transition-colors"
      >
        <span class="truncate">{{ chat.title }}</span>
        <span v-if="isRunning(chat)" class="ms-auto inline-flex size-3.5 shrink-0 animate-spin text-primary-500 [&>svg]:size-full" aria-label="Writing">
          <CircleLoading />
        </span>
      </Link>
    </div>
  </div>
</template>
