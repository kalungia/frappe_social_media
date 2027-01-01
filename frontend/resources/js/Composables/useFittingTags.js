import { computed, nextTick, ref, watch } from 'vue'

const widthCache = new Map()

let availableWidth = 0

const GAP = 8
const OVERFLOW_TRIGGER_WIDTH = 56

const countThatFits = widths => {
  const total = widths.reduce((sum, width) => sum + width, GAP * (widths.length - 1))

  if (total <= availableWidth) {
    return widths.length
  }

  const budget = availableWidth - OVERFLOW_TRIGGER_WIDTH
  let used = 0
  let count = 0

  for (const width of widths) {
    const next = used + (count ? GAP : 0) + width

    if (next > budget) {
      break
    }

    used = next
    count++
  }

  return Math.max(count, 1)
}

export default function useFittingTags(tags, containerRef) {
  const visibleCount = ref(tags.value.length)

  const applyFit = () => {
    visibleCount.value = countThatFits(tags.value.map(tag => widthCache.get(tag.name)))
  }

  const measure = () => {
    const container = containerRef.value

    if (!container) {
      return
    }

    availableWidth = container.clientWidth

    tags.value.forEach((tag, index) => {
      const element = container.children[index]

      if (element) {
        widthCache.set(tag.name, Math.ceil(element.getBoundingClientRect().width))
      }
    })

    applyFit()
  }

  const resolve = () => {
    if (tags.value.length < 2) {
      visibleCount.value = tags.value.length
      return
    }

    if (availableWidth && tags.value.every(tag => widthCache.has(tag.name))) {
      applyFit()
      return
    }

    visibleCount.value = tags.value.length
    nextTick(measure)
  }

  resolve()

  watch(tags, resolve)

  return {
    visibleTags: computed(() => tags.value.slice(0, visibleCount.value)),
    hiddenTags: computed(() => tags.value.slice(visibleCount.value))
  }
}
