export function apiBase(value) {
  if (!value) return '/api'
  // Accept only a public HTTPS origin. Never forward credentials, queries or paths.
  const url = new URL(value)
  if (url.protocol !== 'https:' || ![url.origin, url.origin + '/'].includes(value)) {
    throw new Error('VITE_API_ORIGIN must be a bare HTTPS origin')
  }
  return url.origin
}
