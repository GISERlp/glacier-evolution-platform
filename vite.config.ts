import fs from 'node:fs'
import path from 'node:path'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'

const rootDir = decodeURIComponent(
  new URL('.', import.meta.url).pathname,
).replace(/^\/([A-Za-z]:)/, '$1')

const srcDir = path.resolve(rootDir, 'src')

const ALLOWED_TUNNEL_HOSTS = ['glacier.ptpe.cloud']

const MIME_BY_EXT: Record<string, string> = {
  '.tif': 'image/tiff',
  '.tiff': 'image/tiff',
  '.json': 'application/json; charset=utf-8',
  '.geojson': 'application/geo+json; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
}

function resolveExternalDataDir(): string | null {
  const envDir = process.env.GLACIER_DATA_DIR?.trim()
  if (envDir) {
    const resolved = path.resolve(envDir)
    if (fs.existsSync(path.join(resolved, 'manifest.json'))) {
      return resolved
    }
  }
  const projectDataDir = path.resolve(rootDir, 'data')
  if (fs.existsSync(path.join(projectDataDir, 'manifest.json'))) {
    return projectDataDir
  }
  return null
}

function serveStaticFileWithRange(
  req: IncomingMessage,
  res: ServerResponse,
  filePath: string,
  isCog: boolean,
): void {
  fs.stat(filePath, (err, stat) => {
    if (err || !stat.isFile()) {
      res.statusCode = 404
      res.setHeader('Content-Type', 'text/plain; charset=utf-8')
      res.end('Not Found')
      return
    }

    const size = stat.size
    const ext = path.extname(filePath).toLowerCase()
    const contentType = MIME_BY_EXT[ext] || 'application/octet-stream'
    const etag = `W/"${size}-${Math.trunc(stat.mtimeMs)}"`
    const lastModified = stat.mtime.toUTCString()

    // `no-transform` prevents Cloudflare edge compression from altering COG HTTP 206 byte ranges
    res.setHeader(
      'Cache-Control',
      isCog ? 'public, max-age=3600, no-transform' : 'public, max-age=3600',
    )
    res.setHeader('Accept-Ranges', 'bytes')
    res.setHeader('Content-Type', contentType)
    res.setHeader('ETag', etag)
    res.setHeader('Last-Modified', lastModified)
    res.setHeader('Vary', 'Origin')

    const rangeHeader = req.headers.range
    if (!rangeHeader && req.headers['if-none-match'] === etag) {
      res.statusCode = 304
      res.end()
      return
    }

    if (rangeHeader) {
      const m = /^bytes=(\d*)-(\d*)$/i.exec(String(rangeHeader).trim())
      if (!m || (m[1] === '' && m[2] === '')) {
        res.statusCode = 416
        res.setHeader('Content-Range', `bytes */${size}`)
        res.end()
        return
      }

      let start: number
      let end: number
      if (m[1] === '') {
        const suffix = Number.parseInt(m[2], 10)
        start = Math.max(0, size - suffix)
        end = size - 1
      } else {
        start = Number.parseInt(m[1], 10)
        end = m[2] ? Math.min(size - 1, Number.parseInt(m[2], 10)) : size - 1
      }

      if (
        !Number.isFinite(start) ||
        !Number.isFinite(end) ||
        start < 0 ||
        start > end ||
        end >= size
      ) {
        res.statusCode = 416
        res.setHeader('Content-Range', `bytes */${size}`)
        res.end()
        return
      }

      res.statusCode = 206
      res.setHeader('Content-Range', `bytes ${start}-${end}/${size}`)
      res.setHeader('Content-Length', String(end - start + 1))

      if (req.method === 'HEAD') {
        res.end()
        return
      }

      const stream = fs.createReadStream(filePath, { start, end })
      stream.on('error', () => {
        if (!res.headersSent) res.statusCode = 500
        res.end()
      })
      stream.pipe(res)
      return
    }

    res.statusCode = 200
    res.setHeader('Content-Length', String(size))

    if (req.method === 'HEAD') {
      res.end()
      return
    }

    const stream = fs.createReadStream(filePath)
    stream.on('error', () => {
      if (!res.headersSent) res.statusCode = 500
      res.end()
    })
    stream.pipe(res)
  })
}

function localDataMountPlugin(): Plugin {
  const middleware = (
    req: IncomingMessage,
    res: ServerResponse,
    next: () => void,
  ) => {
    const rawUrl = req.url || ''
    const cleanUrl = rawUrl.split('?')[0]
    const isCog =
      cleanUrl.startsWith('/data/cog/') || /\.cog\.tif$/i.test(cleanUrl)

    // Serve `/data/*` directly from `<repo>/data` (or GLACIER_DATA_DIR) when present,
    // avoiding 3+ GB duplication into `dist/` during `npm run build` and keeping Git lean.
    if (
      (req.method === 'GET' || req.method === 'HEAD') &&
      cleanUrl.startsWith('/data/')
    ) {
      const externalDataDir = resolveExternalDataDir()
      if (externalDataDir) {
        let relPath: string
        try {
          relPath = decodeURIComponent(cleanUrl.slice('/data/'.length))
        } catch {
          res.statusCode = 400
          res.end('Bad Request')
          return
        }
        const resolvedFile = path.resolve(externalDataDir, relPath)
        const normalizedRoot = externalDataDir.endsWith(path.sep)
          ? externalDataDir
          : externalDataDir + path.sep
        if (!resolvedFile.startsWith(normalizedRoot)) {
          res.statusCode = 403
          res.end('Forbidden')
          return
        }
        serveStaticFileWithRange(req, res, resolvedFile, isCog)
        return
      }
    }

    // Fallback cache/range headers when serving demo `public/data` or `public/logos`
    if (isCog) {
      res.setHeader('Cache-Control', 'public, max-age=3600, no-transform')
      res.setHeader('Accept-Ranges', 'bytes')
    } else if (cleanUrl.startsWith('/data/') || cleanUrl.startsWith('/logos/')) {
      res.setHeader('Cache-Control', 'public, max-age=3600')
    }
    next()
  }

  return {
    name: 'local-data-mount-and-cache',
    configureServer(server) {
      server.middlewares.use(middleware)
    },
    configurePreviewServer(server) {
      server.middlewares.use(middleware)
    },
  }
}

export default defineConfig({
  plugins: [vue(), localDataMountPlugin()],
  resolve: {
    alias: {
      '@': srcDir,
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5178,
    strictPort: true,
    allowedHosts: ALLOWED_TUNNEL_HOSTS,
  },
  preview: {
    host: '0.0.0.0',
    port: 4178,
    strictPort: true,
    allowedHosts: ALLOWED_TUNNEL_HOSTS,
  },
  build: {
    target: 'es2022',
    sourcemap: false,
  },
})
