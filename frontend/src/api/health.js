const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

/** Повертає стан сервера й бази даних: 'ok' або 'error'. */
export async function fetchHealth() {
  try {
    const response = await fetch(`${API_URL}/api/health`, {
      signal: AbortSignal.timeout(8000),
    })
    // 503 означає: сервер відповів, але база недоступна
    if (!response.ok && response.status !== 503) throw new Error(response.statusText)
    return await response.json()
  } catch {
    // сервер не відповів, тому про базу теж нічого не відомо
    return { server: 'error', database: 'unknown' }
  }
}
