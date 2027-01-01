import { reactive } from 'vue'
import { usePage } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'

const known = reactive({})
const loading = new Set()

export default function useChatMedia() {
  const { notify } = useNotifications()

  const remember = (items) => {
    for (const item of items) known[String(item.id)] = item
    return items
  }

  const load = (ids) => {
    const missing = ids.map(String).filter((id) => !known[id] && !loading.has(id))
    if (!missing.length) return Promise.resolve()
    missing.forEach((id) => loading.add(id))
    return axios
      .get(route('social.ai.media'), { params: { ids: missing.join(',') } })
      .then((response) => remember(response.data.media))
      .catch(() => {})
      .finally(() => missing.forEach((id) => loading.delete(id)))
  }

  const itemsFor = (ids) => ids.map((id) => known[String(id)]).filter(Boolean)

  const isImage = (file) => file.type.startsWith('image/') && usePage().props.social.mime_types.includes(file.type)

  const upload = async (files) => {
    const images = Array.from(files || []).filter(isImage)
    if (images.length < Array.from(files || []).length) notify('error', 'Only images can go into the chat.')
    const uploaded = []
    for (const file of images) {
      const data = new FormData()
      data.append('file', file, file.name || 'pasted-image.png')
      try {
        const response = await axios.post(route('social.media.upload'), data)
        uploaded.push(response.data)
      } catch (error) {
        notify('error', error.response?.data?.errors?.file?.[0] || error.response?.data?.message || `${file.name || 'The image'} could not be uploaded.`)
      }
    }
    return remember(uploaded)
  }

  return { known, remember, load, itemsFor, upload }
}
