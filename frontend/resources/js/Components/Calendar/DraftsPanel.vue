<script setup>
import { computed, ref } from 'vue'
import { Link, router } from '@inertiajs/vue3'
import { Dropdown as VDropdown } from 'floating-vue'
import '@css/overrideVDropdown.css'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import { postContent } from '@/Components/Calendar/postContent'
import { whenLabel } from '@/Components/Calendar/calendarTime'
import DocumentTextIcon from '@/Icons/DocumentText.vue'

const props = defineProps({
  count: { type: Number, default: 0 },
  drafts: { type: Object, default: null },
  today: { type: String, required: true },
  timeFormat: { type: Number, default: 12 }
})

const loading = ref(false)

const load = () => {
  loading.value = true
  router.reload({ only: ['drafts'], preserveScroll: true, onFinish: () => (loading.value = false) })
}

const rows = computed(() =>
  (props.drafts?.data || []).map(post => {
    const content = postContent(post)
    return {
      post,
      text: content.excerpt || content.body.split('\n')[0] || '',
      when: post.scheduled_at?.date ? whenLabel(post.scheduled_at.date, post.scheduled_at.time, props.today, props.timeFormat) : 'No time yet'
    }
  })
)
</script>
<template>
  <VDropdown placement="bottom-end" :distance="6" @apply-show="load">
    <button
      type="button"
      class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-sm font-medium text-fg-neutral-primary hover:bg-container-neutral focus-visible:outline-2 focus-visible:outline-primary-500"
      data-drafts-button
    >
      Drafts
      <span class="rounded-full bg-container-neutral px-1.5 text-xs tabular-nums text-fg-neutral-secondary">{{ count }}</span>
    </button>

    <template #popper="{ hide }">
      <div class="w-[min(22rem,calc(100vw-1rem))]" data-drafts-panel>
        <div class="flex items-center justify-between border-b border-border px-s py-xs">
          <span class="text-sm font-medium">Drafts</span>
          <span class="text-xs text-fg-neutral-secondary">{{ count }}</span>
        </div>

        <div class="max-h-96 overflow-y-auto scroll-style-thin py-xxs">
          <div v-if="loading && !rows.length" class="px-s py-base text-sm text-fg-neutral-secondary">Loading…</div>
          <div v-else-if="!rows.length" class="px-s py-base text-sm text-fg-neutral-secondary">No drafts.</div>

          <Link
            v-for="row in rows"
            :key="row.post.id"
            :href="route('social.posts.edit', { post: row.post.id })"
            class="flex items-start gap-s px-s py-xs hover:bg-container-neutral"
            @click="hide()"
          >
            <DocumentTextIcon class="mt-0.5 size-4! shrink-0 text-fg-neutral-secondary" />
            <div class="min-w-0 flex-1">
              <div class="truncate text-sm" :class="{ 'italic text-fg-neutral-secondary': !row.text }">
                {{ row.text || 'Empty post' }}
              </div>
              <div class="mt-0.5 flex items-center gap-xs text-xs text-fg-neutral-secondary">
                <span>{{ row.when }}</span>
                <span class="flex items-center gap-0.5">
                  <ProviderIcon v-for="account in row.post.accounts.slice(0, 3)" :key="account.id" :provider="account.provider" class="size-3.5!" />
                </span>
              </div>
            </div>
          </Link>
        </div>

        <div class="border-t border-border px-s py-xs">
          <Link
            :href="route('social.posts.index', { status: 'draft' })"
            class="text-sm font-medium text-primary-500 hover:underline"
            @click="hide()"
            >See all drafts</Link
          >
        </div>
      </div>
    </template>
  </VDropdown>
</template>
