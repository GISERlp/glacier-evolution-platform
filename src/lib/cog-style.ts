import type {
  BasemapPreset,
  BasemapStyleId,
  DisplayMetric,
  GlacierManifest,
  LegendBin,
  PaletteId,
  PalettePreset,
  RenderRange,
  StretchMode,
} from '../types/glacier'

export interface ZoomLodSpec {
  levelIndex: number
  maxZoom: number
  retreatThresholdDm: number
}

export const SAMPLE_ZOOM_LOD: readonly ZoomLodSpec[] = [
  { levelIndex: 0, maxZoom: 10.5, retreatThresholdDm: 5 },
  { levelIndex: 1, maxZoom: 12, retreatThresholdDm: 3 },
  { levelIndex: 2, maxZoom: 14, retreatThresholdDm: 2 },
  { levelIndex: 3, maxZoom: Number.POSITIVE_INFINITY, retreatThresholdDm: 1 },
] as const

export function getZoomLod(zoom: number): ZoomLodSpec {
  const safeZoom = Number.isFinite(zoom) ? zoom : 11
  for (const spec of SAMPLE_ZOOM_LOD) {
    if (safeZoom <= spec.maxZoom) return spec
  }
  return SAMPLE_ZOOM_LOD[SAMPLE_ZOOM_LOD.length - 1]
}

export const DEFAULT_BASEMAP_ID: BasemapStyleId = 'lightGray'
export const DEFAULT_PALETTE_ID: PaletteId = 'glacierBlue'
export const DEFAULT_DELTAH_PALETTE_ID: PaletteId = 'ablationWarm'

export const BASEMAP_PRESETS: BasemapPreset[] = [
  { id: 'lightGray', name: '极简浅灰', isDark: false },
  { id: 'terrain', name: '淡雅地形', isDark: false },
  { id: 'darkGray', name: '极简深灰', isDark: true },
  { id: 'satellite', name: '卫星影像', isDark: true },
  { id: 'offline', name: '离线格网', isDark: false },
]

export function getBasemapPreset(id: BasemapStyleId): BasemapPreset {
  return BASEMAP_PRESETS.find((item) => item.id === id) ?? BASEMAP_PRESETS[0]
}

/**
 * 6 scientific color palettes ordered from pale/low intensity (index 0)
 * -> deep/high intensity (index 6).
 */
export const PALETTE_PRESETS: PalettePreset[] = [
  {
    id: 'glacierBlue',
    name: '冰川经典蓝',
    colors: [
      '#e3f2fd',
      '#b8defb',
      '#84c0f6',
      '#4f9ceb',
      '#2777db',
      '#1656b8',
      '#0b3788',
    ],
  },
  {
    id: 'iceCyan',
    name: '深海冰青',
    colors: [
      '#e0f7fa',
      '#a5e7ef',
      '#5fd0e2',
      '#22accb',
      '#0e82ae',
      '#095a8a',
      '#063861',
    ],
  },
  {
    id: 'ablationWarm',
    name: '消融暖红',
    colors: [
      '#eef6fc',
      '#fef0b8',
      '#fccf4d',
      '#fb923c',
      '#ee5636',
      '#c52233',
      '#7c1024',
    ],
  },
  {
    id: 'blueRed',
    name: '蓝红对比',
    colors: [
      '#d9edf7',
      '#9ccae4',
      '#589ec9',
      '#2b77ab',
      '#f2d9b8',
      '#e68c5c',
      '#b9363c',
    ],
  },
  {
    id: 'viridis',
    name: '科学翠紫',
    colors: [
      '#fde725',
      '#90d743',
      '#35b779',
      '#21918c',
      '#31688e',
      '#443a83',
      '#440154',
    ],
  },
  {
    id: 'deepNavy',
    name: '高寒雪蓝',
    colors: [
      '#f1f8ff',
      '#cde4fb',
      '#91c2f4',
      '#5097e6',
      '#216cd1',
      '#1349a3',
      '#092b6b',
    ],
  },
]

const DEFAULT_THICKNESS_RANGE: RenderRange = { min: 0, max: 180 }
const DEFAULT_DELTAH_RANGE: RenderRange = { min: -60, max: 0 }
const NODATA_GUARD = -30000

/** Vivid coral-red highlight for completely melted / retreated 2000-to-t ice pixels */
export const RETREAT_ZONE_HEX = '#e85d3f'
const RETREAT_ZONE_RGBA: [number, number, number, number] = [232, 93, 63, 0.94]

type RgbTuple = [number, number, number]

export function getPalettePreset(paletteId: PaletteId): PalettePreset {
  return (
    PALETTE_PRESETS.find((item) => item.id === paletteId) ?? PALETTE_PRESETS[0]
  )
}

export function getPaletteColors(
  paletteId: PaletteId,
  reversePalette = false,
): string[] {
  const colors = getPalettePreset(paletteId).colors
  return reversePalette ? [...colors].reverse() : [...colors]
}

function hexToRgb(hex: string): RgbTuple {
  const clean = hex.replace('#', '')
  const safe = /^[0-9a-fA-F]{6}$/.test(clean) ? clean : '2f7ee2'
  return [
    parseInt(safe.slice(0, 2), 16),
    parseInt(safe.slice(2, 4), 16),
    parseInt(safe.slice(4, 6), 16),
  ]
}

function sanitizeRange(
  metric: DisplayMetric,
  minRaw: number,
  maxRaw: number,
): RenderRange {
  const fallback =
    metric === 'deltaH' ? DEFAULT_DELTAH_RANGE : DEFAULT_THICKNESS_RANGE

  if (metric === 'thickness') {
    const min = Number.isFinite(minRaw) ? Math.max(0, minRaw) : fallback.min
    const maxCandidate = Number.isFinite(maxRaw) ? maxRaw : fallback.max
    const max = maxCandidate > min + 0.5 ? maxCandidate : min + 10
    return { min, max }
  }

  // deltaH allows negative values (e.g. -60 .. 0 m)
  const min = Number.isFinite(minRaw) ? minRaw : fallback.min
  const maxCandidate = Number.isFinite(maxRaw) ? maxRaw : fallback.max
  const max = maxCandidate > min + 0.5 ? maxCandidate : min + 10
  return { min, max }
}

function roundToNiceStep(value: number): number {
  const abs = Math.abs(value)
  const sign = value < 0 ? -1 : 1
  if (abs <= 3) return sign * Math.max(1, Math.round(abs))
  if (abs <= 12) return sign * Math.round(abs / 2) * 2
  if (abs <= 60) return sign * Math.round(abs / 5) * 5
  if (abs <= 180) return sign * Math.round(abs / 10) * 10
  return sign * Math.round(abs / 20) * 20
}

/**
 * Resolves a TEMPORALLY LOCKED display range anchored strictly to full-series
 * manifest metadata (2000-2019), NEVER per-frame or per-viewport stats.
 * This guarantees the legend and color scale never jump during animation or zooming.
 */
export function resolveMetricRange(
  manifest: GlacierManifest | null,
  metric: DisplayMetric = 'thickness',
  stretchMode: StretchMode = 'thinEnhanced',
  manualMin = DEFAULT_THICKNESS_RANGE.min,
  manualMax = DEFAULT_THICKNESS_RANGE.max,
): RenderRange {
  if (stretchMode === 'manual') {
    return sanitizeRange(metric, Number(manualMin), Number(manualMax))
  }

  if (metric === 'deltaH') {
    const dhMeta = manifest?.bands?.deltaH
    if (!dhMeta) return { ...DEFAULT_DELTAH_RANGE }

    if (stretchMode === 'minmax') {
      const floorMin = Math.floor(Math.min(dhMeta.min, -10) / 5) * 5
      return sanitizeRange('deltaH', floorMin, 0)
    }

    // Lock global thinning span across full series (adaptive to both small & large glaciers)
    const targetDepth = Math.min(
      Math.max(Math.abs(dhMeta.p2) * 1.45, Math.abs(dhMeta.min) * 0.65, 20),
      Math.max(Math.abs(dhMeta.min) * 0.92, 20),
    )
    const lockedMin = -Math.max(15, Math.round(targetDepth / 5) * 5)
    return sanitizeRange('deltaH', lockedMin, 0)
  }

  // Remaining ice thickness H_t (m)
  const hMeta = manifest?.bands?.thickness
  if (!hMeta) return { ...DEFAULT_THICKNESS_RANGE }

  if (stretchMode === 'minmax') {
    const ceilMax = Math.ceil(Math.max(hMeta.max, 15) / 5) * 5
    return sanitizeRange('thickness', 0, ceilMax)
  }

  // Lock strictly to full-series global p98 (never per-frame p98)
  const lockedMax = Math.max(15, Math.round(hMeta.p98 / 5) * 5)
  return sanitizeRange('thickness', 0, lockedMax)
}

/**
 * Backward-compatible helper alias for thickness-only callers.
 */
export function resolveThicknessRange(
  manifest: GlacierManifest | null,
  _frameIndex = 0,
  stretchMode: StretchMode = 'thinEnhanced',
  manualMin = DEFAULT_THICKNESS_RANGE.min,
  manualMax = DEFAULT_THICKNESS_RANGE.max,
): RenderRange {
  return resolveMetricRange(manifest, 'thickness', stretchMode, manualMin, manualMax)
}

const NICE_LINEAR_STEPS = [
  1, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200,
] as const

/**
 * Computes strictly monotonic, publication-clean bin edges shared identically
 * between the WebGL shader color stops AND the sidebar legend chips.
 *
 * Returns `edgeCount = binCount - 1` ascending boundary values:
 *   - thickness: e.g. [10, 25, 45, 75, 115, 160] (m)
 *   - deltaH:    e.g. [-60, -42, -28, -16, -8, -2] (m)
 */
export function computeMetricBinEdges(
  metric: DisplayMetric,
  stretchMode: StretchMode,
  range: RenderRange,
  binCount = 7,
): { edges: number[]; anchoredZero: boolean } {
  const safeRange = sanitizeRange(metric, range.min, range.max)
  const edgeCount = Math.max(2, binCount - 1)
  const minVal = safeRange.min
  const maxVal = safeRange.max
  const span = Math.max(1, maxVal - minVal)

  if (metric === 'deltaH') {
    // Nonlinear ablation-sensitive breaks concentrated near -2..-40 m so early & mid-period
    // thinning is immediately visible across the entire basin without zooming in.
    if (stretchMode === 'thinEnhanced' && maxVal >= -1 && minVal <= -20) {
      const depth = Math.abs(minVal)
      const fracs = [1.0, 0.7, 0.46, 0.27, 0.13, 0.035]
      const rawEdges = fracs
        .slice(0, edgeCount)
        .map((f) => {
          const val = -depth * f
          const r = roundToNiceStep(val)
          return r >= 0 ? -1 : r
        })
        .sort((a, b) => a - b)

      // Guarantee strictly increasing negative edges
      const edges: number[] = []
      for (let i = 0; i < rawEdges.length; i++) {
        let v = rawEdges[i]
        if (i > 0 && v <= edges[i - 1]) {
          v = edges[i - 1] + 2
        }
        edges.push(v)
      }
      if (edges[edges.length - 1] >= 0) {
        edges[edges.length - 1] = -1
      }
      return { edges, anchoredZero: true }
    }

    // Evenly spaced fixed breaks for deltaH
    const rawStep = span / binCount
    const roundTo = rawStep >= 20 ? 5 : rawStep >= 4 ? 2 : 1
    const edges: number[] = []
    for (let i = 1; i <= edgeCount; i++) {
      const val = minVal + (span * i) / binCount
      const rounded = Math.round(val / roundTo) * roundTo
      edges.push(i > 1 && rounded <= edges[i - 2] ? edges[i - 2] + roundTo : rounded)
    }
    return { edges, anchoredZero: Math.abs(maxVal) <= 0.5 }
  }

  // Remaining ice thickness H_t (m)
  if (stretchMode === 'thinEnhanced' && minVal <= 5 && maxVal >= 18) {
    // Power-law thin-ice enhancement: packs 3 distinct bins into thin ice so thinning
    // along glacier tongues and margins crosses crisp color bands visibly.
    const topEdge = Math.max(15, roundToNiceStep(maxVal * 0.88))
    const minStep = topEdge <= 45 ? 2 : 5
    const fracs = [0.065, 0.16, 0.29, 0.47, 0.71, 1.0]
    const edges: number[] = []
    for (let i = 0; i < edgeCount; i++) {
      const f = fracs[Math.min(i, fracs.length - 1)]
      let val = roundToNiceStep(topEdge * f)
      if (val <= 0) val = minStep
      if (i > 0 && val <= edges[i - 1]) {
        val = edges[i - 1] + minStep
      }
      edges.push(val)
    }
    return { edges, anchoredZero: true }
  }

  // Clean uniform linear step multiples from 0
  if (minVal <= 12) {
    let chosenStep: number = NICE_LINEAR_STEPS[0]
    for (const step of NICE_LINEAR_STEPS) {
      if (step * edgeCount <= maxVal + 0.01) {
        chosenStep = step
      } else {
        break
      }
    }
    if (chosenStep * edgeCount >= maxVal * 0.65) {
      const edges = Array.from(
        { length: edgeCount },
        (_, i) => Number((chosenStep * (i + 1)).toFixed(2)),
      )
      return { edges, anchoredZero: true }
    }
  }

  // General fallback (manual custom ranges like 40..220 m)
  const rawStep = span / binCount
  const roundTo = rawStep >= 20 ? 5 : rawStep >= 5 ? 1 : 0.5
  const edges: number[] = []
  for (let i = 1; i <= edgeCount; i++) {
    const val = minVal + (span * i) / binCount
    const rounded = Math.round(val / roundTo) * roundTo
    edges.push(i > 1 && rounded <= edges[i - 2] ? edges[i - 2] + roundTo : rounded)
  }
  return { edges, anchoredZero: minVal <= 0.5 }
}

function ensureStrictStops(
  rawStops: Array<{ value: number; color: string }>,
): Array<{ value: number; color: string }> {
  const sorted = [...rawStops]
    .filter((s) => Number.isFinite(s.value))
    .sort((a, b) => a.value - b.value)

  const result: Array<{ value: number; color: string }> = []
  const eps = 1e-4

  for (const item of sorted) {
    if (result.length === 0) {
      result.push({ value: item.value, color: item.color })
    } else {
      const prev = result[result.length - 1]
      const nextVal = item.value <= prev.value + eps ? prev.value + eps : item.value
      result.push({ value: nextVal, color: item.color })
    }
  }
  return result
}

function buildChannelInterpExpr(
  valueExpr: unknown[],
  stops: Array<{ value: number; color: string }>,
  channelIndex: 0 | 1 | 2,
): unknown[] {
  const expr: unknown[] = ['interpolate', ['linear'], valueExpr]
  for (const stop of stops) {
    expr.push(stop.value, hexToRgb(stop.color)[channelIndex])
  }
  return expr
}

const EXTENT_THICKNESS_RGB: RgbTuple = [126, 197, 247] // #7ec5f7
const EXTENT_DELTAH_RGB: RgbTuple = [232, 240, 247] // #e8f0f7

function blendOverSolidExtent(
  channelExpr: unknown[],
  extentByte: number,
): unknown[] {
  return [
    '+',
    ['*', channelExpr, ['var', 'rasterOpacity']],
    ['*', extentByte, ['-', 1, ['var', 'rasterOpacity']]],
  ]
}

export interface CogStyleParams {
  metric: DisplayMetric
  paletteId: PaletteId
  reversePalette: boolean
  stretchMode: StretchMode
  range: RenderRange
  showCurrentExtent: boolean
  showRetreatZone: boolean
  opacity: number
  zoom: number
  nodata?: number
}

/**
 * Deterministic signature used to avoid redundant WebGLTileLayer.setStyle() shader
 * recompilations and GPU texture flushes during year-by-year frame playback.
 * Note: `opacity` is excluded intentionally because it updates via GPU style variables.
 */
export function buildCogStyleSignature(params: CogStyleParams): string {
  const lod = getZoomLod(params.zoom)
  const safeRange = sanitizeRange(params.metric, params.range.min, params.range.max)
  return [
    params.metric,
    params.paletteId,
    params.reversePalette ? 'rev' : 'fwd',
    params.stretchMode,
    safeRange.min.toFixed(2),
    safeRange.max.toFixed(2),
    params.showCurrentExtent ? 'ext1' : 'ext0',
    params.showRetreatZone ? 'ret1' : 'ret0',
    `lod${lod.levelIndex}`,
    String(params.nodata ?? -32768),
  ].join('|')
}

/**
 * Builds an OpenLayers 10 WebGLTileLayer style expression aligned 1-to-1 with
 * the locked legend bin edges, rendering all 3 visual layers directly on the GPU
 * with ZERO per-year GeoJSON downloads:
 *   - Active current-year opaque ice extent (`showCurrentExtent`, #7ec5f7 borderless fill)
 *   - Remaining ice thickness H_t (Band 1) OR cumulative thinning ΔH (Band 2)
 *   - Retreated / completely melted ablation zone (`showRetreatZone`, coral-red #e85d3f)
 */
export function buildCogStyle(params: CogStyleParams): Record<string, unknown> {
  const {
    metric,
    paletteId,
    reversePalette,
    stretchMode,
    range,
    showCurrentExtent,
    showRetreatZone,
    opacity,
    zoom,
    nodata = -32768,
  } = params

  const safeOpacity = Math.max(0, Math.min(1, Number.isFinite(opacity) ? opacity : 0.88))
  const nodataThreshold = Number.isFinite(nodata)
    ? Math.max(nodata + 1000, NODATA_GUARD)
    : NODATA_GUARD

  const colors = getPaletteColors(paletteId, reversePalette)
  const safeRange = sanitizeRange(metric, range.min, range.max)
  const { edges } = computeMetricBinEdges(metric, stretchMode, safeRange, colors.length)
  const lod = getZoomLod(zoom)

  // Strictly reject pixels outside the 2000 glacier domain
  const isOutsideDomain = [
    'any',
    ['<', ['band', 4], 0.95],
    ['<=', ['band', 1], nodataThreshold],
    ['<=', ['band', 2], nodataThreshold],
    ['<=', ['band', 3], nodataThreshold],
  ]

  // Pixels inside the 2000 glacier outline whose remaining ice has melted away
  const isRetreatedPixel = ['<=', ['band', 1], lod.retreatThresholdDm]

  const buildActiveColor = (
    valueExpr: unknown[],
    stops: Array<{ value: number; color: string }>,
    extentRgb: RgbTuple,
  ): unknown[] => {
    const r = buildChannelInterpExpr(valueExpr, stops, 0)
    const g = buildChannelInterpExpr(valueExpr, stops, 1)
    const b = buildChannelInterpExpr(valueExpr, stops, 2)

    if (showCurrentExtent) {
      // Blend raster opacity smoothly over 100% opaque borderless solid extent fill
      return [
        'color',
        blendOverSolidExtent(r, extentRgb[0]),
        blendOverSolidExtent(g, extentRgb[1]),
        blendOverSolidExtent(b, extentRgb[2]),
        1,
      ]
    }
    return ['color', r, g, b, ['var', 'rasterOpacity']]
  }

  if (metric === 'deltaH') {
    const deltaHExpr = ['*', ['band', 2], 0.1]
    const anchorTop = Math.max(safeRange.max, edges[edges.length - 1] + 2)
    const stopValues = [...edges, anchorTop]
    const stops = ensureStrictStops(
      stopValues.map((val, idx) => ({
        value: val,
        color: colors[Math.max(0, colors.length - 1 - idx)],
      })),
    )

    const activeColorExpr = buildActiveColor(deltaHExpr, stops, EXTENT_DELTAH_RGB)
    const retreatedDeltaHColor = [
      'color',
      buildChannelInterpExpr(deltaHExpr, stops, 0),
      buildChannelInterpExpr(deltaHExpr, stops, 1),
      buildChannelInterpExpr(deltaHExpr, stops, 2),
      ['var', 'rasterOpacity'],
    ]

    return {
      variables: { rasterOpacity: safeOpacity },
      color: [
        'case',
        isOutsideDomain,
        [0, 0, 0, 0],
        isRetreatedPixel,
        showRetreatZone
          ? ['color', 136, 19, 55, ['clamp', ['var', 'rasterOpacity'], 0.35, 0.96]]
          : retreatedDeltaHColor,
        activeColorExpr,
      ],
    }
  }

  // Remaining ice thickness H_t (m)
  const thicknessExpr = ['*', ['band', 1], 0.1]
  const anchorLow = Math.max(0, Math.min(safeRange.min, edges[0] * 0.35))
  const stopValues = [anchorLow, ...edges]
  const stops = ensureStrictStops(
    stopValues.map((val, idx) => ({
      value: val,
      color: colors[Math.min(idx, colors.length - 1)],
    })),
  )

  const activeColorExpr = buildActiveColor(thicknessExpr, stops, EXTENT_THICKNESS_RGB)

  return {
    variables: { rasterOpacity: safeOpacity },
    color: [
      'case',
      isOutsideDomain,
      [0, 0, 0, 0],
      isRetreatedPixel,
      showRetreatZone
        ? [
            'color',
            RETREAT_ZONE_RGBA[0],
            RETREAT_ZONE_RGBA[1],
            RETREAT_ZONE_RGBA[2],
            ['clamp', ['var', 'rasterOpacity'], 0.35, 0.95],
          ]
        : [0, 0, 0, 0],
      activeColorExpr,
    ],
  }
}

function fmtNum(n: number): string {
  if (Math.abs(n) >= 10) return String(Math.round(n))
  const rounded = Math.round(n * 10) / 10
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1)
}

/**
 * Generates 7 crisp stepped legend bins ordered highest intensity at top -> lowest at bottom,
 * identically locked to the WebGL shader stops across the full 2000-2019 series.
 */
export function getLegendBins(
  metric: DisplayMetric,
  paletteId: PaletteId,
  reversePalette: boolean,
  stretchMode: StretchMode,
  range: RenderRange,
): LegendBin[] {
  const colors = getPaletteColors(paletteId, reversePalette)
  const binCount = colors.length
  const safeRange = sanitizeRange(metric, range.min, range.max)
  const { edges, anchoredZero } = computeMetricBinEdges(
    metric,
    stretchMode,
    safeRange,
    binCount,
  )

  const bins: LegendBin[] = []

  if (metric === 'deltaH') {
    // Top = most severe thinning (< edges[0], colors[6]); Bottom = slight/gain (> edges[last], colors[0])
    for (let topIdx = 0; topIdx < binCount; topIdx++) {
      const color = colors[binCount - 1 - topIdx]
      if (topIdx === 0) {
        const thresh = edges[0]
        bins.push({
          color,
          label: `< ${fmtNum(thresh)}`,
          max: thresh,
        })
      } else if (topIdx === binCount - 1) {
        const thresh = edges[edges.length - 1]
        bins.push({
          color,
          label: `> ${fmtNum(thresh)}`,
          min: thresh,
        })
      } else {
        const lower = edges[topIdx - 1]
        const upper = edges[topIdx]
        bins.push({
          color,
          label: `${fmtNum(lower)} ~ ${fmtNum(upper)}`,
          min: lower,
          max: upper,
        })
      }
    }
    return bins
  }

  // Remaining thickness: Top = thickest (> edges[last], colors[6]); Bottom = thinnest (< edges[0], colors[0])
  for (let topIdx = 0; topIdx < binCount; topIdx++) {
    const color = colors[binCount - 1 - topIdx]

    if (topIdx === 0) {
      const threshold = edges[edges.length - 1]
      bins.push({
        color,
        label: `> ${fmtNum(threshold)}`,
        min: threshold,
      })
    } else if (topIdx === binCount - 1) {
      const upper = edges[0]
      bins.push({
        color,
        label: anchoredZero
          ? `< ${fmtNum(upper)}`
          : `${fmtNum(safeRange.min)} ~ ${fmtNum(upper)}`,
        min: safeRange.min,
        max: upper,
      })
    } else {
      const upper = edges[edges.length - topIdx]
      const lower = edges[edges.length - 1 - topIdx]
      bins.push({
        color,
        label: `${fmtNum(lower)} ~ ${fmtNum(upper)}`,
        min: lower,
        max: upper,
      })
    }
  }

  return bins
}
