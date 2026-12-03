import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// The project's single .env lives in the repo root, one level above frontend/.
const envDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

// https://vite.dev/config/
export default defineConfig(({ command, mode }) => {
  // '' loads non-VITE_ vars too; they are used here in Node only, never bundled.
  const env = loadEnv(mode, envDir, '')

  // envDir makes import.meta.env read the same root .env (only VITE_* vars are exposed).
  const config = { plugins: [react()], envDir }

  if (command === 'serve') {
    if (!env.DEV_API_PROXY_TARGET) {
      throw new Error('DEV_API_PROXY_TARGET is not set. Add it to the project-root .env (see .env.example).')
    }
    config.server = {
      proxy: {
        '/api': { target: env.DEV_API_PROXY_TARGET, changeOrigin: true },
      },
    }
  }

  return config
})
