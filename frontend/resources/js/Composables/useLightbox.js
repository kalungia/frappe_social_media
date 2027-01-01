import { reactive } from 'vue'

const state = reactive({
  show: false,
  items: [],
  index: 0
})

export default function useLightbox() {
  const open = (items, index = 0) => {
    const list = (Array.isArray(items) ? items : [items]).filter(Boolean)
    if (!list.length) return
    Object.assign(state, { items: list, index: Math.max(0, Math.min(index, list.length - 1)), show: true })
  }

  const close = () => {
    state.show = false
  }

  return { lightbox: state, open, close }
}
