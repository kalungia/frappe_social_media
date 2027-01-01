import { computed, defineComponent, h, reactive, watch, onMounted } from 'vue'
import NProgress from 'nprogress'
import cloneDeep from 'lodash/cloneDeep'
import isEqual from 'lodash/isEqual'
import { page, pageComponent, pageKey, router, setResolver, loadInitialPage, bootPage } from './router'

export { router }

let titleCallback = (title) => title

export function usePage() {
  return page
}

const App = defineComponent({
  name: 'Inertia',
  setup() {
    return () => {
      const component = pageComponent.value
      if (!component) return null
      const child = h(component, { ...page.props, key: pageKey.value })
      const layout = component.layout
      if (!layout) return child
      if (typeof layout === 'function' && !layout.render && !layout.setup && !layout.__name) {
        return layout(h, child)
      }
      const layouts = Array.isArray(layout) ? layout : [layout]
      return layouts.reduceRight((children, Layout) => h(Layout, { ...page.props }, () => children), child)
    }
  },
})

const plugin = {
  install(app) {
    Object.defineProperty(app.config.globalProperties, '$page', { get: () => page })
    app.config.globalProperties.$inertia = router
    app.component('InertiaLink', Link)
    app.component('InertiaHead', Head)
  },
}

export async function createInertiaApp({ resolve, setup, title, progress }) {
  if (title) titleCallback = title
  if (progress !== false) {
    NProgress.configure({ showSpinner: progress?.showSpinner ?? false })
    if (progress?.color) document.documentElement.style.setProperty('--inertia-progress-color', progress.color)
  }

  const resolveComponent = async (name) => {
    const module = await resolve(name)
    return module.default || module
  }
  setResolver(resolveComponent)

  const initialPage = await loadInitialPage()
  if (!initialPage) return
  await bootPage(initialPage)

  return setup({
    el: document.getElementById('app'),
    App,
    props: { initialPage, resolveComponent },
    plugin,
  })
}

export const Head = defineComponent({
  name: 'Head',
  props: { title: { type: String, default: '' } },
  setup(props, { slots }) {
    const apply = () => {
      let title = props.title
      if (!title && slots.default) {
        const titleNode = slots.default().find((n) => n.type === 'title')
        if (titleNode) title = typeof titleNode.children === 'string' ? titleNode.children : ''
      }
      if (title) document.title = titleCallback(title)
    }
    onMounted(apply)
    watch(() => props.title, apply)
    return () => null
  },
})

export const Link = defineComponent({
  name: 'Link',
  props: {
    as: { type: String, default: 'a' },
    href: { type: [String, Object], required: true },
    method: { type: String, default: 'get' },
    data: { type: Object, default: () => ({}) },
    replace: { type: Boolean, default: false },
    preserveScroll: { type: [Boolean, Function, String], default: false },
    preserveState: { type: [Boolean, Function, String], default: null },
    only: { type: Array, default: () => [] },
    except: { type: Array, default: () => [] },
    headers: { type: Object, default: () => ({}) },
    prefetch: { type: [Boolean, String, Array], default: false },
  },
  setup(props, { slots, attrs }) {
    return () => {
      const as = props.as.toLowerCase()
      const method = props.method.toLowerCase()
      const href = typeof props.href === 'object' ? props.href.url : props.href
      const tag = method !== 'get' && as === 'a' ? 'button' : as
      return h(
        tag,
        {
          ...attrs,
          ...(tag === 'a' ? { href } : {}),
          ...(tag === 'button' ? { type: 'button' } : {}),
          onClick: (event) => {
            const external = tag === 'a' && attrs.target === '_blank'
            const modified = event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0
            if (external || (tag === 'a' && modified)) return
            event.preventDefault()
            router.visit(href, {
              method,
              data: props.data,
              replace: props.replace,
              preserveScroll: props.preserveScroll,
              preserveState: props.preserveState ?? method !== 'get',
              only: props.only,
              except: props.except,
              headers: props.headers,
            })
          },
        },
        slots.default?.(),
      )
    }
  },
})

export const Deferred = defineComponent({
  name: 'Deferred',
  props: { data: { type: [String, Array], required: true } },
  setup(props, { slots }) {
    const keys = computed(() => (Array.isArray(props.data) ? props.data : [props.data]))
    return () => {
      const loaded = keys.value.every((key) => page.props[key] !== undefined)
      return loaded ? slots.default?.() : slots.fallback?.()
    }
  },
})

export function useForm(...args) {
  const data = (typeof args[0] === 'string' ? args[1] : args[0]) || {}
  let defaults = cloneDeep(typeof data === 'function' ? data() : data)
  let transform = (d) => d
  let recentlySuccessfulTimeout = null

  const form = reactive({
    ...cloneDeep(defaults),
    errors: {},
    hasErrors: false,
    processing: false,
    progress: null,
    wasSuccessful: false,
    recentlySuccessful: false,
    isDirty: false,

    data() {
      return Object.keys(defaults).reduce((carry, key) => {
        carry[key] = this[key]
        return carry
      }, {})
    },
    transform(callback) {
      transform = callback
      return this
    },
    defaults(fieldOrFields, maybeValue) {
      if (fieldOrFields === undefined) defaults = cloneDeep(this.data())
      else if (typeof fieldOrFields === 'string') defaults[fieldOrFields] = cloneDeep(maybeValue)
      else Object.assign(defaults, cloneDeep(fieldOrFields))
      return this
    },
    reset(...fields) {
      const clone = cloneDeep(defaults)
      const keys = fields.length ? fields : Object.keys(clone)
      keys.forEach((key) => (this[key] = clone[key]))
      return this
    },
    setError(fieldOrFields, maybeValue) {
      const errors = typeof fieldOrFields === 'string' ? { [fieldOrFields]: maybeValue } : fieldOrFields
      this.errors = { ...this.errors, ...errors }
      this.hasErrors = Object.keys(this.errors).length > 0
      return this
    },
    clearErrors(...fields) {
      this.errors = fields.length
        ? Object.fromEntries(Object.entries(this.errors).filter(([key]) => !fields.includes(key)))
        : {}
      this.hasErrors = Object.keys(this.errors).length > 0
      return this
    },
    submit(method, url, options = {}) {
      const payload = transform(this.data())
      return router.visit(url, {
        ...options,
        method,
        data: payload,
        preserveState: options.preserveState ?? true,
        onStart: (visit) => {
          this.processing = true
          this.wasSuccessful = false
          this.recentlySuccessful = false
          clearTimeout(recentlySuccessfulTimeout)
          return options.onStart?.(visit)
        },
        onSuccess: async (p) => {
          this.processing = false
          this.clearErrors()
          this.wasSuccessful = true
          this.recentlySuccessful = true
          recentlySuccessfulTimeout = setTimeout(() => (this.recentlySuccessful = false), 2000)
          const result = await options.onSuccess?.(p)
          defaults = cloneDeep(this.data())
          this.isDirty = false
          return result
        },
        onError: (errors) => {
          this.processing = false
          this.clearErrors().setError(errors)
          return options.onError?.(errors)
        },
        onCancel: () => {
          this.processing = false
          return options.onCancel?.()
        },
        onFinish: (visit) => {
          this.processing = false
          return options.onFinish?.(visit)
        },
      })
    },
    get(url, options) {
      return this.submit('get', url, options)
    },
    post(url, options) {
      return this.submit('post', url, options)
    },
    put(url, options) {
      return this.submit('put', url, options)
    },
    patch(url, options) {
      return this.submit('patch', url, options)
    },
    delete(url, options) {
      return this.submit('delete', url, options)
    },
    cancel() {
      router.cancel()
    },
  })

  watch(
    () => form.data(),
    (value) => {
      form.isDirty = !isEqual(value, defaults)
    },
    { deep: true },
  )

  return form
}

export function usePoll() {
  return { start() {}, stop() {} }
}
export function useRemember(data) {
  return reactive(data)
}

