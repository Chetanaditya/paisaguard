import { API_BASE_URL, ApiRequestError } from '../../api'
import type { Service } from '../reviews/reviewState'

export type Language = 'en-IN' | 'te-IN'
export type Explanation = { text: string; text_id: string }

export function isExplanationLanguage(value: unknown): value is Language {
  return value === 'en-IN' || value === 'te-IN'
}

export async function explanationRequest(
  service: Service, revision: string, operation: 'explain' | 'listen' | 'clear',
  controller: AbortController, language?: Language, text_id?: string,
) {
  if (operation !== 'clear' && !isExplanationLanguage(language)) {
    throw new Error('Unsupported explanation language')
  }
  const timeout = setTimeout(() => controller.abort('timeout'), 20_000)
  try {
    const response = await fetch(`${API_BASE_URL}/api/${service}/explanation`, {
      method: 'POST',
      credentials: service === 'subscriptions' ? 'include' : 'omit',
      cache: 'no-store',
      keepalive: operation === 'clear',
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      body: JSON.stringify({ revision, operation, language: operation === 'clear' ? undefined : language, text_id }),
    })
    if (!response.ok) {
      const data = await response.json().catch(() => null)
      throw new ApiRequestError(response.status, data?.error?.code ?? 'request_failed', '', null)
    }
    if (operation === 'clear') return
    if (operation === 'listen') {
      const audio = await response.blob()
      if (audio.type !== 'audio/mpeg' || !audio.size || audio.size > 1_050_000) throw new Error('audio')
      return audio
    }
    const data: Explanation = await response.json()
    if (typeof data?.text !== 'string' || !data.text.trim() || data.text.length > 1000 ||
        typeof data.text_id !== 'string' || !/^[a-f0-9]{64}$/.test(data.text_id)) throw new Error('explanation')
    return data
  } finally {
    clearTimeout(timeout)
  }
}
