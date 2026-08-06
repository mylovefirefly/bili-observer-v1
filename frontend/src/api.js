async function request(url, options) {
  const resp = await fetch(url, options)
  if (!resp.ok) {
    let detail = `请求失败 (${resp.status})`
    try {
      const data = await resp.json()
      if (data.detail) detail = data.detail
    } catch { /* ignore */ }
    throw new Error(detail)
  }
  return resp.json()
}

export const api = {
  start: (input, interval) => request('/api/observe/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ input, interval })
  }),
  stop: (id) => request('/api/observe/stop', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id })
  }),
  pause: (id, paused) => request('/api/observe/pause', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id, paused })
  }),
  sessions: () => request('/api/sessions'),
  session: (id) => request(`/api/sessions/${id}`),
  remove: (id) => request(`/api/sessions/${id}`, { method: 'DELETE' }),
  exportUrl: (id, format) => `/api/sessions/${id}/export?format=${format}`
}