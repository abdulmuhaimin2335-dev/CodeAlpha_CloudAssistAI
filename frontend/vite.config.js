import {readFileSync} from 'node:fs'
import {defineConfig, loadEnv} from 'vite'
import {apiBase} from './src/config.js'

export default defineConfig(({mode}) => {
  const base = apiBase(loadEnv(mode, process.cwd(), 'VITE_').VITE_API_ORIGIN)
  const policy = readFileSync(new URL('../cloudassist/data/policies.json', import.meta.url), 'utf8')
  const server = {
    host: '127.0.0.1', port: 5173, strictPort: true, cors: false,
    proxy: {'^/api/(chat|feedback|health)$': {
      target: 'http://127.0.0.1:8787', changeOrigin: true,
      rewrite: path => path.slice(4)
    }}
  }
  return {
    define: {__POLICY__: JSON.stringify(JSON.parse(policy)), __API__: JSON.stringify(base)},
    server,
    preview: {...server, headers: {
      'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'" +
        (base === '/api' ? '' : ' ' + base) + "; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
      'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
      'Permissions-Policy': 'camera=(), microphone=(), geolocation=()'
    }},
    build: {assetsInlineLimit: 0, sourcemap: false}
  }
})
