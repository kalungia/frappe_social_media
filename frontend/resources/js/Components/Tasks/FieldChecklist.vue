<script setup>
import { computed, ref } from 'vue'
import Checkbox from '@/Components/Form/Checkbox.vue'
import SearchInput from '@/Components/Util/SearchInput.vue'

const props = defineProps({
  modelValue: {
    type: Array,
    required: true
  },
  fields: {
    type: Array,
    required: true
  },
  max: {
    type: Number,
    default: 0
  },
  empty: {
    type: String,
    default: 'No fields'
  }
})

const emit = defineEmits(['update:modelValue'])

const keyword = ref('')

const shown = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  const list = needle
    ? props.fields.filter(f => `${f.label} ${f.fieldname}`.toLowerCase().includes(needle))
    : props.fields
  const picked = new Set(props.modelValue)

  return [...list.filter(f => picked.has(f.fieldname)), ...list.filter(f => !picked.has(f.fieldname))]
})

const toggle = (fieldname, on) => {
  const next = props.modelValue.filter(f => f !== fieldname)

  if (on) {
    next.push(fieldname)
  }

  emit('update:modelValue', next)
}
</script>
<template>
  <div class="rounded-default border border-border">
    <div v-if="fields.length > 8" class="p-xs border-b border-border">
      <SearchInput v-model="keyword" size="sm" placeholder="Find a field" />
    </div>
    <ul v-if="shown.length" class="max-h-64 overflow-y-auto divide-y divide-border-light-neutral">
      <li v-for="field in shown" :key="field.fieldname">
        <label class="flex items-center gap-s px-s py-xs cursor-pointer hover:bg-container-neutral/60">
          <Checkbox
            :checked="modelValue.includes(field.fieldname)"
            :disabled="max > 0 && !modelValue.includes(field.fieldname) && modelValue.length >= max"
            @update:checked="toggle(field.fieldname, $event)"
          />
          <span class="flex-1 min-w-0 truncate text-sm">{{ field.label }}</span>
          <span class="shrink-0 text-xs text-fg-neutral-secondary">{{ field.fieldtype }}</span>
        </label>
      </li>
    </ul>
    <p v-else class="px-s py-xs text-sm text-fg-neutral-secondary">{{ empty }}</p>
  </div>
</template>
