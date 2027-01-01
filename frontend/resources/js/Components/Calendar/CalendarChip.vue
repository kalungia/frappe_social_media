<script setup>
import { computed, inject } from 'vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import PostPopover from '@/Components/Calendar/PostPopover.vue'
import { compactTime } from '@/Components/Calendar/calendarTime'
import { postContent } from '@/Components/Calendar/postContent'
import CheckIcon from '@/Icons/CheckMini.vue'
import ClockIcon from '@/Icons/ClockMini.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  item: { type: Object, required: true },
  wide: { type: Boolean, default: false }
})

const calendarFilter = inject('calendarFilter')
const context = inject('calendarContext')
const { canDrag, dragging, isDragged, startDrag, endDrag } = inject('calendarDragDrop')

const content = computed(() => postContent(props.item, calendarFilter.value.accounts))
const title = computed(() => (props.wide ? content.value.body.replace(/\s+/g, ' ') : content.value.excerpt) || content.value.body.split('\n')[0] || '')
const first = computed(() => props.item.accounts[0] || null)
const more = computed(() => Math.max(0, props.item.accounts.length - 1))
const time = computed(() => compactTime(props.item.scheduled_at?.time, context.timeFormat))
const isDraggable = computed(() => canDrag(props.item))

const isPastDue = computed(() => {
  const at = props.item.scheduled_at
  return at?.date && `${at.date} ${at.time}` < `${context.today.value} ${context.nowTime.value}`
})

const state = computed(() => {
  const status = props.item.status
  if (status === 'PUBLISHED') return 'published'
  if (status === 'FAILED' || (status === 'SCHEDULED' && isPastDue.value)) return 'missed'
  if (status === 'SCHEDULED') return 'scheduled'
  if (status === 'PUBLISHING') return 'publishing'
  return 'draft'
})

const styles = {
  published: 'bg-container-success border-transparent text-fg-neutral-primary',
  scheduled: 'bg-surface border-dot-success text-fg-neutral-primary',
  publishing: 'bg-surface border-primary-500 text-fg-neutral-primary',
  missed: 'bg-surface border-dot-warning text-fg-neutral-primary',
  draft: 'bg-surface border-dashed border-border-medium-neutral text-fg-neutral-secondary'
}

const stateLabel = {
  published: 'Published',
  scheduled: 'Scheduled',
  publishing: 'Publishing',
  missed: 'Missed its time',
  draft: 'Draft'
}
</script>
<template>
  <PostPopover :post="item" :accounts="calendarFilter.accounts" :disabled="dragging">
    <template #default="{ toggle, shown }">
      <div
        v-bind="$attrs"
        :draggable="isDraggable"
        role="button"
        tabindex="0"
        :aria-label="`${stateLabel[state]}, ${time}, ${title || 'Empty post'}`"
        :data-post-id="item.id"
        :data-state="state"
        :class="[
          styles[state],
          isDraggable ? 'cursor-grab active:cursor-grabbing' : 'cursor-pointer',
          { 'opacity-40': isDragged(item), 'ring-2 ring-primary-500/60': shown }
        ]"
        class="relative w-full rounded-lg border px-1.5 py-1 text-left text-xs leading-4 hover:shadow-card hover:border-primary-500 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary-500 transition-[box-shadow,border-color] duration-150"
        @click.stop="toggle"
        @keydown.enter.prevent="toggle"
        @keydown.space.prevent="toggle"
        @dragstart="startDrag($event, item)"
        @dragend="endDrag"
      >
        <div class="flex items-center gap-1 min-w-0">
          <CheckIcon v-if="state === 'published'" class="size-3.5! shrink-0 text-fg-success" />
          <ClockIcon v-else-if="state === 'scheduled'" class="size-3.5! shrink-0 text-fg-success" />
          <span v-else-if="state === 'missed'" class="size-1.5 mx-1 shrink-0 rounded-full bg-dot-warning" />
          <span v-else-if="state === 'publishing'" class="size-1.5 mx-1 shrink-0 rounded-full bg-primary-500 animate-pulse" />

          <span class="shrink-0 font-semibold tabular-nums" :class="state === 'draft' ? 'text-fg-neutral-secondary' : 'text-fg-neutral-primary'">{{ time }}</span>

          <span
            class="min-w-0 flex-1"
            :class="[wide ? 'line-clamp-2 break-words' : 'truncate', { italic: !title }]"
            >{{ title || 'Empty post' }}</span
          >

          <span v-if="first" class="shrink-0 flex items-center gap-0.5 self-start mt-px">
            <ProviderIcon :provider="first.provider" class="size-3.5! shrink-0" />
            <span v-if="more" class="text-[11px] text-fg-neutral-secondary">+{{ more }}</span>
          </span>
        </div>
        <div v-if="state === 'missed'" class="mt-0.5 ps-4 text-[11px] font-medium text-fg-warning">Missed its time</div>
      </div>
    </template>
  </PostPopover>
</template>
