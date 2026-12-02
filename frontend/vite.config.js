import process from 'node:process'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig(({ command, mode }) => {
  // Load all variables (not only VITE_*): the proxy target is used here in
  // Node only and is never exposed to the browser bundle.
  const env = loadEnv(mode, process.cwd(), '')

  const config = { plugins: [react()] }

  if (command === 'serve') {
    if (!env.DEV_API_PROXY_TARGET) {
      throw new Error('DEV_API_PROXY_TARGET is not set. Add it to frontend/.env (see .env.example).')
    }
    config.server = {
      proxy: {
        '/api': { target: env.DEV_API_PROXY_TARGET, changeOrigin: true },
      },
    }
  }

  return config
})
