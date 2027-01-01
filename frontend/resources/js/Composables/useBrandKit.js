import { ref } from 'vue'
import { router } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'

export default function useBrandKit() {
  const { notify } = useNotifications()
  const saving = ref(false)
  const errors = ref({})

  const save = (section, data, { onSuccess = () => {}, message = 'Saved' } = {}) => {
    saving.value = true
    errors.value = {}
    router.put(route('social.brandKit.update'), { section, data }, {
      preserveScroll: true,
      preserveState: true,
      onSuccess() {
        if (message) notify('success', message)
        onSuccess()
      },
      onError(result) {
        errors.value = result
        notify('error', Object.values(result)[0] || 'Could not save')
      },
      onFinish() {
        saving.value = false
      }
    })
  }

  return { save, saving, errors }
}
