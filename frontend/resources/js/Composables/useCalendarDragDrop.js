import { computed, ref } from 'vue'
import { parseISO } from 'date-fns'
import { isDateTimePast } from '@/helpers'
import useNotifications from '@/Composables/useNotifications'

const MOVABLE_STATUSES = ['DRAFT', 'SCHEDULED']

const SNAP_MINUTES = 15

const useCalendarDragDrop = timeZone => {
  const { notify } = useNotifications()

  const draggedPost = ref(null)
  const activeSlot = ref(null)

  const dragging = computed(() => draggedPost.value !== null)

  let refusedAt = null

  const canDrag = post => MOVABLE_STATUSES.includes(post.status)

  const isDragged = post => draggedPost.value?.id === post.id

  const isSlot = (slot, date, hour) => {
    if (!slot || slot.date !== date) {
      return false
    }

    return hour === null || slot.time.slice(0, 2) === hour.slice(0, 2)
  }

  const isActiveSlot = (date, hour = null) =>
    !activeSlot.value?.refused && isSlot(activeSlot.value, date, hour)

  const isActiveExact = (date, time) =>
    !activeSlot.value?.refused && activeSlot.value?.date === date && activeSlot.value?.time === time

  const isRefusedSlot = (date, hour = null) =>
    !!activeSlot.value?.refused && isSlot(activeSlot.value, date, hour)

  const snapToPointer = (element, event, hour) => {
    const { top, height } = element.getBoundingClientRect()

    if (!height) {
      return hour
    }

    const steps = Math.round(((event.clientY - top) / height) * (60 / SNAP_MINUTES))
    const minutes = Math.min(Math.max(steps, 0), 60 / SNAP_MINUTES - 1) * SNAP_MINUTES

    return `${hour.slice(0, 2)}:${String(minutes).padStart(2, '0')}`
  }

  const resolveSlot = event => {
    const element = event.target.closest('[data-drop-date]')

    if (!element) {
      return null
    }

    const { dropDate, dropTime, dropExact } = element.dataset

    if (dropTime && dropExact !== undefined) {
      return { date: dropDate, time: dropTime, exact: true }
    }

    if (!dropTime) {
      return { date: dropDate, time: draggedPost.value.scheduled_at.time }
    }

    return { date: dropDate, time: snapToPointer(element, event, dropTime) }
  }

  const isDroppable = slot => {
    if (!slot) {
      return false
    }

    return !isDateTimePast(parseISO(`${slot.date} ${slot.time}`), timeZone)
  }

  const startDrag = (event, post) => {
    if (!canDrag(post)) {
      event.preventDefault()

      return
    }

    draggedPost.value = post

    event.dataTransfer.effectAllowed = 'move'

    event.dataTransfer.setData('text/plain', post.id)

    const { left, top } = event.currentTarget.getBoundingClientRect()

    event.dataTransfer.setDragImage(event.currentTarget, event.clientX - left, event.clientY - top)
  }

  const endDrag = () => {
    if (draggedPost.value && refusedAt) {
      notify('error', "A post can't be moved into the past. Pick a later day or time.")
    }

    refusedAt = null
    draggedPost.value = null
    activeSlot.value = null
  }

  const dragOver = event => {
    if (!draggedPost.value) {
      return
    }

    const slot = resolveSlot(event)

    refusedAt = slot && !isDroppable(slot) ? slot : null

    if (!isDroppable(slot)) {
      activeSlot.value = slot ? { ...slot, refused: true } : null
      event.dataTransfer.dropEffect = 'none'

      return
    }

    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'

    if (
      activeSlot.value?.refused ||
      activeSlot.value?.date !== slot.date ||
      activeSlot.value.time !== slot.time ||
      !!activeSlot.value.exact !== !!slot.exact
    ) {
      activeSlot.value = slot
    }
  }

  const dragLeave = event => {
    if (event.currentTarget.contains(event.relatedTarget)) {
      return
    }

    if (event.relatedTarget) {
      refusedAt = null
    }

    activeSlot.value = null
  }

  const isStillAt = (post, { date, time }) =>
    post.scheduled_at.date === date && post.scheduled_at.time === time

  const move = (post, slot) => {
    const previousSchedule = post.scheduled_at
    const previousStatus = post.status

    post.scheduled_at = { ...previousSchedule, date: slot.date, time: slot.time }

    const restore = () => {
      if (!isStillAt(post, slot)) {
        return
      }

      post.scheduled_at = previousSchedule
      post.status = previousStatus
    }

    return axios
      .patch(route('social.posts.scheduledAt', { post: post.id }), { date: slot.date, time: slot.time })
      .then(({ data }) => {
        if (!isStillAt(post, slot)) {
          return
        }

        post.scheduled_at = data.scheduled_at
        post.status = data.status

        notify('success', `Moved to ${data.scheduled_at.human}`, null, { group: 'calendar-move' })
      })
      .catch(error => {
        restore()

        if (error.response?.status === 422) {
          notify('error', error.response.data.errors)
          return
        }

        notify('error', error.response?.data?.message || 'The post could not be moved.')
      })
  }

  const drop = event => {
    event.preventDefault()

    const post = draggedPost.value

    if (!post) {
      return
    }

    const slot = resolveSlot(event)

    endDrag()

    if (!slot || isStillAt(post, slot)) {
      return
    }

    if (!isDroppable(slot)) {
      notify('error', "A post can't be moved into the past. Pick a later day or time.")
      return
    }

    move(post, slot)
  }

  return {
    activeSlot,
    dragging,
    canDrag,
    isDragged,
    isActiveSlot,
    isActiveExact,
    isRefusedSlot,
    isDroppable,
    move,
    startDrag,
    endDrag,
    dragOver,
    dragLeave,
    drop
  }
}

export default useCalendarDragDrop
