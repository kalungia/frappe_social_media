<script setup>
import { computed } from 'vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import Panel from '@/Components/Surface/Panel.vue'
import StatCard from './StatCard.vue'
import Delta from './Delta.vue'
import ChannelCell from './ChannelCell.vue'
import { day, short } from './format'

const props = defineProps({
  reach: { type: Object, required: true }
})

const rows = computed(() => props.reach.accounts.filter((row) => row.available))
const without = computed(() => props.reach.accounts.filter((row) => !row.available))

const columns = [
  { key: 'today', label: 'Today' },
  { key: 'yesterday', label: 'Yesterday' },
  { key: '7_days', label: '7 days' },
  { key: '30_days', label: '30 days' }
]
</script>
<template>
  <section class="flex flex-col gap-s" aria-labelledby="reach-title">
    <div class="flex items-baseline justify-between gap-s">
      <h2 id="reach-title" class="text-lg font-semibold">Reach</h2>
      <span class="text-sm text-fg-neutral-secondary">Views of your posts</span>
    </div>

    <div class="grid grid-cols-2 lg:grid-cols-3 gap-s">
      <StatCard label="Today so far" :stat="reach.cards.today" :signed-value="false" />
      <StatCard label="Yesterday" :stat="reach.cards.yesterday" :signed-value="false" />
      <StatCard
        class="col-span-2 lg:col-span-1"
        :label="reach.cards.since.date ? `Since ${day(reach.cards.since.date)}` : 'Since you started'"
        :stat="reach.cards.since"
        :signed-value="false"
        :hint="reach.cards.since.per_day !== null ? `${short(reach.cards.since.per_day)} a day` : ''"
      />
    </div>

    <Panel v-if="reach.accounts.length" :with-padding="false">
      <template #title>By channel</template>
      <div class="overflow-x-auto">
        <table class="min-w-full text-sm">
          <thead class="text-xs text-fg-neutral-secondary">
            <tr class="border-b border-border">
              <th scope="col" class="px-base py-xs text-left font-medium">Channel</th>
              <th v-for="column in columns" :key="column.key" scope="col" class="px-base py-xs text-right font-medium">
                {{ column.label }}
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border-light-neutral">
            <tr v-for="row in rows" :key="row.account.id" class="align-top">
              <td class="px-base py-s min-w-56">
                <ChannelCell :account="row.account" :since="row.short_history ? row.since : null" />
              </td>
              <template v-if="row.since">
                <td v-for="column in columns" :key="column.key" class="px-base py-s">
                  <Delta :window="row[column.key]" :signed-value="false" />
                </td>
              </template>
              <td
                v-for="column in row.since ? [] : columns"
                :key="column.key"
                class="px-base py-s text-right text-fg-neutral-secondary"
              >
                <span v-tooltip="row.reason" class="cursor-help underline decoration-dotted underline-offset-4">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="without.length" class="flex flex-wrap items-center gap-xs border-t border-border px-base py-s text-xs text-fg-neutral-secondary">
        <span>No views from</span>
        <span
          v-for="row in without"
          :key="row.account.id"
          v-tooltip="row.reason"
          class="inline-flex cursor-help items-center gap-xxs rounded-full border border-border px-xs py-px [&>svg]:size-3.5"
        >
          <ProviderIcon :provider="row.account.provider" />
          {{ row.account.name }}
        </span>
      </div>
    </Panel>
  </section>
</template>
