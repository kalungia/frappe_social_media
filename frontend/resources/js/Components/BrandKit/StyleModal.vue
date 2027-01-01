<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { router } from '@inertiajs/vue3'
import useBrandKit from '@/Composables/useBrandKit'
import useNotifications from '@/Composables/useNotifications'
import DialogModal from '@/Components/Modal/DialogModal.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import Textarea from '@/Components/Form/Textarea.vue'
import Error from '@/Components/Form/Error.vue'
import SparklesMini from '@/Icons/SparklesMini.vue'

const props = defineProps({
  channel: {
    type: Object,
    default: null
  },
  kit: {
    type: Object,
    required: true
  }
})

const emit = defineEmits(['close'])

const { save, saving, errors } = useBrandKit()
const { notify } = useNotifications()

const note = ref('')
const learning = ref(false)
const learnError = ref('')

watch(
  () => props.channel,
  (channel) => {
    if (!channel) return
    note.value = props.kit[channel.field] || ''
    errors.value = {}
    learnError.value = ''
  }
)

const ai = computed(() => props.kit.learning || {})
const count = computed(() => (props.channel ? ai.value[props.channel.key] || 0 : 0))
const noun = computed(() => (props.channel?.key === 'replies' ? 'replies' : 'posts'))
const hint = computed(() => {
  if (!ai.value.enabled) return 'Turn on AI to learn this from your ' + noun.value + '. You can still write it yourself.'
  if (!count.value) return `There are no ${props.channel?.key === 'replies' ? 'posted replies' : 'published posts'} to learn from yet.`
  return `Reads your last ${Math.min(count.value, 20)} ${noun.value} and sums up how they are written.`
})

const changed = computed(() => props.channel && note.value.trim() !== (props.kit[props.channel.field] || '').trim())

const submit = () =>
  save('style', { [props.channel.field]: note.value }, { onSuccess: () => emit('close') })

let timer = null
const stopPolling = () => {
  clearTimeout(timer)
  timer = null
}
const poll = (key) => {
  timer = setTimeout(() => {
    axios
      .get(route('social.brandKit.learnStatus', { channel: key }))
      .then(({ data }) => {
        if (data.status === 'learning') return poll(key)
        finish(data.status === 'done' ? null : data.error || 'The AI could not sum up your style. Try again.')
      })
      .catch(() => finish('The AI could not sum up your style. Try again.'))
  }, 1500)
}
const finish = (error) => {
  stopPolling()
  learnError.value = error || ''
  if (error) {
    learning.value = false
    return
  }
  router.reload({
    only: ['kit'],
    onFinish: () => {
      learning.value = false
      if (props.channel) note.value = props.kit[props.channel.field] || ''
      notify('success', 'Learned from your ' + noun.value)
    }
  })
}
const learn = () => {
  learning.value = true
  learnError.value = ''
  axios
    .post(route('social.brandKit.learn'), { channel: props.channel.key })
    .then(() => poll(props.channel.key))
    .catch((error) => {
      learning.value = false
      learnError.value = Object.values(error.response?.data?.errors || {})[0] || 'The AI could not start.'
    })
}

const close = () => {
  stopPolling()
  learning.value = false
  emit('close')
}
onBeforeUnmount(stopPolling)
</script>
<template>
  <DialogModal :show="!!channel" max-width="lg" @close="close">
    <template #header>{{ channel?.title }}</template>
    <template #body>
      <div v-if="channel" class="flex flex-col gap-s text-sm">
        <p class="text-fg-neutral-secondary">
          How your {{ noun }} are written. The {{ channel.key === 'replies' ? 'reply writer' : 'post writer' }} follows it, along with your voice.
        </p>
        <Textarea
          v-model="note"
          rows="6"
          :disabled="learning"
          :placeholder="channel.key === 'replies' ? '- One or two short sentences\n- Thanks people by name\n- No emoji' : '- Opens with a short question\n- Two or three short lines, then a call to action\n- One emoji at most, two hashtags at the end'"
          :error="!!errors[channel.field]"
          class="leading-relaxed"
        />
        <Error :message="errors[channel.field]" />

        <div class="flex items-start justify-between gap-s rounded-default bg-container-neutral px-s py-xs">
          <p class="text-xs text-fg-neutral-secondary pt-1">{{ learning ? `Reading your ${noun}…` : hint }}</p>
          <SecondaryButton size="sm" class="shrink-0" :disabled="!ai.enabled || !count || learning" :is-loading="learning" @click="learn">
            <template #icon><SparklesMini /></template>
            Learn from my {{ noun }}
          </SecondaryButton>
        </div>
        <Error :message="learnError" />
      </div>
    </template>
    <template #footer>
      <SecondaryButton :disabled="saving" @click="close">Cancel</SecondaryButton>
      <PrimaryButton :is-loading="saving" :disabled="!changed || learning" @click="submit">Save</PrimaryButton>
    </template>
  </DialogModal>
</template>
