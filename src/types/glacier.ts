export type PaletteId =
  | 'glacierBlue'
  | 'iceCyan'
  | 'ablationWarm'
  | 'blueRed'
  | 'viridis'
  | 'deepNavy'

export interface PalettePreset {
  id: PaletteId
  name: string
  colors: string[]
}

export type BasemapStyleId =
  | 'lightGray'
  | 'terrain'
  | 'darkGray'
  | 'satellite'
  | 'offline'

export interface BasemapPreset {
  id: BasemapStyleId
  name: string
  isDark: boolean
}

export type DisplayMetric = 'thickness' | 'deltaH'

export type StretchMode = 'thinEnhanced' | 'fixedLinear' | 'minmax' | 'manual'

export interface LayerToggleState {
  initialBoundary: boolean
  currentExtent: boolean
  retreatZone: boolean
  labels: boolean
}

export interface RenderRange {
  min: number
  max: number
}

export interface ViewportRasterStats {
  count: number
  min: number
  max: number
  mean: number
  std: number
}

export interface ScaleBarState {
  maxKm: number
  widthPx: number
  ticksKm: number[]
}

export interface PixelProbeInfo {
  lon: number
  lat: number
  rgiId: string | null
  elevationM: number | null
  thicknessM: number | null
  deltaHM: number | null
  year: number
  screenX: number
  screenY: number
}

export interface FlyToRequest {
  rgiId: string | null
  nonce: number
}

export interface BandStats {
  min: number
  max: number
  p2: number
  p98: number
}

export interface ManifestBandMeta extends BandStats {
  band: number
  scale: number
  unit: string
  label: string
}

export interface ManifestFrame {
  year: number
  cogUrl: string
  yearStatsUrl?: string
  extentGeoJsonUrl?: string
  stats: {
    thickness: BandStats
    deltaH: BandStats
    coverage?: BandStats
  }
}

export interface GlacierManifest {
  schemaVersion: string
  title: string
  subtitle: string
  crs: string
  sourceCrs: string
  iceDensityKgM3: number
  nodata: number
  pixelResolutionM: number
  basinExtent3857: [number, number, number, number]
  basinExtent4326: [number, number, number, number]
  years: number[]
  historicalEndYear?: number | null
  scenarioLabel?: string | null
  bands: {
    thickness: ManifestBandMeta
    deltaH: ManifestBandMeta
    coverage?: ManifestBandMeta
  }
  elevationCogUrl: string
  initialOutlinesUrl: string
  summaryUrl: string
  glacierStatsUrlTemplate: string
  annualYearStatsUrlTemplate?: string
  frames: ManifestFrame[]
}

export interface InitialMetrics {
  areaKm2: number
  volumeKm3: number
  massGt: number
  meanThicknessM: number
}

export interface AnnualMetricPoint {
  year: number
  areaKm2: number
  volumeKm3: number
  massGt: number
  meanThicknessM: number
  meanDeltaHM: number
  areaChangeKm2: number
  areaChangePct: number
  volumeChangePct: number
  thicknessChangePct: number
  massBalanceMwe: number
  activeCells: number
}

export interface GlacierIndexItem {
  rgiId: string
  displayName: string
  centerLon: number
  centerLat: number
  bbox4326: [number, number, number, number]
  bbox3857: [number, number, number, number]
  elevMinM: number
  elevMaxM: number
  elevMeanM: number
  areaInitKm2: number
  volumeInitKm3: number
  massInitGt: number
  meanThicknessInitM: number
  meanAnnualMassBalanceMwe: number
  cumulativeMassBalanceMwe: number
  depletionYear?: number | null
  /** Optional in v2.0 slim summary (loaded on demand via per-year snapshots & per-glacier detail JSON) */
  annual?: AnnualMetricPoint[]
}

/** Compact per-year snapshot row: [areaKm2, areaChangePct, meanDeltaHM, meanThicknessM, activeCells] */
export type AnnualYearRowTuple = [number, number, number, number, number]

export interface AnnualYearSnapshot {
  year: number
  columns?: string[]
  rows: AnnualYearRowTuple[]
}

export interface BasinSummary {
  schemaVersion?: string
  glacierCount: number
  years: number[]
  historicalEndYear?: number | null
  scenarioLabel?: string | null
  initial: InitialMetrics
  meanAnnualMassBalanceMwe: number
  annual: AnnualMetricPoint[]
  glaciers: GlacierIndexItem[]
}

export interface AccuracyWindowItem {
  window: string
  observedMwePerYear: number
  simulatedMwePerYear: number
  residualMwePerYear: number
  uncertaintyMwePerYear: number
}

export interface CalibrationMetrics {
  fourWindowRmseMwe: number | null
  twentyYearRmseMwe: number | null
  r2: number | null
}

export interface GlacierDetailStats {
  rgiId: string
  displayName: string
  centerLon: number
  centerLat: number
  elevMinM: number
  elevMaxM: number
  elevMeanM: number
  initial: InitialMetrics
  meanAnnualMassBalanceMwe: number
  depletionYear?: number | null
  annual: AnnualMetricPoint[]
  accuracyWindows: AccuracyWindowItem[]
  calibrationMetrics: CalibrationMetrics
}

export interface LegendBin {
  color: string
  label: string
  min?: number
  max?: number
}

export interface GeoJsonFeatureCollection {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    properties: Record<string, unknown> | null
    geometry: Record<string, unknown> | null
  }>
}
