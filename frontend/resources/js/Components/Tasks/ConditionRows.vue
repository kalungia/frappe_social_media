<script setup>
import Select from '@/Components/Form/Select.vue'
import Input from '@/Components/Form/Input.vue'
import GhostButton from '@/Components/Button/GhostButton.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import PlusIcon from '@/Icons/PlusMini.vue'
import TrashIcon from '@/Icons/TrashMini.vue'

const props = defineProps({
  modelValue: {
    type: Array,
    required: true
  },
  fields: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['update:modelValue'])

const OPERATORS = [
  ['=', 'is'],
  ['!=', 'is not'],
  ['>', 'more than'],
  ['>=', 'at least'],
  ['<', 'less than'],
  ['<=', 'at most'],
  ['is set', 'is filled in'],
  ['is not set', 'is empty'],
  ['contains', 'contains'],
  ['in', 'is one of']
]

const update = (index, key, value) => {
  emit(
    'update:modelValue',
    props.modelValue.map((row, i) => (i === index ? { ...row, [key]: value } : row))
  )
}

const add = () => emit('update:modelValue', [...props.modelValue, { fieldname: props.fields[0]?.fieldname || '', operator: '=', value: '' }])

const remove = index => emit('update:modelValue', props.modelValue.filter((_, i) => i !== index))

const options = fieldname => {
  const field = props.fields.find(f => f.fieldname === fieldname)

  return field?.fieldtype === 'Select' && field.options ? field.options.split('\n').filter(Boolean) : null
}

const needsValue = operator => !['is set', 'is not set'].includes(operator)
</script>
<template>
  <div class="flex flex-col gap-xs">
    <div v-for="(row, index) in modelValue" :key="index" class="flex flex-wrap sm:flex-nowrap items-center gap-xs" data-condition-row>
      <span class="w-10 shrink-0 text-sm text-fg-neutral-secondary">{{ index ? 'and' : 'when' }}</span>
      <Select
        v-if="fields.length"
        :model-value="row.fieldname"
        class="sm:w-56"
        aria-label="Field"
        @update:model-value="update(index, 'fieldname', $event)"
      >
        <option v-for="field in fields" :key="field.fieldname" :value="field.fieldname">{{ field.label }}</option>
      </Select>
      <Input
        v-else
        :model-value="row.fieldname"
        placeholder="key, e.g. status"
        class="sm:w-56"
        aria-label="Key"
        @update:model-value="update(index, 'fieldname', $event)"
      />
      <Select :model-value="row.operator" class="sm:w-36" aria-label="Operator" @update:model-value="update(index, 'operator', $event)">
        <option v-for="[value, text] in OPERATORS" :key="value" :value="value">{{ text }}</option>
      </Select>
      <template v-if="needsValue(row.operator)">
        <Select
          v-if="options(row.fieldname) && row.operator !== 'in' && row.operator !== 'contains'"
          :model-value="row.value"
          class="flex-1 min-w-32"
          aria-label="Value"
          @update:model-value="update(index, 'value', $event)"
        >
          <option value="">(empty)</option>
          <option v-for="option in options(row.fieldname)" :key="option" :value="option">{{ option }}</option>
        </Select>
        <Input
          v-else
          :model-value="row.value"
          :placeholder="row.operator === 'in' ? 'A, B, C' : 'value'"
          class="flex-1 min-w-32"
          aria-label="Value"
          @update:model-value="update(index, 'value', $event)"
        />
      </template>
      <span v-else class="flex-1" />
      <PureButton v-tooltip="'Remove'" aria-label="Remove condition" @click="remove(index)">
        <template #icon>
          <TrashIcon />
        </template>
      </PureButton>
    </div>

    <div class="-ms-s">
      <GhostButton size="sm" @click="add">
        <template #icon>
          <PlusIcon class="w-4! h-4!" />
        </template>
        Add condition
      </GhostButton>
    </div>
  </div>
</template>
