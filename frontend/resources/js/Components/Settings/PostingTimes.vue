<script setup>
import { computed, nextTick, ref } from 'vue'
import { useForm } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import Panel from '@/Components/Surface/Panel.vue'
import Select from '@/Components/Form/Select.vue'
import Label from '@/Components/Form/Label.vue'
import Error from '@/Components/Form/Error.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import { WEEKDAY_NAMES, longTime } from '@/Components/Calendar/calendarTime'
import PlusIcon from '@/Icons/PlusMini.vue'
import XMarkIcon from '@/Icons/XMarkMini.vue'

const props = defineProps({
  postingTimes: { type: Object, required: true },
  defaults: { type: Array, default: () => ['09:00', '12:00', '17:00'] },
  timezone: { type: String, required: true },
  timezoneList: { type: Object, default: () => ({}) },
  timeFormat: { type: Number, default: 12 }
})

const { notify } = useNotifications()

const form = useForm({
  posting_times: Object.fromEntries(WEEKDAY_NAMES.map(day => [day, [...(props.postingTimes[day] || [])]])),
  timezone: props.timezone
})

const adding = ref(null)
const draft = ref('')
const inputs = ref({})

const total = computed(() => WEEKDAY_NAMES.reduce((sum, day) => sum + form.posting_times[day].length, 0))

const startAdding = async day => {
  adding.value = day
  const last = form.posting_times[day][form.posting_times[day].length - 1]
  draft.value = last ? `${String(Math.min(23, Number(last.slice(0, 2)) + 2)).padStart(2, '0')}:00` : '09:00'
  await nextTick()
  inputs.value[day]?.focus()
}

const add = day => {
  const value = (draft.value || '').slice(0, 5)
  if (/^\d{2}:\d{2}$/.test(value) && !form.posting_times[day].includes(value)) {
    form.posting_times[day] = [...form.posting_times[day], value].sort()
  }
  adding.value = null
}

const remove = (day, time) => {
  form.posting_times[day] = form.posting_times[day].filter(item => item !== time)
}

const copyMonday = () => {
  WEEKDAY_NAMES.forEach(day => (form.posting_times[day] = [...form.posting_times.Monday]))
}

const reset = () => {
  WEEKDAY_NAMES.forEach(day => (form.posting_times[day] = [...props.defaults]))
}

const save = () => {
  form.put(route('social.settings.postingTimes'), {
    preserveScroll: true,
    onSuccess: () => notify('success', 'Posting times saved')
  })
}
</script>
<template>
  <Panel id="posting-times">
    <template #title>Posting times</template>
    <template #description>
      The times your posts go out by default. They show as open slots on the calendar, and Add to
      queue takes the next one that's free. With none at all, 9:00, 12:00 and 17:00 are used.
    </template>

    <div class="flex flex-col gap-base">
      <div class="flex flex-wrap items-end gap-s">
        <div class="min-w-64 max-w-sm flex-1">
          <Label for="posting_timezone">Time zone</Label>
          <Select id="posting_timezone" v-model="form.timezone" class="mt-xs">
            <optgroup v-for="(list, groupName) in timezoneList" :key="groupName" :label="groupName">
              <option v-for="(timezoneName, timezoneCode) in list" :key="timezoneCode" :value="timezoneCode">
                {{ timezoneName }}
              </option>
            </optgroup>
          </Select>
          <Error :message="form.errors.timezone" />
        </div>
        <div class="ms-auto flex items-center gap-xs">
          <SecondaryButton size="sm" data-copy-monday @click="copyMonday">Copy Monday to all days</SecondaryButton>
          <SecondaryButton size="sm" @click="reset">Reset to 9, 12, 5</SecondaryButton>
        </div>
      </div>

      <div class="divide-y divide-border rounded-lg border border-border" data-posting-grid>
        <div
          v-for="day in WEEKDAY_NAMES"
          :key="day"
          class="flex flex-wrap items-center gap-s px-s py-xs"
          :data-weekday="day"
        >
          <div class="w-24 shrink-0 text-sm font-medium">{{ day }}</div>

          <div class="flex flex-1 flex-wrap items-center gap-xs">
            <span
              v-for="time in form.posting_times[day]"
              :key="time"
              class="inline-flex h-7 items-center gap-1 rounded-full border border-border bg-surface ps-2.5 pe-1 text-sm tabular-nums"
            >
              {{ longTime(time, timeFormat) }}
              <button
                type="button"
                :aria-label="`Remove ${time} on ${day}`"
                class="inline-flex size-5 items-center justify-center rounded-full text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-danger"
                @click="remove(day, time)"
              >
                <XMarkIcon class="size-3.5!" />
              </button>
            </span>

            <form v-if="adding === day" class="inline-flex items-center gap-1" @submit.prevent="add(day)">
              <input
                :ref="element => (inputs[day] = element)"
                v-model="draft"
                type="time"
                step="300"
                class="h-7 rounded-full border border-primary-500 bg-surface px-2 text-sm focus:outline-hidden"
                @keydown.esc.prevent="adding = null"
              />
              <button type="submit" class="h-7 rounded-full bg-primary-500 px-2.5 text-xs font-medium text-primary-context">Add</button>
              <button type="button" class="h-7 rounded-full px-2 text-xs text-fg-neutral-secondary hover:bg-container-neutral" @click="adding = null">Cancel</button>
            </form>
            <button
              v-else
              type="button"
              :aria-label="`Add a time on ${day}`"
              class="inline-flex size-7 items-center justify-center rounded-full border border-dashed border-border-medium-neutral text-fg-neutral-secondary hover:border-primary-500 hover:text-primary-500"
              @click="startAdding(day)"
            >
              <PlusIcon class="size-4!" />
            </button>

            <span v-if="!form.posting_times[day].length && adding !== day" class="text-xs text-fg-neutral-secondary">No posting times</span>
          </div>
        </div>
      </div>

      <p v-if="!total" class="text-xs text-fg-warning">With no times on any day, 9:00, 12:00 and 17:00 are used every day.</p>
      <Error :message="form.errors.posting_times" />

      <div>
        <PrimaryButton :is-loading="form.processing" :disabled="form.processing || !form.isDirty" @click="save">Save posting times</PrimaryButton>
      </div>
    </div>
  </Panel>
</template>
