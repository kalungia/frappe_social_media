<script setup>
import { computed, ref, watch } from 'vue'
import { Head, Link, router } from '@inertiajs/vue3'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Panel from '@/Components/Surface/Panel.vue'
import Input from '@/Components/Form/Input.vue'
import Select from '@/Components/Form/Select.vue'
import Textarea from '@/Components/Form/Textarea.vue'
import Checkbox from '@/Components/Form/Checkbox.vue'
import Switch from '@/Components/Form/Switch.vue'
import Label from '@/Components/Form/Label.vue'
import Error from '@/Components/Form/Error.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import GhostButton from '@/Components/Button/GhostButton.vue'
import Alert from '@/Components/Util/Alert.vue'
import ClipboardCard from '@/Components/Util/ClipboardCard.vue'
import AccountPicker from '@/Components/Account/AccountPicker.vue'
import TagSelectList from '@/Components/Tag/TagSelectList.vue'
import SearchPicker from '@/Components/Tasks/SearchPicker.vue'
import FieldChecklist from '@/Components/Tasks/FieldChecklist.vue'
import ConditionRows from '@/Components/Tasks/ConditionRows.vue'
import TryIt from '@/Components/Tasks/TryIt.vue'
import { WEEKDAYS, article, outputSentence, triggerSentence } from '@/Composables/useTaskSummary'
import useNotifications from '@/Composables/useNotifications'
import DocumentTextIcon from '@/Icons/DocumentText.vue'
import CalendarIcon from '@/Icons/CalendarMini.vue'
import QueueListIcon from '@/Icons/QueueListMini.vue'
import LinkIcon from '@/Icons/LinkMini.vue'
import ChevronLeftIcon from '@/Icons/ChevronLeftMini.vue'
import ChevronRightIcon from '@/Icons/ChevronRightMini.vue'
import XMarkMini from '@/Icons/XMarkMini.vue'

const props = defineProps({
  task: { type: Object, required: true },
  fields: { type: [Object, null], default: null },
  accounts: { type: Array, required: true },
  tags: { type: Array, required: true },
  users: { type: Array, required: true },
  webhook: { type: [Object, null], default: null },
  ai_enabled: { type: Boolean, default: false }
})

const { notify } = useNotifications()

const form = ref(JSON.parse(JSON.stringify(props.task)))
const meta = ref(props.fields)

const STEPS = ['When', 'Which records', 'What to write', 'Where & when', 'Limits']
const step = ref(0)

const TRIGGERS = [
  { value: 'Record event', title: 'Something happens to a record', text: 'Created, updated, submitted… on any DocType', icon: DocumentTextIcon },
  { value: 'Schedule', title: 'On a schedule', text: 'Every day, chosen weekdays or monthly', icon: CalendarIcon },
  { value: 'Feed', title: 'A feed has a new item', text: 'RSS, Atom or a JSON link outside your site', icon: QueueListIcon },
  { value: 'Webhook', title: 'Another system calls in', text: 'A private link that takes JSON', icon: LinkIcon }
]

const EVENTS = [
  ['Created', 'is created'],
  ['Updated', 'is updated'],
  ['Field changes', 'has chosen fields change'],
  ['Submitted', 'is submitted'],
  ['Cancelled', 'is cancelled'],
  ['Deleted', 'is deleted']
]

const OUTPUTS = [
  { value: 'Draft', title: 'Draft for approval', text: 'It waits in Posts for someone to check it.' },
  { value: 'Schedule', title: 'Schedule it', text: 'Goes out at a time worked out below.' },
  { value: 'Post now', title: 'Post right away', text: 'Published the moment it is written.' }
]

const isRecord = computed(() => form.value.trigger_type === 'Record event')
const usesRecords = computed(() => isRecord.value || (form.value.trigger_type === 'Schedule' && form.value.pick_records))
const fieldList = computed(() => (usesRecords.value && meta.value ? meta.value.fields : []))
const labels = computed(() => Object.fromEntries(fieldList.value.map(f => [f.fieldname, f.label])))
const valueFields = computed(() => fieldList.value.filter(f => !['Table', 'Table MultiSelect', 'Attach Image', 'Attach'].includes(f.fieldtype)))
const imageFields = computed(() => fieldList.value.filter(f => ['Attach Image', 'Attach'].includes(f.fieldtype)))
const dateFields = computed(() => fieldList.value.filter(f => ['Date', 'Datetime'].includes(f.fieldtype)))
const tableFields = computed(() => fieldList.value.filter(f => ['Table', 'Table MultiSelect'].includes(f.fieldtype)))

const sentence = computed(() => triggerSentence(form.value, labels.value))
const output = computed(() => outputSentence(form.value, labels.value))

const loadDoctypes = query =>
  axios.get(route('social.tasks.doctypes'), { params: { q: query } }).then(response =>
    response.data.map(row => ({ value: row.name, label: row.name, hint: row.module }))
  )

watch(
  () => form.value.ref_doctype,
  (doctype, before) => {
    if (!doctype) {
      meta.value = null
      return
    }

    if (meta.value?.doctype === doctype) {
      return
    }

    axios.get(route('social.tasks.fields', { doctype })).then(response => {
      meta.value = response.data

      if (before !== undefined && before !== doctype) {
        const known = new Set(response.data.fields.map(f => f.fieldname))
        form.value.conditions = form.value.conditions.filter(row => known.has(row.fieldname))
        form.value.include_fields = []
        form.value.image_fields = (response.data.fields || []).filter(f => f.fieldtype === 'Attach Image').map(f => f.fieldname).slice(0, 1)
        form.value.watch_fields = []
        form.value.records = []
        form.value.date_field = dateFields.value[0]?.fieldname || null
      }
    })
  }
)

const loadRecords = query =>
  axios
    .get(route('social.tasks.records', { doctype: form.value.ref_doctype }), { params: { q: query } })
    .then(response => response.data.map(row => ({ value: row.name, label: row.title, hint: row.title !== row.name ? row.name : '' })))

const recordLabels = ref({})
const addRecord = item => {
  recordLabels.value[item.value] = item.label

  if (!form.value.records.includes(item.value)) {
    form.value.records = [...form.value.records, item.value]
  }
}

const DAY_SHORT = { mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu', fri: 'Fri', sat: 'Sat', sun: 'Sun' }
const days = computed(() => (form.value.weekdays || '').split(',').filter(Boolean))
const toggleDay = day => {
  const next = days.value.includes(day) ? days.value.filter(d => d !== day) : [...days.value, day]
  form.value.weekdays = WEEKDAYS.filter(d => next.includes(d)).join(',')
}

const keysText = (field) => computed({
  get: () => (form.value[field] || []).join(', '),
  set: value => (form.value[field] = value.split(',').map(v => v.trim()).filter(Boolean))
})
const includeKeys = keysText('include_fields')
const imageKeys = keysText('image_fields')

const defaultsLabel = computed(() => (meta.value?.defaults || []).map(f => labels.value[f] || f).join(', '))

const insert = text => {
  form.value.template = `${form.value.template || ''}${form.value.template && !form.value.template.endsWith('\n') && !form.value.template.endsWith(' ') ? ' ' : ''}${text}`
}

const templateFields = computed(() => {
  if (usesRecords.value) {
    const chosen = form.value.include_fields.length ? form.value.include_fields : meta.value?.defaults || []
    return chosen.map(f => ({ label: labels.value[f] || f, text: `{{ doc.${f} }}` }))
  }

  if (form.value.trigger_type === 'Feed') {
    return ['title', 'summary', 'link'].map(k => ({ label: k, text: `{{ item.${k} }}` }))
  }

  if (form.value.trigger_type === 'Webhook') {
    return form.value.include_fields.map(k => ({ label: k, text: `{{ item.${k} }}` }))
  }

  return []
})

const toggleUser = (id, on) => {
  form.value.notify_users = on ? [...form.value.notify_users, id] : form.value.notify_users.filter(u => u !== id)
}

const saving = ref(false)
const errors = ref({})

const save = async () => {
  saving.value = true
  errors.value = {}

  try {
    const response = form.value.id
      ? await axios.put(route('social.tasks.update', { task: form.value.id }), { task: form.value })
      : await axios.post(route('social.tasks.store'), { task: form.value })
    notify('success', form.value.id ? 'Task saved' : 'Task created')
    router.visit(response.data.url)
  } catch (e) {
    const found = e.response?.data?.errors || {}
    errors.value = Object.fromEntries(Object.entries(found).map(([k, v]) => [k, Array.isArray(v) ? v[0] : v]))

    if (!Object.keys(errors.value).length) {
      errors.value = { task: e.response?.data?.message || 'The task could not be saved.' }
    }

    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  saving.value = false
}

const cancelUrl = computed(() => (form.value.id ? route('social.tasks.show', { task: form.value.id }) : route('social.tasks.index')))
const stepDone = index => index < step.value
</script>
<template>
  <Head :title="form.id ? `Edit ${task.task_name}` : 'New task'" />

  <PageHeader :title="form.id ? 'Edit task' : 'New task'">
    <div class="flex items-center gap-xs">
      <SecondaryButton :href="cancelUrl" size="sm">Cancel</SecondaryButton>
      <PrimaryButton size="sm" :is-loading="saving" :disabled="saving" data-save-task @click="save">
        {{ form.id ? 'Save' : 'Create task' }}
      </PrimaryButton>
    </div>
  </PageHeader>

  <div class="w-full max-w-6xl mx-auto row-px row-py">
    <div class="grid gap-base xl:grid-cols-[minmax(0,1fr)_24rem] items-start">
      <div class="flex flex-col gap-base min-w-0">
        <Alert v-if="errors.task" variant="error" :closeable="false">{{ errors.task }}</Alert>

        <Panel>
          <div class="flex flex-col gap-s">
            <div>
              <Input
                v-model="form.task_name"
                placeholder="Name this task, e.g. Back in stock"
                aria-label="Task name"
                maxlength="140"
                :error="!!errors.task_name"
                class="text-lg! font-medium h-11!"
              />
              <Error :message="errors.task_name" />
            </div>
            <div class="rounded-default bg-container-accent/60 px-s py-xs text-sm leading-relaxed" data-task-sentence>
              <span class="font-medium text-fg-neutral-primary">{{ sentence }}</span>
              <span class="text-fg-neutral-secondary"> → </span>
              <span class="text-fg-neutral-primary">{{ form.use_ai && ai_enabled ? 'AI writes a post' : 'the template fills a post' }}</span>
              <span class="text-fg-neutral-secondary"> → </span>
              <span class="font-medium text-fg-neutral-primary">{{ output }}</span>
            </div>
          </div>
        </Panel>

        <nav aria-label="Steps" class="flex flex-wrap gap-xs">
          <button
            v-for="(name, index) in STEPS"
            :key="name"
            type="button"
            class="inline-flex items-center gap-xs rounded-full border px-s h-8 text-sm transition-colors"
            :class="
              index === step
                ? 'border-primary-500 bg-primary-500 text-white'
                : 'border-border bg-surface text-fg-neutral-secondary hover:text-fg-neutral-primary hover:border-border-hover-neutral'
            "
            :aria-current="index === step ? 'step' : null"
            :data-step="index"
            @click="step = index"
          >
            <span
              class="inline-flex size-5 items-center justify-center rounded-full text-xs font-semibold"
              :class="index === step ? 'bg-white/20' : stepDone(index) ? 'bg-container-success text-fg-success' : 'bg-container-neutral'"
            >{{ index + 1 }}</span>
            {{ name }}
          </button>
        </nav>

        <Panel v-show="step === 0">
          <template #title>When does it run?</template>

          <div class="grid gap-xs sm:grid-cols-2">
            <button
              v-for="trigger in TRIGGERS"
              :key="trigger.value"
              type="button"
              class="flex items-start gap-s rounded-default border p-s text-left transition-colors"
              :class="form.trigger_type === trigger.value ? 'border-primary-500 bg-primary-500/5 ring-1 ring-primary-500' : 'border-border hover:border-border-hover-neutral'"
              :aria-pressed="form.trigger_type === trigger.value"
              @click="form.trigger_type = trigger.value"
            >
              <span class="mt-0.5 inline-flex size-8 shrink-0 items-center justify-center rounded-square bg-container-accent text-fg-accent">
                <component :is="trigger.icon" />
              </span>
              <span>
                <span class="block font-medium">{{ trigger.title }}</span>
                <span class="block text-sm text-fg-neutral-secondary">{{ trigger.text }}</span>
              </span>
            </button>
          </div>

          <div v-if="isRecord" class="mt-base flex flex-col gap-base">
            <div>
              <Label class="mb-xxs">Kind of record (DocType)</Label>
              <SearchPicker
                v-model="form.ref_doctype"
                :load="loadDoctypes"
                :clearable="false"
                placeholder="Search DocTypes, e.g. Item, Bin, Note"
                input-label="DocType"
                data-doctype-picker
              />
            </div>
            <div v-if="form.ref_doctype">
              <Label class="mb-xxs">When {{ article(form.ref_doctype) }} {{ form.ref_doctype }}…</Label>
              <div class="flex flex-wrap gap-xs">
                <button
                  v-for="[value, text] in EVENTS"
                  :key="value"
                  type="button"
                  :disabled="['Submitted', 'Cancelled'].includes(value) && meta && !meta.submittable"
                  class="h-8 rounded-full border px-s text-sm transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                  :class="form.event === value ? 'border-primary-500 bg-primary-500 text-white' : 'border-border hover:border-border-hover-neutral'"
                  @click="form.event = value"
                >
                  {{ text }}
                </button>
              </div>
            </div>
            <div v-if="form.ref_doctype && form.event === 'Field changes'">
              <Label class="mb-xxs">Fields to watch</Label>
              <FieldChecklist v-model="form.watch_fields" :fields="valueFields" />
            </div>
          </div>

          <div v-else-if="form.trigger_type === 'Schedule'" class="mt-base flex flex-col gap-base">
            <div class="grid gap-s sm:grid-cols-3">
              <div>
                <Label class="mb-xxs">How often</Label>
                <Select v-model="form.frequency">
                  <option value="Daily">Every day</option>
                  <option value="Weekly">Weekly, on chosen days</option>
                  <option value="Monthly">Monthly</option>
                  <option value="Cron">Custom (cron)</option>
                </Select>
              </div>
              <div v-if="form.frequency !== 'Cron'">
                <Label class="mb-xxs">At</Label>
                <Input v-model="form.run_time" type="time" />
              </div>
              <div v-if="form.frequency === 'Monthly'">
                <Label class="mb-xxs">Day of the month</Label>
                <Input v-model="form.month_day" type="number" min="1" max="28" />
              </div>
              <div v-if="form.frequency === 'Cron'" class="sm:col-span-2">
                <Label class="mb-xxs">Cron expression</Label>
                <Input v-model="form.cron" placeholder="30 9 * * mon-fri" class="font-mono" />
              </div>
            </div>
            <div v-if="form.frequency === 'Weekly'" class="flex flex-wrap gap-xs" role="group" aria-label="Weekdays">
              <button
                v-for="day in WEEKDAYS"
                :key="day"
                type="button"
                class="h-8 w-12 rounded-full border text-sm"
                :class="days.includes(day) ? 'border-primary-500 bg-primary-500 text-white' : 'border-border hover:border-border-hover-neutral'"
                :aria-pressed="days.includes(day)"
                @click="toggleDay(day)"
              >
                {{ DAY_SHORT[day] }}
              </button>
            </div>
            <div class="rounded-default border border-border p-s flex flex-col gap-s">
              <Label wraps-control>
                <Checkbox :checked="!!form.pick_records" @update:checked="form.pick_records = $event ? 1 : 0" />
                Each run, pick records to write about
              </Label>
              <template v-if="form.pick_records">
                <div class="grid gap-s sm:grid-cols-3">
                  <div class="sm:col-span-3">
                    <Label class="mb-xxs">From</Label>
                    <SearchPicker v-model="form.ref_doctype" :load="loadDoctypes" :clearable="false" placeholder="Search DocTypes" input-label="DocType" />
                  </div>
                  <div>
                    <Label class="mb-xxs">How many each run</Label>
                    <Input v-model="form.pick_count" type="number" min="1" max="10" />
                  </div>
                  <div class="sm:col-span-2">
                    <Label class="mb-xxs">Which first</Label>
                    <Select v-model="form.pick_order">
                      <option>Newest first</option>
                      <option>Oldest first</option>
                      <option>Random</option>
                    </Select>
                  </div>
                </div>
                <p class="text-sm text-fg-neutral-secondary">
                  A record posted about within the cooldown (step 5) is not picked again.
                </p>
              </template>
            </div>
          </div>

          <div v-else-if="form.trigger_type === 'Feed'" class="mt-base flex flex-col gap-base">
            <div>
              <Label class="mb-xxs">Feed link</Label>
              <Input v-model="form.feed_url" type="url" placeholder="https://example.com/blog/feed.xml" :error="!!errors.task && !form.feed_url" />
            </div>
            <div class="grid gap-s sm:grid-cols-2">
              <div>
                <Label class="mb-xxs">Format</Label>
                <Select v-model="form.feed_format">
                  <option>RSS or Atom</option>
                  <option>JSON</option>
                </Select>
              </div>
              <div>
                <Label class="mb-xxs">Check every</Label>
                <Select v-model="form.feed_interval">
                  <option>15 minutes</option>
                  <option>Hourly</option>
                  <option>Daily</option>
                </Select>
              </div>
              <template v-if="form.feed_format === 'JSON'">
                <div>
                  <Label class="mb-xxs">Path to the list of items</Label>
                  <Input v-model="form.json_items_path" placeholder="data.products" class="font-mono" />
                </div>
                <div>
                  <Label class="mb-xxs">Key that identifies an item</Label>
                  <Input v-model="form.json_id_field" placeholder="id" class="font-mono" />
                </div>
              </template>
            </div>
            <p class="text-sm text-fg-neutral-secondary">
              The first check only notes what is already there; each item that appears after that becomes a post.
            </p>
          </div>

          <div v-else class="mt-base flex flex-col gap-s">
            <template v-if="webhook">
              <Label class="mb-xxs">Send a POST with a JSON body to</Label>
              <ClipboardCard>{{ webhook.url }}</ClipboardCard>
              <Label class="mb-xxs">with the header <code class="font-mono">X-Task-Token</code></Label>
              <ClipboardCard>{{ webhook.token }}</ClipboardCard>
            </template>
            <p v-else class="text-sm text-fg-neutral-secondary">
              Create the task to get its private link and token. Other systems then send JSON to it, and each call
              becomes a post. An <code class="font-mono">id</code> in the body stops the same event posting twice.
            </p>
          </div>
        </Panel>

        <Panel v-show="step === 1">
          <template #title>{{ usesRecords ? 'Which records?' : 'Only when…' }}</template>
          <template #description>
            <template v-if="usesRecords">All conditions must hold. Leave them empty to act on every {{ form.ref_doctype || 'record' }}.</template>
            <template v-else-if="form.trigger_type === 'Schedule'">A plain schedule writes from its instructions alone; it has no records to filter.</template>
            <template v-else>Conditions on the keys of each item. Leave empty to act on all of them.</template>
          </template>

          <div v-if="usesRecords || form.trigger_type !== 'Schedule'" class="flex flex-col gap-base">
            <ConditionRows v-model="form.conditions" :fields="valueFields" />

            <Label v-if="isRecord && !['Created', 'Deleted'].includes(form.event)" wraps-control class="items-start!">
              <Checkbox :checked="!!form.becomes_true" class="mt-0.5" @update:checked="form.becomes_true = $event ? 1 : 0" />
              <span>
                Only when it <span class="font-medium">becomes</span> true
                <span class="block text-sm text-fg-neutral-secondary">
                  Fires once when the conditions go from false to true (stock going from 0 to more), not on every save while they hold.
                </span>
              </span>
            </Label>

            <div v-if="usesRecords">
              <Label class="mb-xxs">Records</Label>
              <div class="flex flex-wrap gap-xs">
                <button
                  v-for="scope in ['All matching', 'Specific records']"
                  :key="scope"
                  type="button"
                  class="h-8 rounded-full border px-s text-sm"
                  :class="form.record_scope === scope ? 'border-primary-500 bg-primary-500 text-white' : 'border-border hover:border-border-hover-neutral'"
                  @click="form.record_scope = scope"
                >
                  {{ scope === 'All matching' ? 'All that match' : 'Only these records' }}
                </button>
              </div>
              <div v-if="form.record_scope === 'Specific records'" class="mt-s flex flex-col gap-xs">
                <SearchPicker :model-value="null" :load="loadRecords" :placeholder="`Add a ${form.ref_doctype}`" input-label="Add a record" @pick="addRecord" />
                <div class="flex flex-wrap gap-xs">
                  <span v-for="name in form.records" :key="name" class="inline-flex items-center gap-xxs rounded-chip border border-border px-xs py-px text-sm">
                    {{ recordLabels[name] || name }}
                    <button type="button" :aria-label="`Remove ${name}`" class="text-fg-neutral-secondary hover:text-fg-danger" @click="form.records = form.records.filter(r => r !== name)">
                      <XMarkMini class="size-4!" />
                    </button>
                  </span>
                </div>
              </div>
            </div>

            <details class="group" :open="!!form.condition_expression">
              <summary class="cursor-pointer text-sm font-medium text-fg-neutral-secondary hover:text-fg-neutral-primary">
                Advanced: a Python condition
              </summary>
              <div class="mt-xs">
                <Textarea v-model="form.condition_expression" rows="2" class="font-mono text-sm" :placeholder="usesRecords ? 'doc.actual_qty > 0 and doc.warehouse == &quot;Stores&quot;' : 'doc.status == &quot;paid&quot;'" />
                <p class="mt-xxs text-xs text-fg-neutral-secondary">
                  Evaluated safely, like a Frappe Notification's condition, with the record (or item) as <code>doc</code>.
                </p>
              </div>
            </details>
          </div>
        </Panel>

        <Panel v-show="step === 2">
          <template #title>What to write</template>

          <div class="flex flex-col gap-base">
            <div class="flex items-start justify-between gap-s rounded-default border border-border p-s">
              <div>
                <div class="font-medium">Write it with AI</div>
                <p class="text-sm text-fg-neutral-secondary">
                  <template v-if="ai_enabled">The AI follows your instructions, these rules and your Brand kit.</template>
                  <template v-else>AI is off on this site, so the template below is used. Turn on AI in Frappe to have it write.</template>
                </p>
              </div>
              <Switch v-model="form.use_ai" aria-label="Write it with AI" />
            </div>

            <div>
              <Label class="mb-xxs">Instructions</Label>
              <Textarea v-model="form.instructions" rows="3" placeholder="Announce it's back in stock. Friendly, mention the price." />
            </div>
            <div>
              <Label class="mb-xxs">Rules <span class="font-normal text-fg-neutral-secondary">· one per line, on top of your Brand kit</span></Label>
              <Textarea v-model="form.rules" rows="3" placeholder="Always mention free delivery&#10;Never use the word cheap" />
            </div>

            <div v-if="usesRecords && meta">
              <Label class="mb-xxs">Fields to include <span class="font-normal text-fg-neutral-secondary">· only these are sent</span></Label>
              <FieldChecklist v-model="form.include_fields" :fields="[...valueFields, ...tableFields]" :max="15" />
              <p class="mt-xxs text-xs text-fg-neutral-secondary">
                <template v-if="!form.include_fields.length">None picked: it sends {{ defaultsLabel || 'the title' }}.</template>
                <template v-else>{{ form.include_fields.length }} picked.</template>
                Fewer fields, fewer tokens.
              </p>
              <Label v-if="tableFields.length" wraps-control class="mt-xs">
                <Checkbox :checked="!!form.include_children" @update:checked="form.include_children = $event ? 1 : 0" />
                Summarise picked tables (first rows only)
              </Label>
            </div>
            <div v-else-if="form.trigger_type === 'Feed' || form.trigger_type === 'Webhook'">
              <Label class="mb-xxs">Keys to include <span class="font-normal text-fg-neutral-secondary">· comma separated, dots for nested keys</span></Label>
              <Input v-model="includeKeys" :placeholder="form.trigger_type === 'Feed' ? 'title, summary, link (the default)' : 'title, price, customer.name'" class="font-mono" />
            </div>

            <div v-if="usesRecords || form.trigger_type !== 'Schedule'">
              <Label class="mb-xxs">Pictures</Label>
              <FieldChecklist v-if="usesRecords && meta" v-model="form.image_fields" :fields="imageFields" :max="4" empty="This DocType has no image fields." />
              <Input v-else v-model="imageKeys" :placeholder="form.trigger_type === 'Feed' ? 'the item’s own image is used' : 'image_url'" class="font-mono" />
              <Label wraps-control class="mt-xs">
                <Checkbox :checked="!!form.brand_logo" @update:checked="form.brand_logo = $event ? 1 : 0" />
                Add the Brand kit logo when there is no picture
              </Label>
            </div>

            <div>
              <Label class="mb-xxs">Template <span class="font-normal text-fg-neutral-secondary">· used when AI is off</span></Label>
              <Textarea v-model="form.template" rows="4" class="font-mono text-sm" placeholder="{{ doc.item_name }} is back in stock!" data-template />
              <div v-if="templateFields.length" class="mt-xxs flex flex-wrap items-center gap-xxs">
                <span class="text-xs text-fg-neutral-secondary">Insert:</span>
                <button
                  v-for="item in templateFields"
                  :key="item.text"
                  type="button"
                  class="rounded-chip border border-border px-xs text-xs hover:border-primary-500 hover:text-primary-500"
                  @click="insert(item.text)"
                >
                  {{ item.label }}
                </button>
              </div>
              <Error :message="errors.template" />
            </div>
          </div>
        </Panel>

        <Panel v-show="step === 3">
          <template #title>Where and when it posts</template>

          <div class="flex flex-col gap-base">
            <div>
              <Label class="mb-xxs">Accounts</Label>
              <AccountPicker v-model="form.accounts" :accounts="accounts" />
            </div>

            <div v-if="tags.length">
              <Label class="mb-xxs">Labels <span class="font-normal text-fg-neutral-secondary">· the AI may add one more that fits</span></Label>
              <div class="rounded-default border border-border">
                <TagSelectList v-model="form.labels" :tags="tags" max-height="md" />
              </div>
            </div>

            <div>
              <Label class="mb-xxs">Then</Label>
              <div class="grid gap-xs sm:grid-cols-3">
                <button
                  v-for="item in OUTPUTS"
                  :key="item.value"
                  type="button"
                  class="rounded-default border p-s text-left transition-colors"
                  :class="form.output_mode === item.value ? 'border-primary-500 bg-primary-500/5 ring-1 ring-primary-500' : 'border-border hover:border-border-hover-neutral'"
                  :aria-pressed="form.output_mode === item.value"
                  @click="form.output_mode = item.value"
                >
                  <span class="block font-medium">{{ item.title }}</span>
                  <span class="block text-sm text-fg-neutral-secondary">{{ item.text }}</span>
                </button>
              </div>
              <p v-if="form.output_mode !== 'Draft' && !form.accounts.length" class="mt-xs text-sm text-fg-warning">
                Choose accounts, or the post stays a draft.
              </p>
            </div>

            <div v-if="form.output_mode === 'Schedule'" class="grid gap-s sm:grid-cols-3">
              <div class="sm:col-span-3">
                <Label class="mb-xxs">Post time</Label>
                <Select v-model="form.schedule_mode">
                  <option value="Next free slot">The next free slot (9:00, 12:00 or 17:00)</option>
                  <option value="Hours after the event">Some hours after it happens</option>
                  <option value="From a date field" :disabled="!usesRecords && form.trigger_type !== 'Webhook' && form.trigger_type !== 'Feed'">From a date on the record</option>
                  <option value="Time of day">At a time of day</option>
                </Select>
              </div>
              <div v-if="form.schedule_mode === 'Hours after the event'">
                <Label class="mb-xxs">Hours later</Label>
                <Input v-model="form.delay_hours" type="number" min="0" step="0.5" />
              </div>
              <template v-if="form.schedule_mode === 'From a date field'">
                <div>
                  <Label class="mb-xxs">Date field</Label>
                  <Select v-if="dateFields.length" v-model="form.date_field" :error="!!errors.task && !form.date_field">
                    <option v-for="field in dateFields" :key="field.fieldname" :value="field.fieldname">{{ field.label }}</option>
                  </Select>
                  <Input v-else v-model="form.date_field" placeholder="event_date" class="font-mono" />
                </div>
                <div>
                  <Label class="mb-xxs">Hours before (−) or after</Label>
                  <Input v-model="form.date_offset_hours" type="number" step="1" />
                </div>
                <div>
                  <Label class="mb-xxs">At (for a date)</Label>
                  <Input v-model="form.time_of_day" type="time" />
                </div>
              </template>
              <div v-if="form.schedule_mode === 'Time of day'">
                <Label class="mb-xxs">At</Label>
                <Input v-model="form.time_of_day" type="time" />
              </div>
            </div>

            <div v-if="users.length">
              <Label class="mb-xxs">Tell these people when a post is made</Label>
              <div class="flex flex-wrap gap-x-base gap-y-xs">
                <Label v-for="user in users" :key="user.id" wraps-control>
                  <Checkbox :checked="form.notify_users.includes(user.id)" @update:checked="toggleUser(user.id, $event)" />
                  {{ user.name }}
                </Label>
              </div>
            </div>
          </div>
        </Panel>

        <Panel v-show="step === 4">
          <template #title>Limits</template>
          <template #description>Safety nets so a busy day never floods your accounts.</template>

          <div class="flex flex-col gap-base">
            <div class="grid gap-s sm:grid-cols-3">
              <div>
                <Label class="mb-xxs">Most posts a day</Label>
                <Input v-model="form.daily_cap" type="number" min="0" />
                <p class="mt-xxs text-xs text-fg-neutral-secondary">0 means no limit.</p>
              </div>
              <div>
                <Label class="mb-xxs">Same record again after (days)</Label>
                <Input v-model="form.cooldown_days" type="number" min="0" />
                <p class="mt-xxs text-xs text-fg-neutral-secondary">Skips a record posted about lately.</p>
              </div>
              <div>
                <Label class="mb-xxs">Pause after failures in a row</Label>
                <Input v-model="form.max_failures" type="number" min="0" />
                <p class="mt-xxs text-xs text-fg-neutral-secondary">0 never pauses.</p>
              </div>
            </div>
            <div class="flex items-center justify-between gap-s rounded-default border border-border p-s">
              <div>
                <div class="font-medium">Task is on</div>
                <p class="text-sm text-fg-neutral-secondary">Off, it keeps its settings but does nothing.</p>
              </div>
              <Switch v-model="form.enabled" aria-label="Task is on" />
            </div>
          </div>
        </Panel>

        <div class="flex items-center justify-between">
          <GhostButton :disabled="step === 0" @click="step--">
            <template #icon>
              <ChevronLeftIcon />
            </template>
            Back
          </GhostButton>
          <SecondaryButton v-if="step < STEPS.length - 1" data-next-step @click="step++">
            Next: {{ STEPS[step + 1] }}
            <ChevronRightIcon class="ms-xxs" />
          </SecondaryButton>
          <PrimaryButton v-else :is-loading="saving" :disabled="saving" @click="save">{{ form.id ? 'Save' : 'Create task' }}</PrimaryButton>
        </div>
      </div>

      <aside class="xl:sticky xl:top-base">
        <TryIt :task="form" :ai-enabled="ai_enabled" />
        <p class="mt-s px-xs text-xs text-fg-neutral-secondary">
          Try it never saves a post. <Link :href="route('social.brandKit.index')" class="underline">Brand kit</Link> rules always apply.
        </p>
      </aside>
    </div>
  </div>
</template>
