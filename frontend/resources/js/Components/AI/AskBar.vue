<script setup>
import { ref } from 'vue'
import { router } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import ChatComposer from '@/Components/AI/ChatComposer.vue'

const props = defineProps({
  page: {
    type: String,
    default: null
  },
  placeholder: {
    type: String,
    default: 'Ask anything'
  },
  floating: {
    type: Boolean,
    default: true
  }
})

const { notify } = useNotifications()
const starting = ref(false)
const composer = ref(null)

const start = ({ text, media }) => {
  starting.value = true
  axios
    .post(route('social.ai.start'), { prompt: text || 'Use these images.', media, page: props.page })
    .then((response) => router.visit(route('social.chats.show', { session: response.data.session })))
    .catch((error) => {
      notify('error', error.response?.data?.errors?.prompt?.[0] || error.response?.data?.message || 'The chat could not start.')
      starting.value = false
    })
}

defineExpose({ fill: (text) => composer.value?.fill(text) })
</script>
<template>
  <div
    v-if="$page.props.ai?.enabled"
    :class="floating ? 'sticky bottom-0 z-20 mt-auto pointer-events-none bg-linear-to-t from-canvas via-canvas/80 to-transparent pt-l pb-base' : ''"
  >
    <div class="pointer-events-auto mx-auto w-full max-w-2xl px-base">
      <ChatComposer ref="composer" :placeholder="placeholder" :disabled="starting" @send="start" />
    </div>
  </div>
</template>
