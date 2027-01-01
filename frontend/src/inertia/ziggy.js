function config() {
  return window.Ziggy || { url: window.location.origin, routes: {} }
}

function encode(value) {
  return encodeURIComponent(value).replace(/%2F/gi, '/')
}

function buildQuery(params) {
  const search = new URLSearchParams()
  const append = (key, value) => {
    if (value === undefined || value === null) return
    if (Array.isArray(value)) value.forEach((v) => append(`${key}[]`, v))
    else if (typeof value === 'object') Object.entries(value).forEach(([k, v]) => append(`${key}[${k}]`, v))
    else search.append(key, typeof value === 'boolean' ? Number(value) : value)
  }
  Object.entries(params).forEach(([k, v]) => append(k, v))
  const query = search.toString()
  return query ? `?${query}` : ''
}

class Router {
  current(name) {
    const { routes } = config()
    const path = window.location.pathname.replace(/^\/+|\/+$/g, '')
    const match = Object.entries(routes).find(([, route]) => {
      const pattern = route.uri.replace(/^\/+|\/+$/g, '').replace(/\{[^}?]+\?\}/g, '[^/]*').replace(/\/?\{[^}]+\}/g, '/[^/]+')
      return new RegExp(`^${pattern}/?$`).test(path)
    })
    if (!name) return match?.[0]
    const regex = new RegExp(`^${name.replace(/\./g, '\\.').replace(/\*/g, '.*')}$`)
    return !!match && regex.test(match[0])
  }
  has(name) {
    return name in config().routes
  }
}

export function route(name, params = {}, absolute = true) {
  if (name === undefined) return new Router()

  const { url, routes } = config()
  const definition = routes[name]
  if (!definition) throw new Error(`Ziggy error: route '${name}' is not in the route list.`)

  const segments = [...definition.uri.matchAll(/\{([^}?]+)(\?)?\}/g)].map((m) => ({ name: m[1], optional: !!m[2] }))

  let values = {}
  if (params === null || params === undefined) values = {}
  else if (Array.isArray(params)) segments.forEach((s, i) => params[i] !== undefined && (values[s.name] = params[i]))
  else if (typeof params !== 'object') values = segments.length ? { [segments[0].name]: params } : {}
  else values = { ...params }

  let uri = definition.uri
  segments.forEach((segment) => {
    let value = values[segment.name]
    if (value && typeof value === 'object') value = value.uuid ?? value.id
    delete values[segment.name]
    if (value === undefined || value === null || value === '') {
      if (!segment.optional) throw new Error(`Ziggy error: '${segment.name}' parameter is required for route '${name}'.`)
      uri = uri.replace(new RegExp(`/?\\{${segment.name}\\?\\}`), '')
    } else {
      uri = uri.replace(new RegExp(`\\{${segment.name}\\??\\}`), encode(value))
    }
  })

  const path = `/${uri.replace(/^\/+/, '')}`.replace(/\/+$/, '') || '/'
  return `${absolute ? url.replace(/\/$/, '') : ''}${path}${buildQuery(values)}`
}

export const ZiggyVue = {
  install(app) {
    app.config.globalProperties.route = route
    app.provide('route', route)
  },
}

window.route = route
