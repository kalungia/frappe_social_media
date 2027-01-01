<script setup>
import { Head, Link } from '@inertiajs/vue3'
import AskBar from '@/Components/AI/AskBar.vue'
import { formatDistanceToNowStrict } from 'date-fns'

defineProps({
  chats: {
    type: Array,
    default: () => []
  }
})

const ago = (value) => (value ? `${formatDistanceToNowStrict(new Date(value))} ago` : '')
</script>
<template>
  <Head title="Chats" />

  <div class="grow flex flex-col">
    <div class="mx-auto w-full max-w-2xl px-base pt-[12vh] pb-l flex flex-col gap-l">
      <div class="flex flex-col gap-xxs">
        <h1 class="text-2xl font-semibold text-fg-neutral-primary">New chat</h1>
        <p class="text-fg-neutral-secondary">Ask me for a post, or about your posts.</p>
      </div>

      <div v-if="chats.length" class="flex flex-col gap-xs">
        <h2 class="text-xs font-medium text-fg-neutral-secondary">Recent chats</h2>
        <ul class="flex flex-col">
          <li v-for="chat in chats" :key="chat.id">
            <Link
              :href="route('social.chats.show', { session: chat.id })"
              class="group flex items-baseline gap-s py-xs text-fg-neutral-primary hover:text-link"
            >
              <span class="truncate">{{ chat.title }}</span>
              <span class="ms-auto shrink-0 text-xs text-fg-neutral-tertiary group-hover:text-fg-neutral-secondary">{{ ago(chat.modified) }}</span>
            </Link>
          </li>
        </ul>
      </div>
    </div>

    <AskBar />
  </div>
</template>
