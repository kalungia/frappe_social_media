<script setup>
import { computed } from 'vue'
import useEditor from '@/Composables/useEditor'
import Panel from '@/Components/Surface/Panel.vue'
import Gallery from '@/Components/ProviderGallery/Facebook/FacebookGallery.vue'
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

const actions = ['Like', 'Comment', 'Repost', 'Send']
</script>
<template>
  <Panel minified class="relative text-sm">
    <div class="flex items-center">
      <span class="inline-flex shrink-0 size-10 rounded-full overflow-hidden bg-container-neutral-strong mr-s">
        <img v-if="image" :src="image" class="object-cover size-full" alt="" />
      </span>
      <div class="flex flex-col leading-tight">
        <span class="font-semibold">{{ name }}</span>
        <span class="text-fg-neutral-secondary text-xs">Now · Public</span>
      </div>
    </div>

    <EditorReadOnly
      :value="mainContent.body"
      :class="{ 'mt-s': !isDocEmpty(mainContent.body), 'mb-s': mainContent.media.length }"
    />

    <Gallery :media="mainContent.media" />

    <div
      class="mt-s pt-xs flex items-center justify-around border-t border-border text-fg-neutral-secondary font-semibold text-xs"
    >
      <span v-for="action in actions" :key="action">{{ action }}</span>
    </div>
  </Panel>
</template>
