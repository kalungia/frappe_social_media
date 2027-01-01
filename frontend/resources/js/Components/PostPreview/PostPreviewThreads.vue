<script setup>
import { computed } from 'vue'
import useEditor from '@/Composables/useEditor'
import Panel from '@/Components/Surface/Panel.vue'
import Gallery from '@/Components/ProviderGallery/Mastodon/MastodonGallery.vue'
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
  }
})

const { isDocEmpty } = useEditor()

const mainContent = computed(() => props.content[0])
</script>
<template>
  <Panel minified class="relative text-sm">
    <div class="flex items-start gap-s">
      <span class="inline-flex shrink-0 size-9 rounded-full overflow-hidden bg-container-neutral-strong">
        <img v-if="image" :src="image" class="object-cover size-full" alt="" />
      </span>
      <div class="min-w-0 w-full">
        <div class="flex items-center gap-xs">
          <span class="font-semibold">{{ username || name }}</span>
          <span class="text-fg-neutral-secondary">19h</span>
        </div>
        <EditorReadOnly :value="mainContent.body" :class="{ 'mb-xs': mainContent.media.length }" />
        <Gallery :media="mainContent.media" :class="{ 'mt-xs': !isDocEmpty(mainContent.body) }" />
      </div>
    </div>
  </Panel>
</template>
