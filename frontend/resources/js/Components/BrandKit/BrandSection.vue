<script setup>
import Panel from '@/Components/Surface/Panel.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'

defineProps({
  title: {
    type: String,
    required: true
  },
  description: {
    type: String,
    default: ''
  },
  editing: {
    type: Boolean,
    default: false
  },
  saving: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['edit', 'save', 'cancel'])
</script>
<template>
  <Panel>
    <template #title>{{ title }}</template>
    <template v-if="description" #description>{{ description }}</template>
    <template v-if="$slots.edit && !editing" #action>
      <SecondaryButton size="sm" @click="emit('edit')">
        <template #icon>
          <PencilSquareMini />
        </template>
        Edit
      </SecondaryButton>
    </template>

    <template v-if="editing">
      <slot name="edit" />
      <div class="flex gap-xs mt-base">
        <PrimaryButton :is-loading="saving" @click="emit('save')">Save</PrimaryButton>
        <SecondaryButton @click="emit('cancel')">Cancel</SecondaryButton>
      </div>
    </template>
    <slot v-else />
  </Panel>
</template>
