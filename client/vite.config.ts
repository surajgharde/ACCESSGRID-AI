import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const allowedHosts = ['accessgrid-ai-development-2c1f1b96cf02039f.v0.build', ...(env.VITE_ALLOWED_HOSTS?.split(',').map(host => host.trim()).filter(Boolean) ?? [])]
  return {
    plugins: [react(), tailwindcss()],
    server: { host: '0.0.0.0', port: 3000, strictPort: true, allowedHosts, proxy: { '/api': { target: env.API_PROXY_TARGET || 'http://localhost:8000', changeOrigin: true } } },
  }
})
