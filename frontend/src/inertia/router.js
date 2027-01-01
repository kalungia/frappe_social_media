import { reactive, shallowRef, nextTick } from 'vue'
import NProgress from 'nprogress'
import { dispatch } from './transport'

export const page = reactive({
  component: null,
  props: { errors: {} },
  url: '',
  version: null,
  deferredProps: {},
})

export const pageComponent = shallowRef(null)
export const pageKey = shallowRef(0)

let resolveComponent = null
let activeController = null
const events = new EventTarget()

export function setResolver(fn) {
  resolveComponent = fn
}

function fire(name, detail) {
  const event = new CustomEvent(name, { detail, cancelable: true })
  events.dispatchEvent(event)
  document.dispatchEvent(new CustomEvent(`inertia:${name}`, { detail, cancelable: true }))
  return !event.defaultPrevented
}

function normalizeUrl(url) {
  const u = new URL(url, window.location.origin)
  return u.pathname + u.search + u.hash
}

function mergeQuery(url, data) {
  const u = new URL(url, window.location.origin)
  const append = (key, value) => {
    if (value === undefined || value === null || value === '') return
    if (Array.isArray(value)) value.forEach((v) => append(`${key}[]`, v))
    else if (typeof value === 'object') Object.entries(value).forEach(([k, v]) => append(`${key}[${k}]`, v))
    else u.searchParams.append(key, value)
  }
  Object.entries(data || {}).forEach(([key, value]) => {
    u.searchParams.delete(key)
    u.searchParams.delete(`${key}[]`)
    append(key, value)
  })
  return u.pathname + u.search
}

async function setPage(newPage, { preserveState = false, preserveScroll = false, replace = false } = {}) {
  const component = await resolveComponent(newPage.component)
  const sameComponent = page.component === newPage.component

  Object.assign(page, {
    component: newPage.component,
    props: { errors: {}, ...newPage.props },
    url: newPage.url,
    version: newPage.version ?? null,
    deferredProps: newPage.deferredProps || {},
  })

  if (!sameComponent || !preserveState) pageKey.value++
  pageComponent.value = component

  const state = JSON.parse(JSON.stringify(page))
  if (replace || normalizeUrl(window.location.href) === newPage.url) {
    window.history.replaceState(state, '', newPage.url)
  } else {
    window.history.pushState(state, '', newPage.url)
  }

  await nextTick()
  if (!preserveScroll) window.scrollTo(0, 0)
  fire('navigate', { page })
  loadDeferredProps()
}

function loadDeferredProps() {
  const groups = page.deferredProps || {}
  Object.values(groups).forEach((props) => {
    router.reload({ only: props, preserveScroll: true, async: true })
  })
}

export async function visit(url, options = {}) {
  const {
    method = 'get',
    data = {},
    only = [],
    except = [],
    headers = {},
    replace = false,
    preserveScroll = false,
    preserveState = false,
    async = false,
    showProgress = !async,
    onCancelToken = () => {},
    onBefore = () => {},
    onStart = () => {},
    onSuccess = () => {},
    onError = () => {},
    onFinish = () => {},
    onCancel = () => {},
  } = options

  let targetUrl = normalizeUrl(url?.toString?.() ?? url)
  let body = data
  if (method.toLowerCase() === 'get') {
    targetUrl = mergeQuery(targetUrl, data)
    body = {}
  }

  const visitObj = { url: targetUrl, method, data: body, only, except, preserveState, preserveScroll, replace }
  if (onBefore(visitObj) === false || !fire('before', { visit: visitObj })) return

  if (!async && activeController) {
    activeController.cancelled = true
    activeController.onCancel?.()
  }
  const controller = { cancelled: false, onCancel }
  if (!async) activeController = controller
  onCancelToken({ cancel: () => (controller.cancelled = true) })

  fire('start', { visit: visitObj })
  onStart(visitObj)
  if (showProgress) NProgress.start()

  try {
    const partial = only.length ? page.component : null
    const response = await dispatch({ method, url: targetUrl, data: body, only, partialComponent: partial, headers })
    if (controller.cancelled) return

    if (response?.type === 'location') {
      window.location.href = response.url
      return
    }

    if (response?.type === 'page') {
      const newPage = response.page
      const isPartial = only.length && newPage.component === page.component
      if (isPartial) {
        Object.assign(page.props, newPage.props)
        if (newPage.props.errors) page.props.errors = newPage.props.errors
        fire('navigate', { page })
      } else {
        const hasErrors = Object.keys(newPage.props?.errors || {}).length > 0
        const keepState =
          typeof preserveState === 'function'
            ? preserveState(newPage)
            : preserveState === 'errors'
              ? hasErrors
              : preserveState || hasErrors
        const keepScroll =
          typeof preserveScroll === 'function'
            ? preserveScroll(newPage)
            : preserveScroll === 'errors'
              ? hasErrors
              : preserveScroll || hasErrors
        await setPage(newPage, { preserveState: keepState, preserveScroll: keepScroll, replace })
      }

      const errors = page.props.errors || {}
      if (Object.keys(errors).length) {
        fire('error', { errors })
        onError(errors)
      } else {
        fire('success', { page })
        await onSuccess(page)
      }
      return
    }

    const message = response?.data?.message || 'Something went wrong.'
    fire('invalid', { response })
    page.props.flash = { ...(page.props.flash || {}), error: message }
    onError({ message })
  } finally {
    if (!controller.cancelled) {
      if (showProgress) NProgress.done()
      fire('finish', { visit: visitObj })
      onFinish(visitObj)
    }
    if (activeController === controller) activeController = null
  }
}

export const router = {
  visit,
  get: (url, data = {}, options = {}) => visit(url, { ...options, method: 'get', data }),
  post: (url, data = {}, options = {}) => visit(url, { ...options, method: 'post', data }),
  put: (url, data = {}, options = {}) => visit(url, { ...options, method: 'put', data }),
  patch: (url, data = {}, options = {}) => visit(url, { ...options, method: 'patch', data }),
  delete: (url, options = {}) => visit(url, { ...options, method: 'delete' }),
  reload: (options = {}) =>
    visit(window.location.pathname + window.location.search, {
      preserveScroll: true,
      preserveState: true,
      ...options,
      method: 'get',
    }),
  replace: (newPage) => setPage({ ...page, ...newPage }, { preserveState: true, preserveScroll: true, replace: true }),
  on(type, callback) {
    events.addEventListener(type, callback)
    return () => events.removeEventListener(type, callback)
  },
  cancel() {
    if (activeController) activeController.cancelled = true
  },
}

window.addEventListener('popstate', async (event) => {
  if (!event.state?.component) {
    router.get(window.location.pathname + window.location.search, {}, { replace: true })
    return
  }
  const component = await resolveComponent(event.state.component)
  Object.assign(page, event.state)
  pageKey.value++
  pageComponent.value = component
  await nextTick()
  fire('navigate', { page })
})

export async function loadInitialPage() {
  const response = await dispatch({ method: 'get', url: window.location.pathname + window.location.search })
  if (response?.type === 'location') {
    window.location.href = response.url
    return null
  }
  if (response?.type !== 'page') {
    return {
      component: 'ErrorPage',
      props: { title: 'Error', text: response?.data?.message || 'Something went wrong.', errors: {} },
      url: window.location.pathname,
    }
  }
  return response.page
}

export async function bootPage(initialPage) {
  await setPage(initialPage, { replace: true, preserveScroll: true })
}
