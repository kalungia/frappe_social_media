<script setup>
import AddMedia from '@/Components/Media/AddMedia.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import XMarkMini from '@/Icons/XMarkMini.vue'
import PlusMini from '@/Icons/PlusMini.vue'
import { OVERLAY_CHIP } from '@/Constants/MediaOverlay'
import useLightbox from '@/Composables/useLightbox'

const props = defineProps({
  items: {
    type: Array,
    required: true
  },
  editable: {
    type: Boolean,
    default: true
  },
  maxSelection: {
    type: Number,
    default: 10
  },
  size: {
    type: String,
    default: 'size-18.5'
  },
  addLabel: {
    type: String,
    default: 'Add media'
  }
})

const emit = defineEmits(['add', 'remove'])

const { open } = useLightbox()

const add = (picked) => {
  const ids = new Set(props.items.map((item) => String(item.id)))
  emit('add', picked.filter((item) => !ids.has(String(item.id))))
}
</script>
<template>
  <div class="flex flex-wrap gap-xs">
    <div v-for="item in items" :key="item.id" :class="size" class="group relative shrink-0">
      <button type="button" class="size-full cursor-zoom-in" :aria-label="`View ${item.name}`" @click="open(items, items.indexOf(item))">
        <img
          :src="item.thumb_url || item.url"
          :alt="item.name"
          loading="lazy"
          class="size-full object-cover bg-container-neutral rounded-square"
        />
      </button>
      <span class="pointer-events-none absolute inset-0 ring-1 ring-inset ring-border rounded-square" />
      <div v-if="editable" class="absolute top-xxs end-xxs">
        <PureButton v-tooltip="'Remove'" :class="[OVERLAY_CHIP, 'group-visible']" :aria-label="`Remove ${item.name}`" @click="emit('remove', item)">
          <template #icon>
            <XMarkMini class="!w-4 !h-4 text-white" />
          </template>
        </PureButton>
      </div>
    </div>

    <AddMedia v-if="editable" :max-selection="maxSelection" @insert="add">
      <PureButton
        v-tooltip="addLabel"
        :aria-label="addLabel"
        :class="size"
        class="!flex justify-center bg-container-neutral-strong hover:bg-container-neutral-stronger cursor-pointer rounded-square!"
      >
        <template #icon>
          <PlusMini />
        </template>
      </PureButton>
    </AddMedia>
  </div>
</template>
