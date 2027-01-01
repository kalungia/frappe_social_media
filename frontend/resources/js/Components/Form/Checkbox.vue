<script setup>
import { computed, onMounted, ref, watch } from 'vue'

const emit = defineEmits(['update:checked'])

const props = defineProps({
  checked: {
    type: [Array, Boolean],
    default: false
  },
  value: {
    type: [String, Number, Boolean],
    default: null
  },
  indeterminate: {
    type: Boolean,
    default: false
  }
})

const input = ref(null)

const proxyChecked = computed({
  get() {
    return props.checked
  },

  set(val) {
    emit('update:checked', val)
  }
})

const applyIndeterminate = () => {
  if (!input.value) {
    return
  }

  input.value.indeterminate = props.indeterminate
}

onMounted(applyIndeterminate)

watch(() => [props.indeterminate, props.checked], applyIndeterminate, { flush: 'post' })
</script>

<template>
  <input
    ref="input"
    v-model="proxyChecked"
    type="checkbox"
    :value="value"
    class="rounded-square w-5 h-5 border-border text-primary-500 shadow-xs cursor-pointer focus:ring-0 focus:ring-offset-0 focus-visible:shadow-focus disabled:border-border disabled:bg-container-neutral-strong disabled:cursor-not-allowed"
  />
</template>
