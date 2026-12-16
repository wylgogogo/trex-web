export async function apiJson<T = any>(url: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  }
  if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  const resp = await fetch(url, {
    credentials: 'same-origin',
    ...options,
    headers,
  })
  const contentType = resp.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    if (resp.status === 401 || resp.redirected) {
      throw new Error('登录状态已失效，请重新登录')
    }
    const text = await resp.text()
    throw new Error(`服务返回非 JSON 响应 (${resp.status}): ${text.slice(0, 120)}`)
  }
  const data = await resp.json()
  return data as T
}
