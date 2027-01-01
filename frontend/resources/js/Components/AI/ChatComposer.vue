<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import useChatMedia from '@/Composables/useChatMedia'
import useLightbox from '@/Composables/useLightbox'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownItem from '@/Components/Dropdown/DropdownItem.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import AddMedia from '@/Components/Media/AddMedia.vue'
import BrandMediaPicker from '@/Components/AI/BrandMediaPicker.vue'
import { OVERLAY_CHIP } from '@/Constants/MediaOverlay'
import PlusMini from '@/Icons/PlusMini.vue'
import ArrowUpMini from '@/Icons/ArrowUpMini.vue'
import StopMini from '@/Icons/StopMini.vue'
import XMarkMini from '@/Icons/XMarkMini.vue'
import ArrowUpTrayMini from '@/Icons/ArrowUpTrayMini.vue'
import PhotoMini from '@/Icons/PhotoMini.vue'
import SwatchMini from '@/Icons/SwatchMini.vue'
import CircleLoading from '@/Icons/CircleLoading.vue'

const props = defineProps({
  running: {
    type: Boolean,
    default: false
  },
  disabled: {
    type: Boolean,
    default: false
  },
  placeholder: {
    type: String,
    default: 'Ask for changes'
  }
})

const emit = defineEmits(['send', 'stop'])

const MAX_IMAGES = 6
const MAX_HEIGHT = 200

const { upload, remember } = useChatMedia()
const { open: view } = useLightbox()

const text = ref('')
const media = ref([])
const uploading = ref(0)
const dragging = ref(false)
const box = ref(null)
const fileInput = ref(null)
const library = ref(null)
const brandOpen = ref(false)

const canSend = computed(() => (text.value.trim() || media.value.length) && !props.disabled && !props.running && !uploading.value)

const add = (items) => {
  const ids = new Set(media.value.map((item) => String(item.id)))
  const images = items.filter((item) => !ids.has(String(item.id)) && !item.is_video)
  media.value = [...media.value, ...remember(images)].slice(0, MAX_IMAGES)
}

const addFiles = async (files) => {
  const list = Array.from(files || [])
  if (!list.length) return
  uploading.value += list.length
  try {
    add(await upload(list))
  } finally {
    uploading.value -= list.length
  }
}

const remove = (item) => {
  media.value = media.value.filter((other) => other !== item)
}

const resize = () => {
  const el = box.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`
}

watch(text, () => nextTick(resize))

const send = () => {
  if (!canSend.value) return
  emit('send', { text: text.value.trim(), media: media.value.map((item) => item.id) })
  text.value = ''
  media.value = []
}

const onKeydown = (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    send()
  }
}

const onPaste = (event) => {
  const files = Array.from(event.clipboardData?.files || [])
  if (files.length) {
    event.preventDefault()
    addFiles(files)
  }
}

const onDrop = (event) => {
  dragging.value = false
  addFiles(event.dataTransfer?.files)
}

const onDragOver = (event) => {
  if (Array.from(event.dataTransfer?.types || []).includes('Files')) dragging.value = true
}

const focus = () => box.value?.focus()

const fill = (value) => {
  text.value = value
  nextTick(focus)
}

defineExpose({ focus, fill })
</script>
<template>
  <div
    class="relative rounded-[1.5rem] border border-border bg-surface shadow-[0_4px_24px_-6px_rgb(0_0_0/0.12)] focus-within:border-border-focus transition-all"
    :class="{ 'opacity-60': disabled }"
    @dragover.prevent="onDragOver"
    @dragleave.self="dragging = false"
    @drop.prevent="onDrop"
  >
    <div
      v-if="dragging"
      class="pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-[1.5rem] border-2 border-dashed border-primary-500 bg-primary-50/90 text-sm font-medium text-primary-700"
    >
      Drop images to add them
    </div>

    <div v-if="media.length || uploading" class="flex flex-wrap gap-xs px-base pt-s">
      <div v-for="(item, index) in media" :key="item.id" class="group relative size-14 shrink-0">
        <button type="button" class="size-full cursor-zoom-in" :aria-label="`View ${item.name}`" @click="view(media, index)">
          <img :src="item.thumb_url || item.url" :alt="item.name" class="size-full rounded-square object-cover bg-container-neutral" />
        </button>
        <span class="pointer-events-none absolute inset-0 rounded-square ring-1 ring-inset ring-border" />
        <div class="absolute top-xxs end-xxs">
          <PureButton v-tooltip="'Remove'" :class="[OVERLAY_CHIP, 'group-visible']" :aria-label="`Remove ${item.name}`" @click="remove(item)">
            <template #icon><XMarkMini class="!w-4 !h-4 text-white" /></template>
          </PureButton>
        </div>
      </div>
      <div
        v-for="n in uploading"
        :key="`up-${n}`"
        class="size-14 shrink-0 rounded-square bg-container-neutral flex items-center justify-center"
        aria-label="Uploading"
      >
        <span class="inline-flex size-5 animate-spin text-fg-neutral-secondary [&>svg]:size-full"><CircleLoading /></span>
      </div>
    </div>

    <div class="flex items-end gap-xs p-xs">
      <Dropdown placement="top-start" width-classes="w-60">
        <template #trigger>
          <PureButton
            v-tooltip="'Add images'"
            aria-label="Add images"
            :disabled="disabled || media.length >= MAX_IMAGES"
            class="size-9 justify-center rounded-full! text-fg-neutral-secondary hover:bg-container-neutral"
          >
            <template #icon><PlusMini /></template>
          </PureButton>
        </template>
        <template #content>
          <DropdownItem as="button" @click="fileInput.click()">
            <template #icon><ArrowUpTrayMini /></template>
            Upload from this device
          </DropdownItem>
          <DropdownItem as="button" @click="library.open()">
            <template #icon><PhotoMini /></template>
            Choose from media library
          </DropdownItem>
          <DropdownItem as="button" @click="brandOpen = true">
            <template #icon><SwatchMini /></template>
            From your brand kit
          </DropdownItem>
        </template>
      </Dropdown>

      <textarea
        ref="box"
        v-model="text"
        rows="1"
        :placeholder="placeholder"
        :disabled="disabled"
        aria-label="Message to the writer"
        class="block min-w-0 grow resize-none self-center border-0 bg-transparent px-0 py-xs text-sm leading-5 outline-hidden ring-0 focus:ring-0 placeholder:text-fg-neutral-tertiary disabled:cursor-not-allowed"
        @keydown="onKeydown"
        @paste="onPaste"
      />

      <button
        v-if="running"
        v-tooltip="'Stop'"
        type="button"
        aria-label="Stop"
        class="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-fg-neutral-primary text-surface hover:opacity-85"
        @click="emit('stop')"
      >
        <StopMini class="size-4" />
      </button>
      <button
        v-else
        type="button"
        aria-label="Send message"
        :disabled="!canSend"
        class="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-500 text-primary-context hover:bg-primary-hover disabled:bg-primary-200 disabled:text-fg-neutral-secondary disabled:cursor-not-allowed transition-colors"
        @click="send"
      >
        <ArrowUpMini />
      </button>
    </div>

    <input ref="fileInput" type="file" accept="image/*" multiple class="hidden" @change="addFiles($event.target.files); $event.target.value = null" />
    <AddMedia ref="library" :max-selection="MAX_IMAGES" @insert="add" />
    <BrandMediaPicker :show="brandOpen" @close="brandOpen = false" @insert="add" />
  </div>
</template>
