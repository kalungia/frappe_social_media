<script setup>
import { computed } from 'vue'
import { Link } from '@inertiajs/vue3'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownGroupTitle from '@/Components/Dropdown/DropdownGroupTitle.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import PencilIcon from '@/Icons/PencilSquareMini.vue'
import ChevronDownIcon from '@/Icons/ChevronDownMini.vue'
import StarIcon from '@/Icons/StarMini.vue'
import XIcon from '@/Icons/XMarkMini.vue'

const props = defineProps({
  idea: { type: Object, required: true },
  networks: { type: Array, default: () => [] },
  busy: { type: Boolean, default: false }
})

const emit = defineEmits(['draft', 'status'])

const details = computed(() => [props.idea.format, props.idea.angle].filter(Boolean).join(' · '))
const saved = computed(() => props.idea.status === 'Saved')
const drafted = computed(() => props.idea.status === 'Drafted')
</script>
<template>
  <div class="group flex flex-col gap-s py-s sm:flex-row sm:items-start sm:justify-between">
    <div class="min-w-0">
      <div class="flex flex-wrap items-center gap-xs text-xs font-medium text-primary-500">
        <span>{{ idea.label || 'Idea' }}</span>
        <span v-if="saved" class="rounded-full bg-container-warning px-xs text-fg-warning">Saved</span>
        <span v-if="drafted" class="rounded-full bg-container-success px-xs text-fg-success">Drafted</span>
      </div>
      <div class="mt-xxs font-semibold leading-snug">{{ idea.hook }}</div>
      <div v-if="details" class="mt-xxs text-sm text-fg-neutral-secondary">{{ details }}</div>
      <div v-if="drafted && (idea.session || idea.post)" class="mt-xxs flex gap-s text-sm">
        <Link v-if="idea.session" :href="route('social.chats.show', { session: idea.session })" class="text-primary-500 hover:underline">Open chat</Link>
        <Link v-if="idea.post" :href="route('social.posts.edit', { post: idea.post })" class="text-primary-500 hover:underline">Open draft</Link>
      </div>
    </div>

    <div class="shrink-0 inline-flex rounded-default shadow-xs" :class="{ 'opacity-60 pointer-events-none': busy }">
      <button
        type="button"
        class="inline-flex h-8 items-center gap-xs rounded-l-default border border-border bg-surface px-s text-sm font-medium hover:bg-container-neutral"
        @click="emit('draft', null)"
      >
        <PencilIcon class="size-4 text-fg-neutral-secondary" />
        {{ drafted ? 'Draft again' : 'Draft it' }}
      </button>
      <Dropdown placement="bottom-end" width-classes="w-56">
        <template #trigger>
          <button
            type="button"
            aria-label="More ways to use this idea"
            class="inline-flex h-8 items-center rounded-r-default border border-l-0 border-border bg-surface px-xs hover:bg-container-neutral"
          >
            <ChevronDownIcon class="size-4 text-fg-neutral-secondary" />
          </button>
        </template>
        <template #content>
          <template v-if="networks.length">
            <DropdownGroupTitle>Draft for…</DropdownGroupTitle>
            <button
              v-for="network in networks"
              :key="network.provider"
              type="button"
              class="flex w-full items-center gap-xs px-s py-xs text-sm hover:bg-container-neutral [&>svg]:size-4"
              @click="emit('draft', network.provider)"
            >
              <ProviderIcon :provider="network.provider" />
              {{ network.name }}
            </button>
            <div class="my-xxs border-t border-border"></div>
          </template>
          <button
            type="button"
            class="flex w-full items-center gap-xs px-s py-xs text-sm hover:bg-container-neutral"
            @click="emit('status', saved ? 'New' : 'Saved')"
          >
            <StarIcon class="size-4 text-fg-neutral-secondary" />
            {{ saved ? 'Unsave' : 'Save for later' }}
          </button>
          <button
            type="button"
            class="flex w-full items-center gap-xs px-s py-xs text-sm hover:bg-container-neutral"
            @click="emit('status', 'Dismissed')"
          >
            <XIcon class="size-4 text-fg-neutral-secondary" />
            Dismiss
          </button>
        </template>
      </Dropdown>
    </div>
  </div>
</template>
