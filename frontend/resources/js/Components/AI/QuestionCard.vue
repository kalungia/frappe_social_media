<script setup>
import { computed, reactive } from 'vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import Input from '@/Components/Form/Input.vue'

const props = defineProps({
  questions: {
    type: Array,
    required: true
  },
  disabled: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['answer'])

const picks = reactive(props.questions.map(() => ({ options: [], other: false, text: '' })))

const instant = computed(() => props.questions.length === 1 && !props.questions[0].multiple)

const answerOf = (index) => {
  const pick = picks[index]
  const parts = [...pick.options]
  if (pick.other && pick.text.trim()) parts.push(pick.text.trim())
  return parts.join(', ')
}

const complete = computed(() => props.questions.every((_, index) => answerOf(index)))

const choose = (index, option) => {
  const pick = picks[index]
  if (props.questions[index].multiple) {
    pick.options = pick.options.includes(option) ? pick.options.filter((item) => item !== option) : [...pick.options, option]
    return
  }
  pick.options = [option]
  pick.other = false
  if (instant.value) send()
}

const toggleOther = (index) => {
  const pick = picks[index]
  pick.other = !pick.other
  if (pick.other && !props.questions[index].multiple) pick.options = []
}

const send = () => {
  if (props.disabled || !complete.value) return
  emit('answer', props.questions.map((_, index) => answerOf(index)))
}

const skip = () => emit('answer', props.questions.map(() => ''))

const chip = (active) => [
  'rounded-full border px-s py-xxs text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-60',
  active ? 'border-primary-500 bg-primary-50 text-primary-700' : 'border-border bg-surface hover:border-border-hover-neutral'
]
</script>
<template>
  <div class="rounded-default border border-border bg-surface shadow-card p-s flex flex-col gap-s">
    <div v-for="(question, index) in questions" :key="index" class="flex flex-col gap-xs">
      <div class="font-medium text-fg-neutral-primary">{{ question.question }}</div>
      <div v-if="question.multiple" class="text-xs text-fg-neutral-secondary -mt-xxs">Pick any that fit.</div>
      <div class="flex flex-wrap gap-xs">
        <button
          v-for="option in question.options"
          :key="option"
          type="button"
          :disabled="disabled"
          :aria-pressed="picks[index].options.includes(option)"
          :class="chip(picks[index].options.includes(option))"
          @click="choose(index, option)"
        >
          {{ option }}
        </button>
        <button type="button" :disabled="disabled" :aria-pressed="picks[index].other" :class="chip(picks[index].other)" @click="toggleOther(index)">
          Other
        </button>
      </div>
      <Input
        v-if="picks[index].other"
        v-model="picks[index].text"
        type="text"
        placeholder="Your answer"
        :aria-label="`Your answer to: ${question.question}`"
        autofocus
        @keydown.enter.prevent="send"
      />
    </div>

    <div class="flex items-center justify-end gap-xs">
      <TertiaryButton size="sm" :disabled="disabled" @click="skip">Skip</TertiaryButton>
      <PrimaryButton v-if="!instant || picks[0].other" size="sm" :disabled="disabled || !complete" @click="send">Send answers</PrimaryButton>
    </div>
  </div>
</template>
