<script setup>
import { computed } from 'vue'
import Panel from '@/Components/Surface/Panel.vue'
import StatCard from './StatCard.vue'
import Delta from './Delta.vue'
import ChannelCell from './ChannelCell.vue'
import FollowersChart from './FollowersChart.vue'
import { fmt, short } from './format'

const props = defineProps({
  followers: { type: Object, required: true },
  dayProgress: { type: Number, default: 0 }
})

const pace = computed(() => {
  const today = props.followers.cards.today.value
  if (today === null || today === undefined || props.dayProgress < 0.1) return ''
  const projected = Math.round(today / props.dayProgress)
  return `On pace for ${projected > 0 ? '+' : projected < 0 ? '−' : ''}${short(Math.abs(projected))}`
})

const columns = [
  { key: 'today', label: 'Today' },
  { key: 'yesterday', label: 'Yesterday' },
  { key: '7_days', label: '7 days' },
  { key: '30_days', label: '30 days' }
]
</script>
<template>
  <section class="flex flex-col gap-s" aria-labelledby="followers-title">
    <div class="flex items-baseline justify-between gap-s">
      <h2 id="followers-title" class="text-lg font-semibold">Followers</h2>
      <span v-if="followers.tracked" class="text-sm text-fg-neutral-secondary tabular-nums">{{ fmt(followers.total) }} in total</span>
    </div>

    <div class="grid grid-cols-2 lg:grid-cols-4 gap-s">
      <StatCard label="Today so far" :stat="followers.cards.today" :hint="pace" />
      <StatCard label="Yesterday" :stat="followers.cards.yesterday" />
      <StatCard label="Last 7 days" :stat="followers.cards['7_days']" />
      <StatCard label="Last 30 days" :stat="followers.cards['30_days']" />
    </div>

    <Panel v-if="followers.tracked">
      <template #title>New followers per day</template>
      <template #description>Last 30 days, by account</template>
      <FollowersChart :chart="followers.chart" />
    </Panel>

    <Panel v-if="followers.tracked" :with-padding="false">
      <template #title>By channel</template>
      <div class="overflow-x-auto">
        <table class="min-w-full text-sm">
          <thead class="text-xs text-fg-neutral-secondary">
            <tr class="border-b border-border">
              <th scope="col" class="px-base py-xs text-left font-medium">Channel</th>
              <th scope="col" class="px-base py-xs text-right font-medium">Total</th>
              <th v-for="column in columns" :key="column.key" scope="col" class="px-base py-xs text-right font-medium">
                {{ column.label }}
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border-light-neutral">
            <tr v-for="row in followers.accounts" :key="row.account.id" class="align-top">
              <td class="px-base py-s min-w-56">
                <ChannelCell :account="row.account" :since="row.short_history ? row.since : null" />
              </td>
              <td class="px-base py-s text-right tabular-nums font-medium">{{ fmt(row.total) }}</td>
              <td v-for="column in columns" :key="column.key" class="px-base py-s">
                <Delta :window="row[column.key]" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Panel>

    <div v-else class="rounded-default border border-dashed border-border px-base py-l text-center text-sm text-fg-neutral-secondary">
      Followers are counted every few hours once an account is connected.
    </div>
  </section>
</template>
