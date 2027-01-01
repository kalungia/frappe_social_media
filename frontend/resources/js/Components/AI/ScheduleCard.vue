<script setup>
import { computed } from 'vue'
import { offerLabel, parseOffer } from '@/Components/AI/scheduleTime'
import CalendarMini from '@/Icons/CalendarMini.vue'

const props = defineProps({
  call: {
    type: Object,
    required: true
  },
  disabled: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['answer', 'schedule'])

const offer = computed(() => parseOffer(props.call.args?.time))
const label = computed(() => offerLabel(offer.value))

const choose = (reply, picker) => {
  emit('answer', { answers: [reply] })
  if (picker) emit('schedule', { post: props.call.args?.post_id, ...(picker === 'offer' ? offer.value : {}) })
}

const CHIP = 'rounded-full border border-border bg-surface px-s py-xxs text-sm hover:border-border-hover-neutral transition-colors disabled:cursor-not-allowed disabled:opacity-60'
</script>
<template>
  <div class="rounded-default border border-border bg-surface shadow-card p-s flex flex-col gap-xs">
    <div class="flex items-center gap-xs font-medium text-fg-neutral-primary">
      <CalendarMini class="size-4 text-fg-neutral-secondary" />
      Schedule it for {{ label || 'later' }}?
    </div>
    <div class="flex flex-wrap gap-xs">
      <button
        v-if="offer"
        type="button"
        :disabled="disabled"
        class="rounded-full border border-primary-500 bg-primary-50 px-s py-xxs text-sm text-primary-700 hover:bg-primary-100 transition-colors disabled:cursor-not-allowed disabled:opacity-60"
        @click="choose(`The user is scheduling it for ${call.args.time}.`, 'offer')"
      >
        Schedule for {{ label }}
      </button>
      <button type="button" :disabled="disabled" :class="CHIP" @click="choose('The user is picking another time.', 'pick')">Pick a time</button>
      <button type="button" :disabled="disabled" :class="CHIP" @click="choose('Not now.')">Not now</button>
    </div>
  </div>
</template>
