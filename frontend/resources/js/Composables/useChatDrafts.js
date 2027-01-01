import { reactive } from 'vue'

const drafts = reactive({})
const pending = {}

export default function useChatDrafts() {
  const load = (post, version) => {
    const key = `${post}:${version}`
    if (drafts[post]?.version >= version || pending[key]) return pending[key]
    pending[key] = axios
      .get(route('social.ai.draft', { post }))
      .then((response) => {
        if (!drafts[post] || drafts[post].version < version) drafts[post] = { version, post: response.data.post, missing: false }
      })
      .catch(() => {
        drafts[post] = { version, post: null, missing: true }
      })
      .finally(() => {
        delete pending[key]
      })
    return pending[key]
  }

  return { drafts, load }
}
