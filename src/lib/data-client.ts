import type {
  AnnualYearSnapshot,
  BasinSummary,
  GeoJsonFeatureCollection,
  GlacierDetailStats,
  GlacierManifest,
} from '../types/glacier'

const MANIFEST_URL = '/data/manifest.json'
const BASIN_SUMMARY_URL = '/data/stats/basin_summary.json'
const INITIAL_OUTLINES_URL = '/data/vectors/glacier_outlines_2000.geojson'

let manifestPromise: Promise<GlacierManifest> | null = null
let summaryPromise: Promise<BasinSummary> | null = null
let initialOutlinesPromise: Promise<GeoJsonFeatureCollection> | null = null

const glacierDetailCache = new Map<string, Promise<GlacierDetailStats>>()
const annualYearSnapshotCache = new Map<string, Promise<AnnualYearSnapshot>>()

async function fetchJson<T>(url: string, label: string): Promise<T> {
  const response = await fetch(url, {
    credentials: 'same-origin',
    cache: 'default',
  })

  if (!response.ok) {
    throw new Error(`${label}加载失败 (${response.status}): ${url}`)
  }

  return (await response.json()) as T
}

export function loadManifest(url = MANIFEST_URL): Promise<GlacierManifest> {
  if (!manifestPromise || url !== MANIFEST_URL) {
    const req = fetchJson<GlacierManifest>(url, '数据清单').catch((err) => {
      if (url === MANIFEST_URL) manifestPromise = null
      throw err
    })
    if (url === MANIFEST_URL) {
      manifestPromise = req
    }
    return req
  }
  return manifestPromise
}

export function loadBasinSummary(
  url = BASIN_SUMMARY_URL,
): Promise<BasinSummary> {
  if (!summaryPromise || url !== BASIN_SUMMARY_URL) {
    const req = fetchJson<BasinSummary>(url, '研究区统计数据').catch((err) => {
      if (url === BASIN_SUMMARY_URL) summaryPromise = null
      throw err
    })
    if (url === BASIN_SUMMARY_URL) {
      summaryPromise = req
    }
    return req
  }
  return summaryPromise
}

export function loadGlacierDetail(
  rgiId: string,
  urlTemplate = '/data/stats/glaciers/{rgiId}.json',
): Promise<GlacierDetailStats> {
  const safeId = rgiId.trim()
  if (!/^[A-Za-z0-9._-]+$/.test(safeId)) {
    return Promise.reject(new Error(`非法冰川编号: ${rgiId}`))
  }

  const url = urlTemplate.replace('{rgiId}', encodeURIComponent(safeId))
  const cached = glacierDetailCache.get(url)
  if (cached) return cached

  const req = fetchJson<GlacierDetailStats>(url, `冰川 ${safeId} 统计详情`).catch(
    (err) => {
      glacierDetailCache.delete(url)
      throw err
    },
  )
  glacierDetailCache.set(url, req)
  return req
}

export function loadInitialOutlinesGeoJson(
  url = INITIAL_OUTLINES_URL,
): Promise<GeoJsonFeatureCollection> {
  if (!initialOutlinesPromise || url !== INITIAL_OUTLINES_URL) {
    const req = fetchJson<GeoJsonFeatureCollection>(
      url,
      '2000 年冰川初始边界',
    ).catch((err) => {
      if (url === INITIAL_OUTLINES_URL) initialOutlinesPromise = null
      throw err
    })
    if (url === INITIAL_OUTLINES_URL) {
      initialOutlinesPromise = req
    }
    return req
  }
  return initialOutlinesPromise
}

export function loadAnnualYearSnapshot(
  year: number,
  urlTemplate = '/data/stats/years/{year}.json',
  explicitUrl?: string,
): Promise<AnnualYearSnapshot> {
  const safeYear = Math.round(year)
  const targetUrl =
    explicitUrl || urlTemplate.replace('{year}', String(safeYear))
  const cached = annualYearSnapshotCache.get(targetUrl)
  if (cached) return cached

  const req = fetchJson<AnnualYearSnapshot>(
    targetUrl,
    `${safeYear} 年冰川列表快照`,
  ).catch((err) => {
    annualYearSnapshotCache.delete(targetUrl)
    throw err
  })
  annualYearSnapshotCache.set(targetUrl, req)
  return req
}

export function clearDataCache() {
  manifestPromise = null
  summaryPromise = null
  initialOutlinesPromise = null
  glacierDetailCache.clear()
  annualYearSnapshotCache.clear()
}
