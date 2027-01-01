<script setup>
import { computed, ref } from 'vue'
import { usePage, router } from '@inertiajs/vue3'
import emitter from '@/Services/emitter'
import useNotifications from '@/Composables/useNotifications'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownItem from '@/Components/Dropdown/DropdownItem.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import DangerButton from '@/Components/Button/DangerButton.vue'
import EllipsisVerticalIcon from '@/Icons/EllipsisVerticalMini.vue'
import PencilSquareIcon from '@/Icons/PencilSquareMini.vue'
import DuplicateIcon from '@/Icons/DuplicateMini.vue'
import TrashIcon from '@/Icons/TrashMini.vue'
import EyeIcon from '@/Icons/EyeMini.vue'
import CalendarIcon from '@/Icons/CalendarMini.vue'
import PaperAirplaneIcon from '@/Icons/PaperAirplaneMini.vue'
import PostQuickActions from '@/Components/Post/PostQuickActions.vue'

const props = defineProps({
  itemId: {
    type: [String, Number],
    required: true
  },
  item: {
    type: Object,
    default: null
  }
})

const quick = ref(null)

const emit = defineEmits(['onDelete'])

const confirmationDeletion = ref(false)

const filterStatus = computed(() => {
  const pageProps = usePage().props

  return Object.prototype.hasOwnProperty.call(pageProps, 'filter') ? pageProps.filter.status : null
})

const { notify } = useNotifications()

const deletePost = () => {
  router.delete(route('social.posts.delete', { post: props.itemId, status: filterStatus.value }), {
    onSuccess() {
      confirmationDeletion.value = false
      notify('success', 'Post deleted')
      emit('onDelete')
      emitter.emit('postDelete', props.itemId)
    }
  })
}

const duplicate = () => {
  router.post(
    route('social.posts.duplicate', { post: props.itemId }),
    {},
    {
      onSuccess() {
        notify('success', 'Post duplicated')
      }
    }
  )
}
</script>
<template>
  <div>
    <div class="flex flex-row items-center gap-xs">
      <Dropdown placement="bottom-end">
        <template #trigger>
          <PureButton aria-label="More actions" class="mt-1">
            <EllipsisVerticalIcon />
          </PureButton>
        </template>

        <template #content>
          <DropdownItem :href="route('social.posts.edit', { post: itemId })">
            <template #icon>
              <PencilSquareIcon />
            </template>
            Edit
          </DropdownItem>

          <template v-if="item">
            <DropdownItem as="button" @click="quick.preview()">
              <template #icon>
                <EyeIcon />
              </template>
              Preview
            </DropdownItem>

            <DropdownItem v-if="quick?.canMove" as="button" @click="quick.moveTo()">
              <template #icon>
                <CalendarIcon />
              </template>
              Move to…
            </DropdownItem>

            <DropdownItem v-if="quick?.canPostNow" as="button" @click="quick.postNow()">
              <template #icon>
                <PaperAirplaneIcon />
              </template>
              Post now
            </DropdownItem>
          </template>

          <DropdownItem as="button" @click="duplicate">
            <template #icon>
              <DuplicateIcon />
            </template>
            Duplicate
          </DropdownItem>

          <DropdownItem as="button" @click="confirmationDeletion = true">
            <template #icon>
              <TrashIcon class="text-fg-danger" />
            </template>
            Delete
          </DropdownItem>
        </template>
      </Dropdown>
    </div>

    <PostQuickActions v-if="item" ref="quick" :post="item" />

    <ConfirmationModal
      :show="confirmationDeletion"
      variant="danger"
      @close="confirmationDeletion = false"
    >
      <template #header>Delete post</template>
      <template #body>Are you sure you want to delete this post?</template>
      <template #footer>
        <TertiaryButton @click="confirmationDeletion = false">Cancel</TertiaryButton>
        <DangerButton @click="deletePost">Delete</DangerButton>
      </template>
    </ConfirmationModal>
  </div>
</template>
