import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const { DEV_CERT, DEV_KEY, DEV_PORT, DEV_API } = process.env
export default defineConfig({
  plugins: [vue()],
  server: {
    port: Number(DEV_PORT || 5173),
    strictPort: true,
    https: DEV_CERT && DEV_KEY ? { cert: readFileSync(DEV_CERT), key: readFileSync(DEV_KEY) } : undefined,
    proxy: { '/api': { target: DEV_API || 'http://127.0.0.1:8000' } },
  },
})
