<script setup>
import { computed, inject, onBeforeUnmount, ref, watch } from 'vue'
import { Dropdown as VDropdown } from 'floating-vue'
import '@css/overrideVDropdown.css'
import Account from '@/Components/Account/Account.vue'
import PostQuickActions from '@/Components/Post/PostQuickActions.vue'
import TimeMenu from '@/Components/Calendar/TimeMenu.vue'
import { postContent } from '@/Components/Calendar/postContent'
import EllipsisHorizontalIcon from '@/Icons/EllipsisHorizontalMini.vue'
import PencilSquareIcon from '@/Icons/PencilSquareMini.vue'
import PaperAirplaneIcon from '@/Icons/PaperAirplaneMini.vue'
import DuplicateIcon from '@/Icons/DuplicateMini.vue'
import EyeIcon from '@/Icons/EyeMini.vue'
import TrashIcon from '@/Icons/TrashMini.vue'
import PlayIcon from '@/Icons/PlayMini.vue'

const props = defineProps({
  post: { type: Object, required: true },
  accounts: { type: Array, default: () => [] },
  disabled: { type: Boolean, default: false }
})

const calendar = inject('calendarDragDrop')
const context = inject('calendarContext')

const shown = ref(false)
const expanded = ref(false)
const actions = ref(null)

const content = computed(() => postContent(props.post, props.accounts))
const media = computed(() => content.value.media[0] || null)
const others = computed(() => Math.max(0, props.post.accounts.length - 1))
const isLong = computed(() => content.value.body.length > 280 || content.value.body.split('\n').length > 6)
const canMove = computed(() => calendar.canDrag(props.post))

const toggle = () => {
  if (props.disabled) return
  shown.value = !shown.value
}

const close = () => (shown.value = false)

const onKey = event => {
  if (event.key === 'Escape' && !document.querySelector('.v-popper__popper--shown [data-time-menu], .v-popper__popper--shown [data-more-menu]')) {
    close()
  }
}

watch(shown, value => {
  if (value) {
    expanded.value = false
    document.addEventListener('keydown', onKey)
  } else {
    document.removeEventListener('keydown', onKey)
  }
})

watch(
  () => props.disabled,
  disabled => disabled && close()
)

onBeforeUnmount(() => document.removeEventListener('keydown', onKey))

const run = name => {
  close()
  actions.value?.[name]()
}

const moveTo = slot => {
  calendar.move(props.post, slot)
}

const menu = computed(() => {
  const can = actions.value || {}

  return [
    { name: 'postNow', label: 'Post now', icon: PaperAirplaneIcon, show: can.canPostNow },
    { name: 'preview', label: 'Preview', icon: EyeIcon, show: true },
    { name: 'duplicate', label: 'Duplicate', icon: DuplicateIcon, show: true },
    { name: 'remove', label: 'Delete', icon: TrashIcon, show: true, danger: true }
  ].filter(item => item.show)
})

defineExpose({ open: () => (shown.value = true), close, toggle })
</script>
<template>
  <VDropdown
    v-model:shown="shown"
    :triggers="[]"
    placement="right-start"
    :fallback-placements="['left-start', 'bottom', 'top']"
    :overflow-padding="8"
    :distance="6"
    :auto-hide="true"
    :no-auto-focus="true"
    :prevent-overflow="true"
    class="w-full"
  >
    <slot :toggle="toggle" :shown="shown" />

    <template #popper>
      <div class="w-[min(22rem,calc(100vw-1rem))] text-sm" :data-post-popover="post.id">
        <div class="flex items-center gap-xs px-s pt-s">
          <TimeMenu
            :post="post"
            :today="context.today.value"
            :time-format="context.timeFormat"
            :disabled="!canMove"
            @pick="moveTo"
            @pick-custom="run('moveTo')"
          />

          <div class="ms-auto flex items-center gap-xxs">
            <VDropdown placement="bottom-end" :distance="4">
              <button
                type="button"
                aria-label="More actions"
                class="inline-flex size-8 items-center justify-center rounded-full text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary focus-visible:outline-2 focus-visible:outline-primary-500"
                data-more-button
              >
                <EllipsisHorizontalIcon class="size-5!" />
              </button>
              <template #popper="{ hide }">
                <div class="w-44 py-xs" role="menu" data-more-menu>
                  <button
                    v-for="item in menu"
                    :key="item.name"
                    type="button"
                    role="menuitem"
                    :data-action="item.name"
                    class="w-full flex items-center gap-xs px-s py-1.5 text-left text-sm hover:bg-container-neutral focus:outline-hidden focus-visible:bg-container-neutral"
                    :class="item.danger ? 'text-fg-danger' : 'text-fg-neutral-primary'"
                    @click="hide(); run(item.name)"
                  >
                    <component :is="item.icon" class="size-4! shrink-0" />
                    {{ item.label }}
                  </button>
                </div>
              </template>
            </VDropdown>

            <button
              v-if="actions?.canEdit"
              type="button"
              aria-label="Edit post"
              class="inline-flex size-8 items-center justify-center rounded-full text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary focus-visible:outline-2 focus-visible:outline-primary-500"
              data-action="edit"
              @click="run('edit')"
            >
              <PencilSquareIcon class="size-5!" />
            </button>
          </div>
        </div>

        <div class="flex items-center gap-s px-s pt-s">
          <template v-if="content.account">
            <Account
              :provider="content.account.provider"
              :name="content.account.name"
              :img-url="content.account.image"
              :active="true"
              size="sm"
            />
            <div class="min-w-0 ms-1.5">
              <div class="truncate font-medium text-fg-neutral-primary">{{ content.account.name }}</div>
              <div v-if="others" class="text-xs text-fg-neutral-secondary">
                and {{ others }} more account{{ others > 1 ? 's' : '' }}
              </div>
            </div>
          </template>
          <span v-else class="text-xs text-fg-neutral-secondary">No accounts yet</span>

          <span
            v-if="post.status === 'FAILED'"
            class="ms-auto shrink-0 inline-flex items-center gap-1 rounded-full bg-container-warning px-2 py-0.5 text-xs font-medium text-fg-warning"
          >
            <span class="size-1.5 rounded-full bg-dot-warning" />Missed its time
          </span>
          <span
            v-else-if="post.status === 'PUBLISHED'"
            class="ms-auto shrink-0 rounded-full bg-container-success px-2 py-0.5 text-xs font-medium text-fg-success"
            >Published</span
          >
          <span
            v-else-if="post.status === 'DRAFT'"
            class="ms-auto shrink-0 rounded-full border border-dashed border-border-medium-neutral px-2 py-0.5 text-xs font-medium text-fg-neutral-secondary"
            >Draft</span
          >
        </div>

        <div class="px-s pt-s">
          <p
            class="whitespace-pre-line break-words text-fg-neutral-primary"
            :class="[{ 'italic text-fg-neutral-secondary': !content.body }, expanded ? '' : 'line-clamp-6']"
          >
            {{ content.body || 'Empty post' }}
          </p>
          <button
            v-if="isLong"
            type="button"
            class="mt-xxs text-sm font-medium text-primary-500 hover:underline"
            @click="expanded = !expanded"
          >
            {{ expanded ? 'See less' : 'See more' }}
          </button>
        </div>

        <div v-if="media" class="px-s pt-s">
          <div class="relative overflow-hidden rounded-xl bg-container-neutral">
            <video
              v-if="media.is_video"
              :src="media.url"
              class="block max-h-72 w-full object-cover"
              muted
              playsinline
              preload="metadata"
            />
            <img v-else :src="media.thumb_url || media.url" alt="" class="block max-h-72 w-full object-cover" />
            <span
              v-if="media.is_video"
              class="absolute inset-0 m-auto flex size-10 items-center justify-center rounded-full bg-black/55 text-white"
            >
              <PlayIcon class="size-5!" />
            </span>
            <span
              v-if="content.media.length > 1"
              class="absolute bottom-xs end-xs rounded-full bg-black/60 px-2 text-xs leading-5 text-white"
              >+{{ content.media.length - 1 }}</span
            >
          </div>
        </div>

        <div class="h-s" />
      </div>
    </template>
  </VDropdown>

  <PostQuickActions ref="actions" :post="post" />
</template>
