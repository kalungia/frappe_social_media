<script setup>
import { computed, onMounted, ref } from 'vue'
import useMedia from '@/Composables/useMedia'
import useMediaFilters from '@/Composables/useMediaFilters'
import UploadMedia from '@/Components/Media/UploadMedia.vue'
import MediaLibraryFilters from '@/Components/Media/MediaLibraryFilters.vue'
import MediaSelectable from '@/Components/Media/MediaSelectable.vue'
import MediaFile from '@/Components/Media/MediaFile.vue'
import Masonry from '@/Components/Layout/Masonry.vue'
import NoResult from '@/Components/Util/NoResult.vue'

const props = defineProps({
  columns: {
    type: Number,
    default: 3
  },
  stickyOffset: {
    type: String,
    default: 'dialog'
  },
  mobileToolbarTarget: {
    type: String,
    default: ''
  }
})

const TOOLBAR_CLASSES = {
  dialog: '-top-xs bg-surface',
  nav: 'top-nav bg-container-neutral-solid inset-shadow-highlight'
}

const toolbarClass = computed(() => TOOLBAR_CLASSES[props.stickyOffset] ?? TOOLBAR_CLASSES.dialog)

const uploader = ref(null)

const dragDepth = ref(0)

const isDroppingFiles = computed(() => dragDepth.value > 0)

const carriesFiles = event => Array.from(event.dataTransfer?.types ?? []).includes('Files')

const onDragEnter = event => {
  if (!carriesFiles(event)) {
    return
  }

  dragDepth.value++
}

const onDragLeave = event => {
  if (!carriesFiles(event)) {
    return
  }

  dragDepth.value = Math.max(0, dragDepth.value - 1)
}

const onDrop = event => {
  dragDepth.value = 0

  if (!carriesFiles(event)) {
    return
  }

  uploader.value?.uploadDrop(event.dataTransfer)
}

const { filters, params } = useMediaFilters('social_media_library_filters')

const {
  keyword,
  items,
  isLoaded,
  endlessPagination,
  selected,
  toggleSelect,
  deselectAll,
  prependItem,
  updateItem,
  removeItems,
  isSelected,
  createObserver
} = useMedia('social.media.fetchUploads', {}, { filters: params })

onMounted(() => {
  createObserver()
})

defineExpose({ selected, deselectAll, removeItems })
</script>
<template>
  <div
    class="relative flex flex-col grow min-h-[60vh]"
    @dragenter.prevent="onDragEnter"
    @dragover.prevent
    @dragleave="onDragLeave"
    @drop.prevent="onDrop"
  >
    <div
      class="sticky z-10 -mx-base -mt-base px-base py-xs mb-base min-h-nav flex sm:flex-wrap items-center gap-s border-b border-border"
      :class="toolbarClass"
    >
      <span class="min-w-0 truncate text-xs text-fg-neutral-primary">
        {{ keyword ? 'Search results' : 'Home' }}
      </span>

      <MediaLibraryFilters
        v-model:keyword="keyword"
        :filters="filters"
        class="ms-auto shrink-0"
        :class="{ 'max-md:hidden': mobileToolbarTarget }"
      />
    </div>

    <Teleport v-if="mobileToolbarTarget" defer :to="mobileToolbarTarget">
      <MediaLibraryFilters
        v-model:keyword="keyword"
        :filters="filters"
        collapsible-search
        class="w-full"
      />
    </Teleport>

    <div class="relative grow">
      <UploadMedia ref="uploader" :toggle-select="toggleSelect" @uploaded="prependItem" />

      <div class="mt-base">
        <Masonry v-if="items.length" :items="items" :columns="columns">
          <template #default="{ item }">
            <MediaSelectable
              v-if="item"
              :active="isSelected(item)"
              :has-selection="selected.length > 0"
              @click="toggleSelect(item)"
            >
              <MediaFile
                :media="item"
                show-menu
                @update="updateItem"
                @remove="removeItems([item.id])"
              />
            </MediaSelectable>
          </template>
        </Masonry>

        <NoResult v-else-if="isLoaded">No files found.</NoResult>

        <div ref="endlessPagination" class="-z-10 w-full" />
      </div>

      <div
        v-if="isDroppingFiles"
        class="pointer-events-none absolute -inset-x-base -top-base bottom-0 z-10 bg-primary-50/90"
      >
        <div class="sticky top-0 flex h-screen max-h-full items-center justify-center">
          <span class="text-sm font-medium text-primary-500">Drop files to upload</span>
        </div>
      </div>
    </div>
  </div>
</template>
