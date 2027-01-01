<script setup>
import { computed } from 'vue'
import useEditor from '@/Composables/useEditor'
import Panel from '@/Components/Surface/Panel.vue'
import Video from '@/Components/ProviderGallery/Pixelfed/Video.vue'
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
  },
  withTitle: {
    type: Boolean,
    default: false
  }
})

const { isDocEmpty, getTextFromHtmlString } = useEditor()

const mainContent = computed(() => props.content[0])

const video = computed(() => mainContent.value.media.find(item => item.is_video) || null)

const title = computed(() => {
  if (props.options?.title) {
    return props.options.title
  }

  const firstLine = getTextFromHtmlString(mainContent.value.body)
    .split('\n')
    .find(line => line.trim())

  return firstLine ? firstLine.trim().slice(0, 100) : 'Untitled'
})
</script>
<template>
  <Panel minified class="relative text-sm overflow-hidden">
    <Video v-if="video" :media="video" />
    <div
      v-else
      class="flex items-center justify-center h-[308.25px] bg-container-neutral text-fg-neutral-secondary text-xs"
    >
      Add a video
    </div>

    <div class="flex items-start gap-s p-s">
      <span class="inline-flex shrink-0 size-8 rounded-full overflow-hidden bg-container-neutral-strong">
        <img v-if="image" :src="image" class="object-cover size-full" alt="" />
      </span>
      <div class="min-w-0">
        <div v-if="withTitle" class="font-semibold line-clamp-2">{{ title }}</div>
        <div class="text-xs" :class="withTitle ? 'text-fg-neutral-secondary' : 'font-semibold'">
          {{ withTitle ? name : `@${username || name}` }}
        </div>
        <EditorReadOnly
          v-if="!withTitle && !isDocEmpty(mainContent.body)"
          :value="mainContent.body"
          class="mt-xxs text-xs"
        />
      </div>
    </div>
  </Panel>
</template>
