import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'

const srcDir = decodeURIComponent(
  new URL('./src', import.meta.url).pathname,
).replace(/^\/([A-Za-z]:)/, '$1')

function localDataCachePlugin(): Plugin {
  const applyHeaders = (
    req: { url?: string },
    res: { setHeader: (k: string, v: string) => void },
    next: () => void,
  ) => {
    if (req.url && (req.url.startsWith('/data/') || req.url.startsWith('/logos/'))) {
      res.setHeader('Cache-Control', 'public, max-age=3600')
    }
    next()
  }
  return {
    name: 'local-data-cache-headers',
    configureServer(server) {
      server.middlewares.use(applyHeaders)
    },
    configurePreviewServer(server) {
      server.middlewares.use(applyHeaders)
    },
  }
}

export default defineConfig({
  plugins: [vue(), localDataCachePlugin()],
  resolve: {
    alias: {
      '@': srcDir,
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5178,
  },
  preview: {
    host: '127.0.0.1',
    port: 4178,
  },
  build: {
    target: 'es2022',
    sourcemap: false,
  },
})
