<script setup>
import { ref } from 'vue'
import { router } from '@inertiajs/vue3'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownItem from '@/Components/Dropdown/DropdownItem.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import DangerButton from '@/Components/Button/DangerButton.vue'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import useNotifications from '@/Composables/useNotifications'
import EllipsisHorizontalIcon from '@/Icons/EllipsisHorizontalMini.vue'
import PencilSquareIcon from '@/Icons/PencilSquareMini.vue'
import DuplicateIcon from '@/Icons/DuplicateMini.vue'
import PlayIcon from '@/Icons/PlayMini.vue'
import StopIcon from '@/Icons/StopMini.vue'
import TrashIcon from '@/Icons/TrashMini.vue'

const props = defineProps({
  task: {
    type: Object,
    required: true
  }
})

const { notify } = useNotifications()

const post = (name, success) =>
  router.post(route(name, { task: props.task.id }), {}, { preserveScroll: true, onSuccess: success })

const toggle = () => post('social.tasks.toggle')
const runNow = () => post('social.tasks.run')
const duplicate = () => post('social.tasks.duplicate')

const confirming = ref(false)
const deleting = ref(false)

const destroy = () =>
  router.delete(route('social.tasks.delete', { task: props.task.id }), {
    onStart: () => (deleting.value = true),
    onFinish: () => (deleting.value = false),
    onSuccess: () => {
      confirming.value = false
      notify('success', 'Task deleted')
    }
  })
</script>
<template>
  <Dropdown placement="bottom-end" width-classes="w-48">
    <template #trigger>
      <PureButton :aria-label="`Actions for ${task.task_name}`" class="p-1! rounded-square!" data-task-menu>
        <template #icon>
          <EllipsisHorizontalIcon />
        </template>
      </PureButton>
    </template>
    <template #content>
      <DropdownItem :href="route('social.tasks.edit', { task: task.id })">
        <template #icon>
          <PencilSquareIcon />
        </template>
        Edit
      </DropdownItem>
      <DropdownItem as="button" :disabled="!task.enabled" @click="runNow">
        <template #icon>
          <PlayIcon />
        </template>
        Run now
      </DropdownItem>
      <DropdownItem as="button" @click="toggle">
        <template #icon>
          <StopIcon v-if="task.enabled" />
          <PlayIcon v-else />
        </template>
        {{ task.enabled ? 'Pause' : 'Turn on' }}
      </DropdownItem>
      <DropdownItem as="button" @click="duplicate">
        <template #icon>
          <DuplicateIcon />
        </template>
        Duplicate
      </DropdownItem>
      <DropdownItem as="button" @click="confirming = true">
        <template #icon>
          <TrashIcon class="text-fg-danger" />
        </template>
        Delete
      </DropdownItem>
    </template>
  </Dropdown>

  <ConfirmationModal :show="confirming" variant="danger" @close="confirming = false">
    <template #header>Delete task</template>
    <template #body>
      Delete “{{ task.task_name }}” and its run history? The posts it made stay.
    </template>
    <template #footer>
      <TertiaryButton :disabled="deleting" @click="confirming = false">Cancel</TertiaryButton>
      <DangerButton :is-loading="deleting" :disabled="deleting" @click="destroy">Delete</DangerButton>
    </template>
  </ConfirmationModal>
</template>
