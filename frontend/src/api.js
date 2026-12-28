export class RequestError extends Error {
  constructor(status) {
    super('Request failed')
    this.status = status
    this.retry = [0, 408, 429].includes(status) || status >= 500
  }
}

export function parseReply(body) {
  if (!['answer', 'clarify', 'fallback'].includes(body?.kind) ||
      typeof body.reply !== 'string' || !body.reply.trim()) throw new RequestError(502)
  const id = body.responseId
  return {kind: body.kind, reply: body.reply,
    responseId: typeof id === 'string' && /^[a-f0-9]{32}$/.test(id) ? id : null}
}

export function describeError(status) {
  if (status === 0) return 'Connection lost. Check your network.'
  if (status === 408) return 'The request timed out.'
  if (status === 429) return 'Too many requests. Wait a moment.'
  if (status === 409) return 'Feedback unavailable for this reply.'
  if (status === 400 || status === 413) return 'Please rephrase using a short, plain text question.'
  return 'Support is temporarily unavailable.'
}

async function post(path, payload, signal) {
  const timeout = AbortSignal.timeout(10000)
  try {
    const res = await fetch(__API__ + path, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      credentials: 'omit', redirect: 'error', cache: 'no-store', referrerPolicy: 'no-referrer',
      body: JSON.stringify(payload), signal: AbortSignal.any([signal, timeout])
    })
    if (!res.ok) throw new RequestError(res.status)
    return await res.json()
  } catch (err) {
    if (err instanceof RequestError) throw err
    throw new RequestError(timeout.aborted ? 408 : err instanceof SyntaxError ? 502 : 0)
  }
}

export async function ask(message, signal) {
  return parseReply(await post('/chat', {message}, signal))
}

export async function vote(responseId, rating, signal) {
  const result = await post('/feedback', {responseId, rating}, signal)
  if (result?.accepted !== true) throw new RequestError(502)
}
