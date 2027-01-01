<script setup>
import { computed } from 'vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import ConsistencyHeatmap from '@/Components/Widgets/ConsistencyHeatmap.vue'

const props = defineProps({
  consistency: { type: Object, required: true }
})

const streak = computed(() => {
  const count = props.consistency.current_streak
  return count === 1 ? '1 day streak' : `${count} day streak`
})
</script>
<template>
  <section class="flex flex-col gap-s" aria-labelledby="consistency-title">
    <div class="flex items-baseline justify-between gap-s">
      <h2 id="consistency-title" class="text-lg font-semibold">Consistency</h2>
      <div class="flex items-center gap-s text-sm text-fg-neutral-secondary">
        <span>{{ consistency.active_days }} of the last {{ consistency.total_days }} days had a post</span>
        <Badge v-if="consistency.current_streak" variant="success">{{ streak }}</Badge>
      </div>
    </div>
    <ConsistencyHeatmap :consistency="consistency" :titled="false" />
  </section>
</template>
