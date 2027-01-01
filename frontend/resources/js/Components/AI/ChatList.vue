<script setup>
import { ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { formatDistanceToNowStrict } from 'date-fns'
import useNotifications from '@/Composables/useNotifications'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import DangerButton from '@/Components/Button/DangerButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import Input from '@/Components/Form/Input.vue'
import ChevronDownMini from '@/Icons/ChevronDownMini.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'
import TrashMini from '@/Icons/TrashMini.vue'

const props = defineProps({
  session: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['select', 'deleted'])

const { notify } = useNotifications()

const chats = ref([])
const loading = ref(false)
const title = ref('')
const editing = ref(null)
const name = ref('')
const deleting = ref(null)

const refresh = () => {
  loading.value = true
  return axios
    .get(route('social.ai.chats'))
    .then((response) => {
      chats.value = response.data.chats
      title.value = chats.value.find((chat) => chat.id === props.session)?.title || ''
    })
    .finally(() => (loading.value = false))
}

const when = (modified) => formatDistanceToNowStrict(new Date(modified.replace(' ', 'T')), { addSuffix: true })

const startRename = (chat) => {
  editing.value = chat.id
  name.value = chat.title
}

const rename = (chat) => {
  const value = name.value.trim()
  editing.value = null
  if (!value || value === chat.title) return
  call('frappe.flow.api.set_title', { session: chat.id, title: value })
    .then((response) => {
      chat.title = response.title
      if (chat.id === props.session) title.value = response.title
    })
    .catch(() => notify('error', 'The chat could not be renamed.'))
}

const remove = () => {
  const chat = deleting.value
  deleting.value = null
  axios
    .delete(route('social.ai.deleteChat', { session: chat.id }))
    .then(() => {
      chats.value = chats.value.filter((other) => other.id !== chat.id)
      notify('success', 'Chat deleted')
      emit('deleted', chat)
    })
    .catch(() => notify('error', 'The chat could not be deleted.'))
}

watch(() => props.session, refresh, { immediate: true })

defineExpose({ refresh })
</script>
<template>
  <div class="min-w-0">
    <Dropdown placement="bottom-start" width-classes="w-80" :closeable-on-content="false" nested-poppers @open="refresh">
      <template #trigger>
        <button type="button" class="inline-flex max-w-full items-center gap-xxs rounded-default px-xs py-xxs text-sm font-medium hover:bg-container-neutral transition-colors" aria-label="Your chats">
          <span class="truncate">{{ session ? title || 'This chat' : 'New chat' }}</span>
          <ChevronDownMini class="size-4 shrink-0 text-fg-neutral-secondary" />
        </button>
      </template>
      <template #content="{ close }">
        <div class="px-s pt-s pb-xxs text-xs font-medium text-fg-neutral-secondary">Your chats</div>
        <div class="max-h-80 overflow-y-auto pb-xs">
          <div v-if="loading && !chats.length" class="px-s py-xs text-sm text-fg-neutral-secondary">Loading…</div>
          <div v-else-if="!chats.length" class="px-s py-xs text-sm text-fg-neutral-secondary">No chats yet.</div>
          <div
            v-for="chat in chats"
            :key="chat.id"
            class="group flex items-center gap-xs px-s py-xs text-sm"
            :class="chat.id === session ? 'bg-container-neutral-strong' : 'hover:bg-container-neutral'"
          >
            <Input
              v-if="editing === chat.id"
              v-model="name"
              size="sm"
              aria-label="Chat name"
              autofocus
              @keydown.enter.prevent="rename(chat)"
              @keydown.esc.stop.prevent="editing = null"
              @blur="rename(chat)"
            />
            <button v-else type="button" class="grow min-w-0 text-left" @click="close(); emit('select', chat)">
              <div class="truncate text-fg-neutral-primary">{{ chat.title }}</div>
              <div class="text-xs text-fg-neutral-secondary">{{ when(chat.modified) }}<template v-if="chat.post"> · has a draft</template></div>
            </button>
            <div v-if="editing !== chat.id" class="flex shrink-0 gap-xxs opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity">
              <PureButton v-tooltip="'Rename'" :aria-label="`Rename ${chat.title}`" @click="startRename(chat)">
                <template #icon><PencilSquareMini class="size-4" /></template>
              </PureButton>
              <PureButton v-tooltip="'Delete'" destructive-on-hover :aria-label="`Delete ${chat.title}`" @click="deleting = chat">
                <template #icon><TrashMini class="size-4" /></template>
              </PureButton>
            </div>
          </div>
        </div>
      </template>
    </Dropdown>

    <ConfirmationModal :show="!!deleting" variant="danger" @close="deleting = null">
      <template #header>Delete this chat?</template>
      <template #body>The conversation goes away for good. Drafts it wrote stay in your posts.</template>
      <template #footer>
        <SecondaryButton class="mr-xs" @click="deleting = null">Cancel</SecondaryButton>
        <DangerButton @click="remove">Delete</DangerButton>
      </template>
    </ConfirmationModal>
  </div>
</template>
