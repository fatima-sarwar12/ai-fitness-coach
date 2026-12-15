// Small helper: JSON requests, with the login token when there is one.
export async function api(path, { method = 'GET', body, token } = {}) {
  const headers = {}
  if (body) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(path, { method, headers, body: body && JSON.stringify(body) })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const error = new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong')
    error.status = res.status
    throw error
  }
  return data
}
