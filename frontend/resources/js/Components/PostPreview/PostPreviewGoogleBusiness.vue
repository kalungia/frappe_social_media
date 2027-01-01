<script setup>
import { computed } from 'vue'
import Panel from '@/Components/Surface/Panel.vue'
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

const ACTION_LABELS = {
  BOOK: 'Book',
  ORDER: 'Order online',
  SHOP: 'Buy',
  LEARN_MORE: 'Learn more',
  SIGN_UP: 'Sign up',
  CALL: 'Call now'
}

const mainContent = computed(() => props.content[0])

const photo = computed(() => mainContent.value.media.find(item => !item.is_video) || null)

const actionLabel = computed(() => ACTION_LABELS[props.options?.call_to_action] || null)
</script>
<template>
  <Panel minified class="relative text-sm overflow-hidden">
    <div class="font-semibold">{{ name }}</div>
    <div class="text-fg-neutral-secondary text-xs">Just now</div>

    <img
      v-if="photo"
      :src="photo.thumb_url"
      draggable="false"
      class="mt-s w-full h-48 object-cover rounded-default"
      alt=""
    />

    <EditorReadOnly :value="mainContent.body" class="mt-s" />

    <span
      v-if="actionLabel"
      class="mt-s inline-flex px-s py-xs rounded-full border border-border text-fg-accent font-medium text-xs"
    >
      {{ actionLabel }}
    </span>
  </Panel>
</template>
