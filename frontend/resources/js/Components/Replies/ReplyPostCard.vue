<script setup>
import { computed, ref } from 'vue'
import { Link } from '@inertiajs/vue3'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import ReplyRow from '@/Components/Replies/ReplyRow.vue'
import ArrowTopRightOnSquareIcon from '@/Icons/ArrowTopRightOnSquareMini.vue'
import { relativeTime } from '@/Components/Replies/relativeTime'

const props = defineProps({
  group: {
    type: Object,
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

defineEmits(['posted', 'skipped', 'restored'])

const expanded = ref(false)
const isLong = computed(() => props.group.text.length > 220 || props.group.text.split('\n').length > 3)
const count = computed(() => props.group.replies.length)
</script>
<template>
  <article class="bg-surface border border-border rounded-default shadow-card overflow-hidden" data-reply-post>
    <header class="px-base pt-base pb-s">
      <div class="flex items-center gap-xs text-sm text-fg-neutral-secondary">
        <ProviderIcon :provider="group.account.provider" class="size-4 shrink-0" />
        <span class="font-medium text-fg-neutral-primary truncate">{{ group.account.name }}</span>
        <span v-if="group.published_at" class="shrink-0">· {{ relativeTime(group.published_at, now) }}</span>
        <span class="ms-auto shrink-0 rounded-full bg-container-neutral px-xs py-px text-xs font-medium text-fg-neutral-primary">
          {{ count }} {{ count === 1 ? 'reply' : 'replies' }}
        </span>
      </div>

      <p
        v-if="group.text"
        class="mt-xs font-semibold text-fg-neutral-primary whitespace-pre-line break-words"
        :class="{ 'line-clamp-3': !expanded }"
      >{{ group.text }}</p>
      <p v-else class="mt-xs text-sm italic text-fg-neutral-secondary">A post without text</p>

      <div class="mt-xxs flex flex-wrap items-center gap-x-s gap-y-xxs text-xs">
        <button
          v-if="isLong"
          type="button"
          class="font-medium text-primary-500 hover:underline underline-offset-4"
          @click="expanded = !expanded"
        >
          {{ expanded ? 'Show less' : 'Show all' }}
        </button>
        <a
          v-if="group.url"
          :href="group.url"
          target="_blank"
          rel="noopener"
          class="inline-flex items-center gap-xxs text-fg-neutral-secondary hover:text-fg-neutral-primary"
        >
          {{ group.is_reviews ? 'Open your listing' : `View on ${group.account.provider_name}` }}
          <ArrowTopRightOnSquareIcon class="size-3.5" />
        </a>
        <Link
          v-if="group.post"
          :href="route('social.posts.edit', { post: group.post })"
          class="text-fg-neutral-secondary hover:text-fg-neutral-primary"
        >
          Open post
        </Link>
      </div>
    </header>

    <div class="divide-y divide-border border-t border-border">
      <ReplyRow
        v-for="reply in group.replies"
        :key="reply.id"
        :reply="reply"
        :network="group.account.provider_name"
        :drafting="drafting"
        :now="now"
        @posted="$emit('posted', $event)"
        @skipped="$emit('skipped', $event)"
        @restored="$emit('restored', $event)"
      />
    </div>
  </article>
</template>
