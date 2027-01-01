import axios from 'axios'
import { dispatch } from './transport'

function parseData(data) {
  if (typeof data === 'string') {
    try {
      return JSON.parse(data)
    } catch {
      return {}
    }
  }
  return data || {}
}

export function frappeAdapter(config) {
  const url = axios.getUri({ url: config.url, params: config.params, baseURL: config.baseURL })
  const method = (config.method || 'get').toLowerCase()

  return dispatch({
    method,
    url,
    data: method === 'get' ? {} : parseData(config.data),
    headers: { 'X-Inertia': false },
  }).then((response) => {
    const result = {
      data: response?.type === 'page' ? response.page : response?.data,
      status: response?.status ?? 200,
      statusText: '',
      headers: {},
      config,
      request: { responseURL: url },
    }
    if (result.status >= 400) {
      const error = new axios.AxiosError(
        result.data?.message || 'Request failed',
        String(result.status),
        config,
        result.request,
        result,
      )
      error.response = result
      return Promise.reject(error)
    }
    return result
  })
}

axios.defaults.adapter = frappeAdapter
