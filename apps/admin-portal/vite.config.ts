import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The admin portal talks only to the shared server (server/). /v1 is proxied so the browser sees one origin.
export default defineConfig({
  plugins: [react()],
  server: { port: 5174, strictPort: true, proxy: { '/v1': process.env.UNIVERSE_API ?? 'http://localhost:8000' } },
})
