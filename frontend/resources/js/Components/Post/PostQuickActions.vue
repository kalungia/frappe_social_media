<script setup>
import { computed, inject, reactive, ref } from 'vue'
import { router, usePage } from '@inertiajs/vue3'
import emitter from '@/Services/emitter'
import useNotifications from '@/Composables/useNotifications'
import DialogModal from '@/Components/Modal/DialogModal.vue'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import PickTime from '@/Components/Package/PickTime.vue'
import PostStatus from '@/Components/Post/PostStatus.vue'
import PostPreviewProviders from '@/Components/Post/PostPreviewProviders.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import DangerButton from '@/Components/Button/DangerButton.vue'

const props = defineProps({
  post: {
    type: Object,
    required: true
  }
})

const emit = defineEmits(['deleted'])

const { notify } = useNotifications()

const calendar = inject('calendarDragDrop', null)

const MOVABLE = ['DRAFT', 'SCHEDULED']

const canEdit = computed(() => !['PUBLISHED', 'PUBLISHING'].includes(props.post.status))
const canMove = computed(() => MOVABLE.includes(props.post.status))
const canPostNow = computed(
  () => ['DRAFT', 'SCHEDULED', 'FAILED'].includes(props.post.status) && props.post.accounts.length > 0
)

const used = reactive({ preview: false, picker: false, now: false, delete: false })

const reloadPosts = () => router.reload({ only: ['posts'], preserveScroll: true })

const failed = (error, fallback) => {
  const data = error.response?.data
  notify('error', error.response?.status === 422 ? data.errors : data?.message || fallback)
}

const edit = () => router.visit(route('social.posts.edit', { post: props.post.id }))

const previewing = ref(false)
const preview = () => (used.preview = previewing.value = true)

const duplicate = () =>
  router.post(
    route('social.posts.duplicate', { post: props.post.id }),
    { open: 'edit' },
    { onSuccess: () => notify('success', 'Post duplicated. Pick a time for the copy.') }
  )

const picking = ref(false)
const moveTo = () => (used.picker = picking.value = true)

const moved = ({ date, time }) => {
  picking.value = false

  if (calendar) {
    calendar.move(props.post, { date, time })?.then(reloadPosts)
    return
  }

  axios
    .patch(route('social.posts.scheduledAt', { post: props.post.id }), { date, time })
    .then(({ data }) => {
      notify('success', `Moved to ${data.scheduled_at.human}`)
      reloadPosts()
    })
    .catch(error => failed(error, 'The post could not be moved.'))
}

const confirmingNow = ref(false)
const posting = ref(false)
const postNow = () => (used.now = confirmingNow.value = true)

const sendNow = () => {
  posting.value = true
  axios
    .post(route('social.posts.schedule', { post: props.post.id }), { postNow: true })
    .then(({ data }) => {
      confirmingNow.value = false
      notify('success', typeof data === 'string' ? data : 'The post is on its way.')
      reloadPosts()
    })
    .catch(error => failed(error, 'The post could not be sent.'))
    .finally(() => (posting.value = false))
}

const confirmingDelete = ref(false)
const deleting = ref(false)
const remove = () => (used.delete = confirmingDelete.value = true)

const filterStatus = computed(() => usePage().props.filter?.status ?? null)

const destroy = () =>
  router.delete(route('social.posts.delete', { post: props.post.id, status: filterStatus.value }), {
    preserveScroll: true,
    preserveState: true,
    onStart: () => (deleting.value = true),
    onSuccess: () => {
      confirmingDelete.value = false
      notify('success', 'Post deleted')
      emit('deleted')
      emitter.emit('postDelete', props.post.id)
    },
    onFinish: () => (deleting.value = false)
  })

defineExpose({ canEdit, canMove, canPostNow, edit, preview, duplicate, moveTo, postNow, remove })
</script>
<template>
  <DialogModal v-if="used.preview" :show="previewing" :scrollable-body="true" @close="previewing = false">
    <template #body>
      <PostStatus :value="post.status" class="mb-base" />
      <PostPreviewProviders v-if="previewing" :accounts="post.accounts" :versions="post.versions" />
    </template>
    <template #footer>
      <SecondaryButton @click="previewing = false">Close</SecondaryButton>
      <PrimaryButton v-if="canEdit" class="ms-xs" @click="edit">Edit</PrimaryButton>
    </template>
  </DialogModal>

  <PickTime
    v-if="used.picker"
    :show="picking"
    :date="post.scheduled_at?.date || ''"
    :time="post.scheduled_at?.time || ''"
    @close="picking = false"
    @update="moved"
  />

  <ConfirmationModal v-if="used.now" :show="confirmingNow" @close="confirmingNow = false">
    <template #header>Post it now?</template>
    <template #body>
      This post goes out right away to:
      <div class="mt-s flex flex-wrap items-center gap-xs">
        <Badge v-for="account in post.accounts" :key="account.id">
          <ProviderIcon :provider="account.provider" class="w-4! h-4! mr-xs" />
          {{ account.name }}
        </Badge>
      </div>
    </template>
    <template #footer>
      <TertiaryButton :disabled="posting" @click="confirmingNow = false">Cancel</TertiaryButton>
      <PrimaryButton :is-loading="posting" :disabled="posting" @click="sendNow">Post now</PrimaryButton>
    </template>
  </ConfirmationModal>

  <ConfirmationModal v-if="used.delete" :show="confirmingDelete" variant="danger" @close="confirmingDelete = false">
    <template #header>Delete post</template>
    <template #body>Are you sure you want to delete this post?</template>
    <template #footer>
      <TertiaryButton :disabled="deleting" @click="confirmingDelete = false">Cancel</TertiaryButton>
      <DangerButton :is-loading="deleting" :disabled="deleting" @click="destroy">Delete</DangerButton>
    </template>
  </ConfirmationModal>
</template>
