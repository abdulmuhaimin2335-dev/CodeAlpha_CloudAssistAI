import test from 'node:test'
import assert from 'node:assert/strict'
import {apiBase} from '../src/config.js'
import {parseReply, RequestError, describeError} from '../src/api.js'
import {readFileSync, readdirSync} from 'node:fs'
import {gzipSync} from 'node:zlib'

test('origin is local by default and accepts bare HTTPS only', () => {
  assert.equal(apiBase(), '/api')
  assert.equal(apiBase('https://example.org/'), 'https://example.org')
  for (const bad of ['http://example.org','https://user@example.invalid', 'https://example.org/?key=1',
    'https://example.org/#fragment', 'javascript:void(0)', '//example.org', 'https://example.org/path']) {
    assert.throws(() => apiBase(bad))
  }
})
test('malformed answers fail closed, missing receipts affect feedback only', () => {
  for (const data of [null, {}, {reply: true,kind:'answer'}, {kind:'unknown',reply:'text'}, {kind:'clarify',reply:' '}]) {
    assert.throws(() => parseReply(data), RequestError)
  }
  for (const responseId of [null, '', 'not a receipt', '0'.repeat(33)]) {
    assert.equal(parseReply({kind:'fallback', reply:'text', responseId}).responseId, null)
  }
})
test('request errors distinguish retryable outages from conflicts and bad input', () => {
  for (const code of [0,408,429,500,502,503]) assert.ok(new RequestError(code).retry)
  for (const code of [400,409,413,415]) assert.equal(new RequestError(code).retry,false)
  assert.match(describeError(408), /timed out/)
  assert.match(describeError(429), /Wait/)
  assert.match(describeError(409), /unavailable/)
})
test('built assets meet the JS budget and omit loopback origins, source maps and key patterns', () => {
  const files = readdirSync('dist',{recursive:true, withFileTypes:true}).filter(file => file.isFile())
  let js = 0
  for (const file of files) {
    assert.ok(!file.name.endsWith('.map'))
    const bytes = readFileSync(file.parentPath + '/' + file.name)
    if (file.name.endsWith('.js')) js += gzipSync(bytes).length
    assert.ok(!/https?:\/\/(localhost|127\.0\.0\.1)|(?:AKIA|ASIA)[A-Z0-9]{16}|BEGIN [A-Z ]*PRIVATE KEY|aws_secret_access_key/i.test(bytes.toString()), file.name)
  }
  assert.ok(js > 0 && js <= 102400)
})
