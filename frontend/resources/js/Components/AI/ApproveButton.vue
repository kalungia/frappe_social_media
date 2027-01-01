<script setup>
import { computed, ref } from 'vue'
import useNotifications from '@/Composables/useNotifications'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownItem from '@/Components/Dropdown/DropdownItem.vue'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import PickTime from '@/Components/Package/PickTime.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import ChevronDownMini from '@/Icons/ChevronDownMini.vue'
import PaperAirplaneMini from '@/Icons/PaperAirplaneMini.vue'
import CalendarMini from '@/Icons/CalendarMini.vue'
import QueueListMini from '@/Icons/QueueListMini.vue'
import CircleLoading from '@/Icons/CircleLoading.vue'

const props = defineProps({
  post: {
    type: Object,
    required: true
  }
})

const emit = defineEmits(['done'])

const { notify } = useNotifications()

const busy = ref(false)
const picker = ref(false)
const pick = ref({ date: '', time: '' })
const confirmNow = ref(false)

const editable = computed(() => ['DRAFT', 'FAILED', 'SCHEDULED'].includes(props.post.status) && props.post.accounts.length)

const fail = (error) => {
  const data = error.response?.data
  notify('error', error.response?.status === 422 ? data.errors : data?.message || 'That did not work. Try again.')
}

const run = (request) => {
  busy.value = true
  return request()
    .then((message) => {
      notify('success', message)
      emit('done')
    })
    .catch(fail)
    .finally(() => (busy.value = false))
}

const scheduleAt = ({ date, time }) =>
  run(async () => {
    await axios.patch(route('social.posts.scheduledAt', { post: props.post.id }), { date, time })
    return (await axios.post(route('social.posts.schedule', { post: props.post.id }), { postNow: false })).data
  })

const postNow = () => {
  confirmNow.value = false
  run(async () => (await axios.post(route('social.posts.schedule', { post: props.post.id }), { postNow: true })).data)
}

const addToQueue = () =>
  run(async () => {
    const { date, time } = (await axios.get(route('social.ai.nextTime'))).data
    if (!date) throw { response: { data: { message: 'There is no open time in the next two weeks. Pick a time instead.' } } }
    await axios.patch(route('social.posts.scheduledAt', { post: props.post.id }), { date, time })
    return (await axios.post(route('social.posts.schedule', { post: props.post.id }), { postNow: false })).data
  })

const openPicker = (time = null) => {
  pick.value = time?.date ? time : { date: props.post.scheduled_at?.date || '', time: props.post.scheduled_at?.time || '' }
  picker.value = true
}

defineExpose({ openPicker })
</script>
<template>
  <div class="inline-flex" role="group">
    <PrimaryButton size="md" :disabled="!editable || busy" class="rounded-e-none!" @click="openPicker()">
      <template v-if="busy" #icon>
        <span class="inline-flex size-4 animate-spin [&>svg]:size-full"><CircleLoading /></span>
      </template>
      Approve
    </PrimaryButton>
    <Dropdown placement="bottom-end" width-classes="w-52">
      <template #trigger>
        <PrimaryButton size="md" :disabled="!editable || busy" aria-label="More ways to approve" class="rounded-s-none! border-s! border-s-primary-context/30! px-xs!">
          <template #icon><ChevronDownMini /></template>
        </PrimaryButton>
      </template>
      <template #content>
        <DropdownItem as="button" @click="confirmNow = true">
          <template #icon><PaperAirplaneMini /></template>
          Post now
        </DropdownItem>
        <DropdownItem as="button" @click="openPicker()">
          <template #icon><CalendarMini /></template>
          Schedule…
        </DropdownItem>
        <DropdownItem as="button" @click="addToQueue">
          <template #icon><QueueListMini /></template>
          Add to queue
        </DropdownItem>
      </template>
    </Dropdown>

    <PickTime :show="picker" :date="pick.date" :time="pick.time" @close="picker = false" @update="scheduleAt" />

    <ConfirmationModal :show="confirmNow" @close="confirmNow = false">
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
        <TertiaryButton @click="confirmNow = false">Cancel</TertiaryButton>
        <PrimaryButton :disabled="busy" @click="postNow">Post now</PrimaryButton>
      </template>
    </ConfirmationModal>
  </div>
</template>
