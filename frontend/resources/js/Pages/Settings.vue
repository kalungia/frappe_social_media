<script setup>
import AdminLayout from '@/Layouts/Admin.vue'
import { Head, useForm } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Panel from '@/Components/Surface/Panel.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import Input from '@/Components/Form/Input.vue'
import Error from '@/Components/Form/Error.vue'
import Label from '@/Components/Form/Label.vue'
import HorizontalGroup from '@/Components/Layout/HorizontalGroup.vue'
import PostingTimes from '@/Components/Settings/PostingTimes.vue'
import useSettings from '@/Composables/useSettings'

defineOptions({ layout: AdminLayout })

const props = defineProps({
  settings: { type: Object, required: true },
  posting_times: { type: Object, required: true },
  posting_times_default: { type: Array, default: () => ['09:00', '12:00', '17:00'] },
  timezone: { type: String, default: 'UTC' },
  timezoneList: { type: Object, default: () => ({}) }
})

const { timeFormat } = useSettings()

const form = useForm({ ...props.settings })

const { notify } = useNotifications()

const save = () => {
  form.put(route('social.settings.update'), {
    onSuccess() {
      notify('success', 'Settings have been saved')
    }
  })
}
</script>
<template>
  <Head title="Settings" />

  <PageHeader title="Settings" />

  <div class="w-full mx-auto row-px row-py">
    <div class="w-full flex flex-col gap-base">
      <PostingTimes
        :posting-times="posting_times"
        :defaults="posting_times_default"
        :timezone="timezone"
        :timezone-list="timezoneList"
        :time-format="Number(timeFormat) || 12"
      />

      <Panel>
        <template #title>Notifications</template>
        <template #description>
          This email will receive notifications of lost account connections.
        </template>

        <HorizontalGroup>
          <template #title>
            <Label for="admin_email">Email</Label>
          </template>

          <Input
            id="admin_email"
            v-model="form.admin_email"
            type="email"
            :error="form.errors.admin_email !== undefined"
          />

          <template #footer>
            <Error :message="form.errors.admin_email" />
          </template>
        </HorizontalGroup>
      </Panel>
    </div>

    <PrimaryButton class="mt-base" @click="save">Save notification settings</PrimaryButton>
  </div>
</template>
