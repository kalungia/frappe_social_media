<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import debounce from 'lodash/debounce'
import Input from '@/Components/Form/Input.vue'
import MagnifyingGlassIcon from '@/Icons/MagnifyingGlassMini.vue'
import XMarkMini from '@/Icons/XMarkMini.vue'

const props = defineProps({
  modelValue: {
    type: [String, null],
    default: null
  },
  load: {
    type: Function,
    required: true
  },
  placeholder: {
    type: String,
    default: 'Search'
  },
  selectedLabel: {
    type: String,
    default: ''
  },
  clearable: {
    type: Boolean,
    default: true
  },
  error: {
    type: Boolean,
    default: false
  },
  inputLabel: {
    type: String,
    default: ''
  }
})

const emit = defineEmits(['update:modelValue', 'pick'])

const query = ref('')
const open = ref(false)
const loading = ref(false)
const items = ref([])
const active = ref(0)
const root = ref(null)

let ticket = 0

const fetch = debounce(async () => {
  const mine = ++ticket
  loading.value = true

  try {
    const result = await props.load(query.value.trim())

    if (mine === ticket) {
      items.value = result
      active.value = 0
    }
  } finally {
    if (mine === ticket) {
      loading.value = false
    }
  }
}, 200)

const show = () => {
  open.value = true
  fetch()
}

watch(query, () => {
  if (open.value) {
    fetch()
  }
})

const pick = item => {
  emit('update:modelValue', item.value)
  emit('pick', item)
  open.value = false
  query.value = ''
}

const onKey = event => {
  if (!open.value) {
    return
  }

  if (event.key === 'ArrowDown') {
    event.preventDefault()
    active.value = Math.min(active.value + 1, items.value.length - 1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    active.value = Math.max(active.value - 1, 0)
  } else if (event.key === 'Enter' && items.value[active.value]) {
    event.preventDefault()
    pick(items.value[active.value])
  } else if (event.key === 'Escape') {
    open.value = false
  }
}

const onOutside = event => {
  if (root.value && !root.value.contains(event.target)) {
    open.value = false
  }
}

watch(open, value => {
  if (value) {
    document.addEventListener('mousedown', onOutside)
  } else {
    document.removeEventListener('mousedown', onOutside)
  }
})

onBeforeUnmount(() => document.removeEventListener('mousedown', onOutside))

const shownLabel = computed(() => props.selectedLabel || props.modelValue || '')
</script>
<template>
  <div ref="root" class="relative">
    <button
      v-if="modelValue && !open"
      type="button"
      class="w-full h-9 flex items-center gap-xs rounded-default border border-border-medium-neutral bg-surface px-s text-left shadow-input hover:border-border-hover-neutral"
      :aria-label="inputLabel ? `${inputLabel}: ${shownLabel}. Change` : null"
      @click="show"
    >
      <span class="flex-1 truncate font-medium">{{ shownLabel }}</span>
      <span
        v-if="clearable"
        role="button"
        aria-label="Clear"
        class="text-fg-neutral-secondary hover:text-fg-neutral-primary"
        @click.stop="emit('update:modelValue', null)"
      >
        <XMarkMini class="size-4!" />
      </span>
    </button>

    <div v-else class="relative">
      <Input
        v-model="query"
        :placeholder="placeholder"
        :aria-label="inputLabel || placeholder"
        :error="error"
        autocomplete="off"
        class="pl-9"
        @focus="show"
        @keydown="onKey"
      />
      <MagnifyingGlassIcon class="absolute left-s top-1/2 -translate-y-1/2 size-4! text-fg-neutral-secondary pointer-events-none" />
    </div>

    <div
      v-if="open"
      class="absolute z-30 mt-xxs w-full max-h-72 overflow-y-auto rounded-default border border-border bg-surface shadow-lg"
      role="listbox"
    >
      <p v-if="loading && !items.length" class="px-s py-xs text-sm text-fg-neutral-secondary">Searching…</p>
      <p v-else-if="!items.length" class="px-s py-xs text-sm text-fg-neutral-secondary">Nothing found</p>
      <button
        v-for="(item, index) in items"
        :key="item.value"
        type="button"
        role="option"
        :aria-selected="index === active"
        class="w-full flex items-baseline justify-between gap-s px-s py-xs text-left text-sm"
        :class="index === active ? 'bg-container-neutral' : 'hover:bg-container-neutral'"
        @mouseenter="active = index"
        @click="pick(item)"
      >
        <span class="truncate font-medium">{{ item.label }}</span>
        <span v-if="item.hint" class="shrink-0 text-xs text-fg-neutral-secondary">{{ item.hint }}</span>
      </button>
    </div>
  </div>
</template>
