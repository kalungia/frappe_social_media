<script setup>
import { computed } from 'vue'
import useEditor from '@/Composables/useEditor'
import Panel from '@/Components/Surface/Panel.vue'
import Gallery from '@/Components/ProviderGallery/Pixelfed/PixelfedGallery.vue'
import EditorReadOnly from '@/Components/Package/EditorReadOnly.vue'

const props = defineProps({
  name: {
    required: true,
    type: String
  },
  username: {
    required: true,
    type: [String, null]
  },
  image: {
    required: true,
    type: [String, null]
  },
  content: {
    required: true,
    type: Array
  },
  options: {
    type: Object,
    default: () => ({})
  }
})

const { isDocEmpty } = useEditor()

const mainContent = computed(() => props.content[0])

const isStory = computed(() => props.options?.type === 'story')
</script>
<template>
  <Panel minified class="relative text-sm overflow-hidden">
    <header class="flex items-center px-s py-xs">
      <span
        class="inline-flex justify-center items-center shrink-0 size-8 rounded-full overflow-hidden bg-container-neutral-strong mr-s ring-2 ring-instagram ring-offset-1"
      >
        <img v-if="image" :src="image" class="object-cover size-full" alt="" />
      </span>
      <div class="leading-tight">
        <div class="font-semibold text-xs">{{ username || name }}</div>
        <div v-if="isStory" class="text-fg-neutral-secondary text-xs">Story</div>
      </div>
    </header>

    <Gallery :media="mainContent.media" />

    <div
      v-if="!mainContent.media.length"
      class="flex items-center justify-center h-[308.25px] bg-container-neutral text-fg-neutral-secondary text-xs"
    >
      Add a photo or a video
    </div>

    <div v-if="!isStory && !isDocEmpty(mainContent.body)" class="px-s py-s text-xs">
      <span class="font-semibold mr-xs">{{ username || name }}</span>
      <EditorReadOnly :value="mainContent.body" class="inline" />
    </div>
  </Panel>
</template>
