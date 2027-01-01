<script setup>
import { computed } from 'vue'
import usePostVersions from '@/Composables/usePostVersions'
import Panel from '@/Components/Surface/Panel.vue'
import HorizontalGroup from '@/Components/Layout/HorizontalGroup.vue'
import Input from '@/Components/Form/Input.vue'
import Select from '@/Components/Form/Select.vue'
import Checkbox from '@/Components/Form/Checkbox.vue'
import Label from '@/Components/Form/Label.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'

const props = defineProps({
  selectedAccounts: {
    type: Array,
    required: true
  },
  versions: {
    type: Array,
    required: true
  },
  activeVersion: {
    type: Number,
    required: true
  },
  editable: {
    type: Boolean,
    default: true
  }
})

const PROVIDERS = {
  instagram: {
    name: 'Instagram',
    fields: [
      {
        key: 'type',
        label: 'Post as',
        type: 'select',
        default: 'post',
        help: 'A post with one video is shared as a reel too. A story takes one photo or video.',
        choices: [
          { value: 'post', label: 'Post' },
          { value: 'reel', label: 'Reel only' },
          { value: 'story', label: 'Story' }
        ]
      }
    ]
  },
  linkedin: {
    name: 'LinkedIn',
    fields: [
      {
        key: 'visibility',
        label: 'Who can see it',
        type: 'select',
        default: 'PUBLIC',
        choices: [
          { value: 'PUBLIC', label: 'Anyone' },
          { value: 'CONNECTIONS', label: 'Connections only' }
        ]
      }
    ]
  },
  tiktok: {
    name: 'TikTok',
    fields: [
      {
        key: 'privacy_level',
        label: 'Who can see it',
        type: 'select',
        default: '',
        choices: [
          { value: '', label: 'Choose…' },
          { value: 'PUBLIC_TO_EVERYONE', label: 'Everyone' },
          { value: 'FOLLOWER_OF_CREATOR', label: 'Followers' },
          { value: 'MUTUAL_FOLLOW_FRIENDS', label: 'Friends' },
          { value: 'SELF_ONLY', label: 'Only me' }
        ]
      },
      { key: 'allow_comment', label: 'Allow comments', type: 'checkbox', default: true },
      { key: 'allow_duet', label: 'Allow duets', type: 'checkbox', default: true },
      { key: 'allow_stitch', label: 'Allow stitches', type: 'checkbox', default: true }
    ]
  },
  youtube: {
    name: 'YouTube',
    fields: [
      {
        key: 'title',
        label: 'Title',
        type: 'text',
        default: '',
        maxlength: 100,
        placeholder: 'The first line of the text'
      },
      {
        key: 'privacy_status',
        label: 'Visibility',
        type: 'select',
        default: 'public',
        choices: [
          { value: 'public', label: 'Public' },
          { value: 'unlisted', label: 'Unlisted' },
          { value: 'private', label: 'Private' }
        ]
      },
      { key: 'made_for_kids', label: 'Made for kids', type: 'checkbox', default: false }
    ]
  },
  gbp: {
    name: 'Google Business Profile',
    fields: [
      {
        key: 'call_to_action',
        label: 'Button',
        type: 'select',
        default: '',
        choices: [
          { value: '', label: 'None' },
          { value: 'LEARN_MORE', label: 'Learn more' },
          { value: 'BOOK', label: 'Book' },
          { value: 'ORDER', label: 'Order online' },
          { value: 'SHOP', label: 'Buy' },
          { value: 'SIGN_UP', label: 'Sign up' },
          { value: 'CALL', label: 'Call now' }
        ]
      },
      {
        key: 'call_to_action_url',
        label: 'Button link',
        type: 'url',
        default: '',
        placeholder: 'https://',
        visible: options => options.call_to_action && options.call_to_action !== 'CALL'
      }
    ]
  }
}

const { getAccountVersion, accountHasVersion } = usePostVersions()

const version = computed(() => getAccountVersion(props.versions, props.activeVersion))

const accounts = computed(() => {
  if (props.activeVersion === 0) {
    return props.selectedAccounts.filter(account => !accountHasVersion(props.versions, account.id))
  }

  return props.selectedAccounts.filter(account => account.id === props.activeVersion)
})

const providers = computed(() => {
  const keys = [...new Set(accounts.value.map(account => account.provider))]

  return keys.filter(key => PROVIDERS[key]).map(key => ({ key, ...PROVIDERS[key] }))
})

const valueOf = (provider, field) => {
  const stored = version.value?.options?.[provider]?.[field.key]

  return stored === undefined || stored === null ? field.default : stored
}

const setValue = (provider, key, value) => {
  const current = version.value

  if (!current.options || Array.isArray(current.options)) {
    current.options = {}
  }

  current.options[provider] = { ...(current.options[provider] || {}), [key]: value }
}

const isVisible = (provider, field) => {
  if (!field.visible) {
    return true
  }

  const values = Object.fromEntries(
    PROVIDERS[provider].fields.map(item => [item.key, valueOf(provider, item)])
  )

  return field.visible(values)
}
</script>
<template>
  <Panel v-if="version && providers.length">
    <template #title>Network options</template>

    <fieldset :disabled="!editable" class="flex flex-col gap-base">
      <section v-for="provider in providers" :key="provider.key">
        <div class="flex items-center gap-xs text-sm font-semibold">
          <ProviderIcon :provider="provider.key" />
          {{ provider.name }}
        </div>

        <template v-for="field in provider.fields" :key="field.key">
          <HorizontalGroup v-if="isVisible(provider.key, field)" class="mt-s">
            <template v-if="field.type !== 'checkbox'" #title>
              <Label :for="`option-${provider.key}-${field.key}`">{{ field.label }}</Label>
            </template>

            <Select
              v-if="field.type === 'select'"
              :id="`option-${provider.key}-${field.key}`"
              :model-value="valueOf(provider.key, field)"
              @update:model-value="setValue(provider.key, field.key, $event)"
            >
              <option v-for="choice in field.choices" :key="choice.value" :value="choice.value">
                {{ choice.label }}
              </option>
            </Select>

            <Label v-else-if="field.type === 'checkbox'" wraps-control>
              <Checkbox
                :checked="valueOf(provider.key, field)"
                @update:checked="setValue(provider.key, field.key, $event)"
              />
              {{ field.label }}
            </Label>

            <Input
              v-else
              :id="`option-${provider.key}-${field.key}`"
              :model-value="valueOf(provider.key, field)"
              :type="field.type"
              :maxlength="field.maxlength"
              :placeholder="field.placeholder"
              @update:model-value="setValue(provider.key, field.key, $event)"
            />

            <template v-if="field.help" #footer>
              <p class="text-xs text-fg-neutral-secondary">{{ field.help }}</p>
            </template>
          </HorizontalGroup>
        </template>
      </section>
    </fieldset>
  </Panel>
</template>
