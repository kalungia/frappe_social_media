<script setup>
import { computed, nextTick, ref } from 'vue'
import { Head, Link, router } from '@inertiajs/vue3'
import difference from 'lodash/difference'
import useNotifications from '@/Composables/useNotifications'
import { decomposeString } from '@/helpers'
import { COLOR_PALLET_LIST } from '@/Constants/ColorPallet'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Panel from '@/Components/Surface/Panel.vue'
import Input from '@/Components/Form/Input.vue'
import Error from '@/Components/Form/Error.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import DangerButton from '@/Components/Button/DangerButton.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownItem from '@/Components/Dropdown/DropdownItem.vue'
import ConfirmationModal from '@/Components/Modal/ConfirmationModal.vue'
import TriggerColorPicker from '@/Components/Util/TriggerColorPicker.vue'
import SearchInput from '@/Components/Util/SearchInput.vue'
import NoResult from '@/Components/Util/NoResult.vue'
import EllipsisHorizontalIcon from '@/Icons/EllipsisHorizontalMini.vue'
import PencilSquareIcon from '@/Icons/PencilSquareMini.vue'
import SwatchIcon from '@/Icons/SwatchMini.vue'
import TrashIcon from '@/Icons/TrashMini.vue'
import PlusIcon from '@/Icons/PlusMini.vue'

const props = defineProps({
  tags: {
    type: Array,
    required: true
  }
})

const { notify } = useNotifications()

const keyword = ref('')

const shown = computed(() => {
  const needle = decomposeString(keyword.value.trim()).toLowerCase()

  if (!needle) {
    return props.tags
  }

  return props.tags.filter(tag => decomposeString(tag.name).toLowerCase().includes(needle))
})

const nextColor = () => {
  const palette = COLOR_PALLET_LIST()
  const free = difference(
    palette,
    props.tags.map(tag => tag.hex_color.toLowerCase())
  )

  return free[0] || palette[props.tags.length % palette.length]
}

const newName = ref('')
const newColor = ref(nextColor())
const newColorPicker = ref(null)
const creating = ref(false)
const createError = ref('')

const create = () => {
  if (!newName.value.trim() || creating.value) {
    return
  }

  router.post(
    route('social.tags.store'),
    { name: newName.value.trim(), hex_color: newColor.value },
    {
      preserveScroll: true,
      onStart: () => (creating.value = true),
      onSuccess: () => {
        notify('success', 'Label added')
        newName.value = ''
        createError.value = ''
        newColor.value = nextColor()
      },
      onError: errors => (createError.value = errors.name || errors.hex_color || ''),
      onFinish: () => (creating.value = false)
    }
  )
}

const renaming = ref(null)
const renameText = ref('')
const renameError = ref('')

const startRename = async tag => {
  renaming.value = tag.id
  renameText.value = tag.name
  renameError.value = ''

  await nextTick()

  document.querySelector('[data-rename-input]')?.focus()
}

const cancelRename = () => {
  renaming.value = null
  renameError.value = ''
}

const renameSaving = ref(false)

const saveRename = tag => {
  if (renaming.value !== tag.id || renameSaving.value) {
    return
  }

  const name = renameText.value.trim()

  if (!name || name === tag.name) {
    cancelRename()
    return
  }

  router.put(
    route('social.tags.update', { tag: tag.uuid }),
    { action: 'name', name },
    {
      preserveScroll: true,
      onStart: () => (renameSaving.value = true),
      onFinish: () => (renameSaving.value = false),
      onSuccess: () => {
        cancelRename()
        notify('success', 'Label renamed')
      },
      onError: errors => (renameError.value = errors.name || 'The label could not be renamed.')
    }
  )
}

const colorPickers = ref({})
const recolouring = ref(false)

const recolour = (tag, hexColor) => {
  router.put(
    route('social.tags.update', { tag: tag.uuid }),
    { action: 'color', hex_color: hexColor },
    {
      preserveScroll: true,
      onStart: () => (recolouring.value = true),
      onFinish: () => {
        recolouring.value = false
        colorPickers.value[tag.id]?.close()
      }
    }
  )
}

const deleting = ref(null)
const isDeleting = ref(false)

const destroy = () => {
  const tag = deleting.value

  router.delete(route('social.tags.delete', { tag: tag.uuid }), {
    preserveScroll: true,
    onStart: () => (isDeleting.value = true),
    onSuccess: () => {
      deleting.value = null
      notify('success', 'Label deleted')
    },
    onFinish: () => (isDeleting.value = false)
  })
}

const postsLabel = count => (count === 1 ? '1 post' : `${count} posts`)
</script>
<template>
  <Head title="Labels" />

  <PageHeader
    title="Labels"
    description="Group posts by what they are about. Labels show on the calendar and the post list, and you can filter by them."
  />

  <div class="w-full max-w-(--container-3xl) mx-auto row-px row-py flex flex-col gap-base">
    <Panel>
      <template #title>New label</template>

      <form class="flex flex-wrap items-start gap-s" @submit.prevent="create">
        <TriggerColorPicker
          ref="newColorPicker"
          :color="newColor"
          title="Label colour"
          confirm-label="Use colour"
          @update="newColor = $event"
        >
          <span
            v-tooltip="'Change colour'"
            class="mt-1.5 flex size-6 rounded-full ring-2 ring-offset-2 ring-offset-surface ring-border hover:ring-primary-500 transition-shadow"
            :style="{ backgroundColor: newColor }"
            aria-label="Change colour"
          />
        </TriggerColorPicker>

        <div class="flex-1 min-w-48">
          <Input
            v-model="newName"
            placeholder="Label name, e.g. Weekly tip"
            aria-label="Label name"
            maxlength="255"
            :error="!!createError"
            class="w-full"
            @update:model-value="createError = ''"
          />
          <Error :message="createError" />
        </div>

        <PrimaryButton type="submit" :disabled="!newName.trim() || creating" :is-loading="creating">
          <template #icon>
            <PlusIcon />
          </template>
          Add label
        </PrimaryButton>
      </form>
    </Panel>

    <Panel :with-padding="false">
      <template #title>
        <span>All labels</span>
        <span class="ms-xs text-sm font-normal text-fg-neutral-secondary">{{ tags.length }}</span>
      </template>
      <template #action>
        <SearchInput v-if="tags.length > 6" v-model="keyword" size="sm" placeholder="Search labels" />
      </template>

      <ul v-if="shown.length" class="divide-y divide-border border-t border-border">
        <li
          v-for="tag in shown"
          :key="tag.id"
          class="group flex items-center gap-s px-base py-s hover:bg-container-neutral/50 transition-colors"
          data-label-row
        >
          <TriggerColorPicker
            :ref="el => (colorPickers[tag.id] = el)"
            :color="tag.hex_color"
            title="Change label colour"
            confirm-label="Save changes"
            :is-loading="recolouring"
            :close-on-update="false"
            @update="recolour(tag, $event)"
          >
            <span
              v-tooltip="'Change colour'"
              class="flex size-4 rounded-full ring-2 ring-offset-2 ring-offset-surface ring-transparent hover:ring-border-medium-neutral transition-shadow"
              :style="{ backgroundColor: tag.hex_color }"
              :aria-label="`Change the colour of ${tag.name}`"
            />
            <template #preview="{ color }">
              <span
                class="inline-flex items-center gap-2 py-px px-2 text-sm font-medium border border-border rounded-chip"
              >
                <span class="size-2.5 rounded-full" :style="{ backgroundColor: color }" />
                {{ tag.name }}
              </span>
            </template>
          </TriggerColorPicker>

          <div class="flex-1 min-w-0">
            <form v-if="renaming === tag.id" @submit.prevent="saveRename(tag)">
              <Input
                data-rename-input
                v-model="renameText"
                size="sm"
                aria-label="Label name"
                maxlength="255"
                :error="!!renameError"
                class="w-full max-w-sm"
                @keydown.esc.prevent="cancelRename"
                @blur="saveRename(tag)"
              />
              <Error :message="renameError" />
            </form>
            <button
              v-else
              type="button"
              class="max-w-full truncate text-left font-medium text-fg-neutral-primary hover:underline decoration-dotted underline-offset-4"
              :title="`Rename ${tag.name}`"
              @click="startRename(tag)"
            >
              {{ tag.name }}
            </button>
          </div>

          <Link
            v-if="tag.posts_count"
            :href="route('social.posts.index', { tags: [tag.id] })"
            class="shrink-0 text-sm text-fg-neutral-secondary hover:text-primary-500 tabular-nums"
          >
            {{ postsLabel(tag.posts_count) }}
          </Link>
          <span v-else class="shrink-0 text-sm text-fg-neutral-secondary">No posts</span>

          <Dropdown placement="bottom-end" width-classes="w-48">
            <template #trigger>
              <PureButton :aria-label="`Actions for ${tag.name}`" class="p-1! rounded-square!">
                <template #icon>
                  <EllipsisHorizontalIcon />
                </template>
              </PureButton>
            </template>
            <template #content>
              <DropdownItem as="button" @click="startRename(tag)">
                <template #icon>
                  <PencilSquareIcon />
                </template>
                Rename
              </DropdownItem>
              <DropdownItem as="button" @click="colorPickers[tag.id]?.open()">
                <template #icon>
                  <SwatchIcon />
                </template>
                Change colour
              </DropdownItem>
              <DropdownItem as="button" @click="deleting = tag">
                <template #icon>
                  <TrashIcon class="text-fg-danger" />
                </template>
                Delete
              </DropdownItem>
            </template>
          </Dropdown>
        </li>
      </ul>

      <NoResult v-else with-padding class="border-t border-border">
        {{ tags.length ? 'No labels match your search.' : 'No labels yet. Add one above.' }}
      </NoResult>
    </Panel>
  </div>

  <ConfirmationModal :show="!!deleting" variant="danger" @close="deleting = null">
    <template #header>Delete label</template>
    <template #body>
      <template v-if="deleting">
        Delete the {{ deleting.name }} label?
        <template v-if="deleting.posts_count">
          It comes off {{ postsLabel(deleting.posts_count) }}; the posts themselves stay.
        </template>
      </template>
    </template>
    <template #footer>
      <TertiaryButton :disabled="isDeleting" @click="deleting = null">Cancel</TertiaryButton>
      <DangerButton :is-loading="isDeleting" :disabled="isDeleting" @click="destroy">Delete</DangerButton>
    </template>
  </ConfirmationModal>
</template>
