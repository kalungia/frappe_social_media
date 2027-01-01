<script setup>
import { computed, ref, watch } from 'vue'
import { router } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import useLightbox from '@/Composables/useLightbox'
import usePostVersions from '@/Composables/usePostVersions'
import PostPreviewProviders from '@/Components/Post/PostPreviewProviders.vue'
import AccountSwitch from '@/Components/AI/AccountSwitch.vue'
import ApproveButton from '@/Components/AI/ApproveButton.vue'
import DraftPreviewModal from '@/Components/AI/DraftPreviewModal.vue'
import { htmlToText, textToHtml } from '@/Components/AI/draftText'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownItem from '@/Components/Dropdown/DropdownItem.vue'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import DangerButton from '@/Components/Button/DangerButton.vue'
import ArrowLeftMini from '@/Icons/ArrowLeftMini.vue'
import ChevronUpMini from '@/Icons/ChevronUpMini.vue'
import ChevronDownMini from '@/Icons/ChevronDownMini.vue'
import EllipsisHorizontalMini from '@/Icons/EllipsisHorizontalMini.vue'
import EyeMini from '@/Icons/EyeMini.vue'
import SidebarIcon from '@/Icons/Sidebar.vue'
import DuplicateMini from '@/Icons/DuplicateMini.vue'
import TrashMini from '@/Icons/TrashMini.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'
import DocumentTextIcon from '@/Icons/DocumentText.vue'
import TagMini from '@/Icons/TagMini.vue'
import Tag from '@/Components/DataDisplay/Tag.vue'
import TagSelectList from '@/Components/Tag/TagSelectList.vue'
import AccountSelectList from '@/Components/Account/AccountSelectList.vue'
import PlusMini from '@/Icons/PlusMini.vue'

const props = defineProps({
  drafts: {
    type: Array,
    required: true
  },
  modelValue: {
    type: String,
    default: null
  },
  version: {
    type: Number,
    default: 0
  },
  chatOpen: {
    type: Boolean,
    default: true
  },
  writing: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:modelValue', 'toggle-chat', 'changed', 'accounts'])

const { notify } = useNotifications()
const { open: view } = useLightbox()
const { getOriginalVersion, getAccountVersion } = usePostVersions()

const post = ref(null)
const allTags = ref([])
const allAccounts = ref([])
const loading = ref(false)
const missing = ref(false)

const load = (id = props.modelValue) => {
  if (!id) {
    post.value = null
    return
  }
  loading.value = !post.value || post.value.id !== id
  axios
    .get(route('social.ai.draft', { post: id }))
    .then((response) => {
      if (id !== props.modelValue) return
      post.value = response.data.post
      allTags.value = response.data.tags || []
      allAccounts.value = response.data.accounts || []
      missing.value = false
    })
    .catch(() => {
      if (id === props.modelValue) missing.value = true
    })
    .finally(() => (loading.value = false))
}

watch(() => [props.modelValue, props.version], () => load(), { immediate: true })

const index = computed(() => props.drafts.indexOf(props.modelValue))
const go = (step) => {
  const next = props.drafts[index.value + step]
  if (next) emit('update:modelValue', next)
}

const account = ref(null)
watch(
  () => post.value?.accounts,
  (accounts, before) => {
    if (accounts?.some((item) => item.id === account.value)) return
    const at = Math.max(0, (before || []).findIndex((item) => item.id === account.value))
    account.value = accounts?.[Math.min(at, accounts.length - 1)]?.id ?? null
  }
)
const shown = computed(() => post.value?.accounts.filter((item) => item.id === account.value) || [])

const version = computed(() => {
  if (!post.value) return null
  return getAccountVersion(post.value.versions, account.value) || getOriginalVersion(post.value.versions)
})

const text = computed(() => htmlToText(version.value?.content?.[0]?.body))
const title = computed(() => text.value.split('\n').find((line) => line.trim())?.trim() || 'Untitled draft')
const media = computed(() => version.value?.content.flatMap((item) => item.media || []) || [])

const editable = computed(() => post.value && ['DRAFT', 'FAILED'].includes(post.value.status))

const editing = ref(false)
const draftText = ref('')
const saving = ref(false)
const box = ref(null)

const edit = () => {
  if (!editable.value) return
  draftText.value = text.value
  editing.value = true
  setTimeout(() => box.value?.focus())
}

const put = ({ body = null, tags = null, accounts = null }) => {
  const target = version.value
  const versions = post.value.versions.map((item) => ({
    account_id: item.account_id,
    is_original: item.is_original,
    options: item.options,
    content: item.content.map((content, position) => ({
      body: body !== null && item === target && position === 0 ? body : content.body,
      media: (content.media || []).map((file) => file.id ?? file)
    }))
  }))
  return axios.put(route('social.posts.update', { post: post.value.id }), {
    accounts: accounts ?? post.value.accounts.map((item) => item.id),
    versions,
    tags: tags ?? (post.value.tags || []).map((tag) => tag.id),
    date: post.value.scheduled_at?.date,
    time: post.value.scheduled_at?.time
  })
}

const save = () => {
  saving.value = true
  put({ body: textToHtml(draftText.value) })
    .then(() => {
      editing.value = false
      load()
    })
    .catch((error) => notify('error', error.response?.data?.errors || error.response?.data?.message || 'The text could not be saved.'))
    .finally(() => (saving.value = false))
}

const tagIds = computed(() => (post.value?.tags || []).map((tag) => tag.id))
const setTags = (ids) => {
  const previous = post.value.tags
  post.value.tags = allTags.value.filter((tag) => ids.includes(tag.id))
  put({ tags: ids }).catch((error) => {
    post.value.tags = previous
    notify('error', error.response?.data?.message || 'The labels could not be saved.')
  })
}

const accountIds = computed(() => (post.value?.accounts || []).map((item) => item.id))
const setAccounts = (ids) => {
  if (!ids.length) return notify('error', 'A draft needs at least one account.')
  const previous = post.value.accounts
  const byId = new Map([...allAccounts.value, ...previous].map((item) => [item.id, item]))
  post.value.accounts = ids.map((id) => byId.get(id)).filter(Boolean)
  put({ accounts: ids })
    .then(() => emit('accounts', ids))
    .catch((error) => {
      post.value.accounts = previous
      notify('error', error.response?.data?.message || 'The accounts could not be saved.')
    })
}
const removeAccount = (id) => setAccounts(accountIds.value.filter((item) => item !== id))

const isSelectable = (item) =>
  accountIds.value.includes(item.id) ||
  item.post_configs?.simultaneous_posting !== false ||
  !post.value.accounts.some((other) => other.provider === item.provider)
const unselectableReason = (item) =>
  isSelectable(item) ? '' : `${item.provider_name || item.provider} does not allow posting the same content to several accounts.`

watch(() => props.modelValue, () => (editing.value = false))

const duplicate = () =>
  axios
    .post(route('social.ai.duplicate', { post: post.value.id }))
    .then((response) => {
      notify('success', 'Draft duplicated')
      emit('changed', response.data.post)
    })
    .catch(() => notify('error', 'The draft could not be duplicated.'))

const confirmDelete = ref(false)
const remove = () => {
  const id = post.value.id
  confirmDelete.value = false
  axios
    .delete(route('social.posts.delete', { post: id }))
    .then(() => {
      notify('success', 'Draft deleted')
      const rest = props.drafts.filter((item) => item !== id)
      emit('changed', rest[Math.min(index.value, rest.length - 1)] || null)
    })
    .catch(() => notify('error', 'The draft could not be deleted.'))
}

const previewing = ref(false)
const approve = ref(null)

const schedule = (time) => approve.value?.openPicker(time)

defineExpose({ schedule })

const back = () => (window.history.length > 1 ? window.history.back() : router.visit(route('social.chats.index')))
</script>
<template>
  <div class="h-full min-h-0 flex flex-col bg-container-neutral/40">
    <div class="shrink-0 h-nav flex items-center gap-xs px-base border-b border-border bg-surface">
      <TertiaryButton size="sm" @click="back">
        <template #icon><ArrowLeftMini /></template>
        Back
      </TertiaryButton>
      <div class="min-w-0 truncate font-medium text-fg-neutral-primary" :title="title">{{ post ? title : 'Drafts' }}</div>

      <div v-if="drafts.length > 1" class="flex items-center gap-xxs shrink-0 text-sm text-fg-neutral-secondary">
        <span class="tabular-nums">{{ index + 1 }} / {{ drafts.length }}</span>
        <PureButton v-tooltip="'Previous draft'" aria-label="Previous draft" :disabled="index <= 0" class="p-1! rounded-square!" @click="go(-1)">
          <template #icon><ChevronUpMini class="size-4" /></template>
        </PureButton>
        <PureButton v-tooltip="'Next draft'" aria-label="Next draft" :disabled="index >= drafts.length - 1" class="p-1! rounded-square!" @click="go(1)">
          <template #icon><ChevronDownMini class="size-4" /></template>
        </PureButton>
      </div>

      <div class="ms-auto flex items-center gap-xs shrink-0">
        <template v-if="post">
          <Dropdown placement="bottom-end" width-classes="w-52">
            <template #trigger>
              <PureButton v-tooltip="'More'" aria-label="More" class="p-1.5! rounded-square!">
                <template #icon><EllipsisHorizontalMini /></template>
              </PureButton>
            </template>
            <template #content>
              <DropdownItem as="button" @click="duplicate">
                <template #icon><DuplicateMini /></template>
                Duplicate
              </DropdownItem>
              <DropdownItem :href="route('social.posts.edit', { post: post.id })">
                <template #icon><PencilSquareMini /></template>
                Open in editor
              </DropdownItem>
              <DropdownItem as="button" @click="confirmDelete = true">
                <template #icon><TrashMini /></template>
                Delete draft
              </DropdownItem>
            </template>
          </Dropdown>
          <PureButton v-tooltip="'Preview'" aria-label="Preview" class="p-1.5! rounded-square!" @click="previewing = true">
            <template #icon><EyeMini /></template>
          </PureButton>
        </template>
        <PureButton
          v-tooltip="chatOpen ? 'Hide chat' : 'Show chat'"
          :aria-label="chatOpen ? 'Hide chat' : 'Show chat'"
          :aria-pressed="chatOpen"
          class="p-1.5! rounded-square!"
          @click="emit('toggle-chat')"
        >
          <template #icon><SidebarIcon class="size-5" /></template>
        </PureButton>
        <ApproveButton v-if="post" ref="approve" :post="post" @done="load()" />
        <span class="hidden md:inline text-sm text-fg-neutral-secondary ps-xs">Drafts {{ drafts.length }}</span>
      </div>
    </div>

    <div class="grow min-h-0 overflow-y-auto">
      <div class="mx-auto w-full max-w-(--container-xl) px-base py-l flex flex-col gap-m">
        <div v-if="!drafts.length || (!post && !missing)" class="flex flex-col gap-s">
          <template v-if="writing || loading">
            <div class="text-sm text-fg-neutral-secondary">{{ writing ? 'Writing your draft…' : 'Loading the draft…' }}</div>
            <div class="rounded-default border border-border bg-surface shadow-card p-base flex flex-col gap-s animate-pulse" aria-hidden="true">
              <div class="flex items-center gap-s">
                <div class="size-10 rounded-full bg-container-neutral" />
                <div class="h-3 w-32 rounded bg-container-neutral" />
              </div>
              <div class="h-3 w-full rounded bg-container-neutral" />
              <div class="h-3 w-5/6 rounded bg-container-neutral" />
              <div class="h-3 w-2/3 rounded bg-container-neutral" />
              <div class="h-48 w-full rounded-default bg-container-neutral" />
            </div>
          </template>
          <div v-else class="m-auto pt-xl text-center flex flex-col items-center gap-xs text-fg-neutral-secondary">
            <span class="inline-flex size-10 items-center justify-center rounded-full bg-surface border border-border"><DocumentTextIcon /></span>
            <div class="font-medium text-fg-neutral-primary">No drafts yet</div>
            <p class="text-sm">Ask for a post in the chat and it shows up here.</p>
          </div>
        </div>

        <div v-else-if="missing" class="text-sm text-fg-neutral-secondary">This draft was deleted.</div>

        <template v-else-if="post">
          <div class="flex flex-wrap items-center justify-between gap-xs">
            <AccountSwitch v-if="post.accounts.length > 1 || editable" v-model="account" :accounts="post.accounts" :removable="editable" @remove="removeAccount">
              <Dropdown v-if="editable && allAccounts.length > post.accounts.length" placement="bottom-start" width-classes="w-80" :closeable-on-content="false">
                <template #trigger>
                  <PureButton v-tooltip="'Add accounts'" aria-label="Add accounts" class="p-1! rounded-full! border border-dashed border-border text-fg-neutral-secondary hover:text-fg-neutral-primary">
                    <template #icon><PlusMini class="size-4" /></template>
                  </PureButton>
                </template>
                <template #content>
                  <AccountSelectList
                    :model-value="accountIds"
                    :accounts="allAccounts"
                    :is-selectable="isSelectable"
                    :unselectable-reason="unselectableReason"
                    @update:model-value="setAccounts"
                  />
                </template>
              </Dropdown>
            </AccountSwitch>
            <span v-if="post.status !== 'DRAFT'" class="text-xs text-fg-neutral-secondary">
              {{ post.status === 'SCHEDULED' ? `Scheduled for ${post.scheduled_at.human}` : post.status.toLowerCase() }}
            </span>
          </div>

          <div v-if="post.tags.length || editable" class="flex flex-wrap items-center gap-xs" data-draft-labels>
            <Tag v-for="tag in post.tags" :key="tag.id" :item="tag" :removable="editable" :editable="false" @remove="setTags(tagIds.filter((id) => id !== tag.id))" />
            <Dropdown v-if="editable" placement="bottom-start" width-classes="w-72" :closeable-on-content="false">
              <template #trigger>
                <PureButton class="text-sm text-fg-neutral-secondary hover:text-fg-neutral-primary">
                  <template #icon><TagMini class="size-4" /></template>
                  {{ post.tags.length ? 'Labels' : 'Add label' }}
                </PureButton>
              </template>
              <template #content>
                <TagSelectList :model-value="tagIds" :tags="allTags" max-height="md" @update:model-value="setTags" />
                <div class="border-t border-border p-s text-xs">
                  <a :href="route('social.tags.index')" class="text-link hover:underline">Manage labels</a>
                </div>
              </template>
            </Dropdown>
          </div>

          <form v-if="editing" class="rounded-default border border-border bg-surface shadow-card p-s flex flex-col gap-s" @submit.prevent="save" @keydown.esc="editing = false">
            <textarea
              ref="box"
              v-model="draftText"
              rows="8"
              aria-label="Post text"
              class="w-full resize-y rounded-default border border-border-medium-neutral bg-surface p-s text-sm leading-relaxed outline-hidden focus:border-border-focus focus:shadow-input-focus"
            />
            <div class="flex items-center justify-between gap-xs">
              <span class="text-xs text-fg-neutral-secondary tabular-nums">{{ draftText.length }} characters</span>
              <div class="flex gap-xs">
                <SecondaryButton size="sm" @click="editing = false">Cancel</SecondaryButton>
                <PrimaryButton type="submit" size="sm" :is-loading="saving" :disabled="saving">Save</PrimaryButton>
              </div>
            </div>
          </form>
          <div
            v-else
            :role="editable ? 'button' : null"
            :tabindex="editable ? 0 : null"
            :aria-label="editable ? 'Change the text' : null"
            :class="{ 'cursor-text hover:ring-2 hover:ring-primary-200 rounded-default': editable }"
            class="relative group/preview transition-shadow"
            @click="edit"
            @keydown.enter.prevent="edit"
          >
            <PostPreviewProviders :accounts="shown" :versions="post.versions" />
            <span
              v-if="editable"
              class="pointer-events-none absolute top-s end-s inline-flex items-center gap-xxs rounded-full bg-surface/95 border border-border px-xs py-0.5 text-xs text-fg-neutral-secondary opacity-0 group-hover/preview:opacity-100 transition-opacity"
            >
              <PencilSquareMini class="size-3.5" />
              Click to edit
            </span>
          </div>

          <div v-if="media.length" class="flex flex-col gap-xs">
            <div class="text-xs font-medium text-fg-neutral-secondary">Media</div>
            <div class="flex flex-wrap gap-xs">
              <button
                v-for="(item, position) in media"
                :key="item.id"
                type="button"
                class="size-20 cursor-zoom-in"
                :aria-label="`View ${item.name}`"
                @click="view(media, position)"
              >
                <img :src="item.thumb_url || item.url" :alt="item.alt_text || item.name" class="size-full rounded-default object-cover bg-container-neutral ring-1 ring-inset ring-border" />
              </button>
            </div>
          </div>
        </template>
      </div>
    </div>

    <DraftPreviewModal :show="previewing" :post="post" @close="previewing = false" />

    <ConfirmationModal :show="confirmDelete" variant="danger" @close="confirmDelete = false">
      <template #header>Delete this draft?</template>
      <template #body>The draft is deleted for good. The chat stays.</template>
      <template #footer>
        <SecondaryButton @click="confirmDelete = false">Cancel</SecondaryButton>
        <DangerButton @click="remove">Delete</DangerButton>
      </template>
    </ConfirmationModal>
  </div>
</template>
