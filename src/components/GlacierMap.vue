<template>
  <div class="glacier-map-host" :class="{ 'is-dark-basemap': isDarkBasemap }">
    <div ref="mapTarget" class="glacier-map-canvas" data-testid="glacier-map"></div>

    <!-- Floating vertical map toolbar animated in lockstep with rightOpen -->
    <div
      class="map-toolbar"
      :class="{ 'is-right-closed': !rightOpen }"
      @click.stop
    >
      <button
        type="button"
        class="toolbar-btn compass-btn"
        title="正北方向"
        aria-label="正北方向"
        @click="fitBasinExtent(true)"
      >
        <span class="compass-n">N</span>
        <svg class="compass-arrow" viewBox="0 0 14 14" width="12" height="12" aria-hidden="true">
          <path d="M7 1.5L11.5 12L7 9.6L2.5 12L7 1.5Z" fill="#103258" />
        </svg>
      </button>

      <div class="toolbar-group">
        <button
          type="button"
          class="toolbar-btn"
          title="放大"
          aria-label="放大地图"
          @click="zoomBy(1)"
        >
          <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
            <path d="M8 3.2V12.8M3.2 8H12.8" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" />
          </svg>
        </button>
        <div class="toolbar-sep"></div>
        <button
          type="button"
          class="toolbar-btn"
          title="缩小"
          aria-label="缩小地图"
          @click="zoomBy(-1)"
        >
          <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
            <path d="M3.2 8H12.8" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" />
          </svg>
        </button>
        <div class="toolbar-sep"></div>
        <button
          type="button"
          class="toolbar-btn"
          title="缩放至全研究区范围"
          aria-label="重置研究区视图"
          @click="fitBasinExtent(true)"
        >
          <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
            <path
              d="M2.5 6V3.5C2.5 2.95 2.95 2.5 3.5 2.5H6M10 2.5H12.5C13.05 2.5 13.5 2.95 13.5 3.5V6M13.5 10V12.5C13.5 13.05 13.05 13.5 12.5 13.5H10M6 13.5H3.5C2.95 13.5 2.5 13.05 2.5 12.5V10"
              fill="none"
              stroke="currentColor"
              stroke-width="1.65"
              stroke-linecap="round"
            />
          </svg>
        </button>
      </div>
    </div>

    <!-- Subtle loading badge when switching frames -->
    <Transition name="fade-fast">
      <div v-if="rasterLoading" class="map-loading-pill" role="status" aria-live="polite">
        <span class="loading-dot"></span>
        <span>正在加载 {{ targetYear }} 年冰川栅格…</span>
      </div>
    </Transition>

    <!-- Non-blocking raster error banner -->
    <div v-if="rasterError" class="map-error-pill" role="alert">
      <span>{{ rasterError }}</span>
      <button type="button" @click="requestFrame(true, true)">重试</button>
    </div>

    <!-- Crisp SVG leader pointer connecting callout edge directly to selected glacier anchor -->
    <svg
      v-if="calloutVisible && calloutData && calloutLayout.leader"
      class="callout-leader-svg"
      :viewBox="`0 0 ${hostWidth} ${hostHeight}`"
      aria-hidden="true"
    >
      <defs>
        <filter id="calloutLeaderShadow" x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="0" dy="1.5" stdDeviation="2.2" flood-color="#091d36" flood-opacity="0.45" />
        </filter>
      </defs>
      <polygon
        :points="calloutLayout.leader.wedgePoints"
        fill="rgba(248, 251, 255, 0.95)"
        stroke="rgba(16, 50, 88, 0.42)"
        stroke-width="1"
        stroke-linejoin="round"
        filter="url(#calloutLeaderShadow)"
      />
      <circle
        :cx="calloutLayout.leader.ax"
        :cy="calloutLayout.leader.ay"
        r="5"
        fill="#facc15"
        stroke="#ffffff"
        stroke-width="1.8"
        filter="url(#calloutLeaderShadow)"
      />
    </svg>

    <!-- Selected Glacier / Pixel Probe Callout Card (tethered next to selected glacier) -->
    <Transition name="popup-pop">
      <div
        v-if="calloutVisible && calloutData"
        class="unit-callout glass-panel"
        :style="calloutStyle"
        role="dialog"
        aria-label="单元信息"
        @click.stop
      >
        <div class="unit-callout-head">
          <div class="unit-callout-title">
            <svg viewBox="0 0 18 18" width="15" height="15" aria-hidden="true">
              <path
                d="M9 2.2L15.8 5.8L9 9.4L2.2 5.8L9 2.2Z"
                fill="#2d7fd3"
                opacity="0.22"
                stroke="#1b4f82"
                stroke-width="1.35"
                stroke-linejoin="round"
              />
              <path
                d="M2.2 9.2L9 12.8L15.8 9.2M2.2 12.4L9 16L15.8 12.4"
                fill="none"
                stroke="#1b4f82"
                stroke-width="1.35"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            <span>{{ calloutData.headerTitle }}</span>
          </div>
          <button
            type="button"
            class="unit-callout-close"
            aria-label="关闭单元信息"
            @click="dismissSelection"
          >
            ×
          </button>
        </div>

        <div class="unit-callout-body tnum">
          <div class="callout-row">
            <span class="callout-key">冰川编号：</span>
            <strong class="callout-val callout-id">{{ calloutData.rgiId }}</strong>
          </div>
          <div class="callout-row">
            <span class="callout-key">经纬度：</span>
            <span class="callout-val">{{ calloutData.coordText }}</span>
          </div>
          <div class="callout-row">
            <span class="callout-key">海拔：</span>
            <span class="callout-val">{{ calloutData.elevationText }}</span>
          </div>
          <div v-if="calloutData.meanThicknessText !== null" class="callout-row">
            <span class="callout-key">平均冰厚：</span>
            <span class="callout-val val-thickness">{{ calloutData.meanThicknessText }}</span>
          </div>
          <div v-if="calloutData.deltaHText !== null" class="callout-row">
            <span class="callout-key">累计ΔH：</span>
            <span class="callout-val" :class="calloutData.deltaHClass">
              {{ calloutData.deltaHText }}
            </span>
          </div>
          <div v-if="calloutData.areaText !== null" class="callout-row">
            <span class="callout-key">冰川面积：</span>
            <span class="callout-val">{{ calloutData.areaText }}</span>
          </div>
          <div v-if="calloutData.areaChangeText !== null" class="callout-row">
            <span class="callout-key">面积变化：</span>
            <span class="callout-val">{{ calloutData.areaChangeText }}</span>
          </div>
          <div v-if="calloutData.depletionText !== null" class="callout-row">
            <span class="callout-key">预计消亡：</span>
            <span class="callout-val val-depletion">{{ calloutData.depletionText }}</span>
          </div>

          <!-- Live 30 m COG pixel probe readout -->
          <div v-if="calloutData.hasPixelMetrics" class="pixel-probe-strip">
            <div class="pixel-probe-caption">像元实测</div>
            <div class="pixel-probe-grid">
              <div class="pixel-metric">
                <span class="pixel-label">像元冰厚</span>
                <strong>{{ calloutData.pixelThicknessText }}</strong>
              </div>
              <div class="pixel-metric">
                <span class="pixel-label">像元ΔH</span>
                <strong>{{ calloutData.pixelDeltaHText }}</strong>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import 'ol/ol.css'
import OLMap from 'ol/Map.js'
import View from 'ol/View.js'
import Feature, { type FeatureLike } from 'ol/Feature.js'
import TileLayer from 'ol/layer/Tile.js'
import VectorLayer from 'ol/layer/Vector.js'
import WebGLTileLayer from 'ol/layer/WebGLTile.js'
import Graticule from 'ol/layer/Graticule.js'
import XYZ from 'ol/source/XYZ.js'
import VectorSource from 'ol/source/Vector.js'
import GeoTIFF from 'ol/source/GeoTIFF.js'
import GeoJSON from 'ol/format/GeoJSON.js'
import Point from 'ol/geom/Point.js'
import type Geometry from 'ol/geom/Geometry.js'
import type Tile from 'ol/Tile.js'
import type ImageTile from 'ol/ImageTile.js'
import {
  Circle as CircleStyle,
  Fill,
  Stroke,
  Style,
  Text,
} from 'ol/style.js'
import { defaults as defaultControls } from 'ol/control.js'
import { defaults as defaultInteractions } from 'ol/interaction.js'
import {
  fromLonLat,
  get as getProjection,
  toLonLat,
  transformExtent,
} from 'ol/proj.js'
import { unByKey } from 'ol/Observable.js'
import type { EventsKey } from 'ol/events.js'
import proj4 from 'proj4'
import { register } from 'ol/proj/proj4.js'
import { fromUrl as geotiffFromUrl, type GeoTIFFImage } from 'geotiff'

import {
  buildCogStyle,
  buildCogStyleSignature,
  getBasemapPreset,
  getZoomLod,
  resolveMetricRange,
  type CogStyleParams,
} from '../lib/cog-style'
import { loadInitialOutlinesGeoJson } from '../lib/data-client'
import type {
  AnnualYearSnapshot,
  BasemapStyleId,
  BasinSummary,
  DisplayMetric,
  FlyToRequest,
  GlacierDetailStats,
  GlacierIndexItem,
  GlacierManifest,
  LayerToggleState,
  PaletteId,
  PixelProbeInfo,
  RenderRange,
  ScaleBarState,
  StretchMode,
} from '../types/glacier'

// Register EPSG:32646 (UTM 46N) as fallback alongside native EPSG:3857
if (!getProjection('EPSG:32646')) {
  proj4.defs(
    'EPSG:32646',
    '+proj=utm +zone=46 +datum=WGS84 +units=m +no_defs +type=crs',
  )
  register(proj4)
}

const props = withDefaults(
  defineProps<{
    manifest: GlacierManifest | null
    summary: BasinSummary | null
    yearIndex: number
    yearSnapshot?: AnnualYearSnapshot | null
    glacierDetail?: GlacierDetailStats | null
    basemap: BasemapStyleId
    metric: DisplayMetric
    paletteId: PaletteId
    reversePalette: boolean
    layers: LayerToggleState
    opacity: number
    stretchMode: StretchMode
    manualMin: number
    manualMax: number
    selectedRgiId: string | null
    flyToRequest: FlyToRequest | null
    leftOpen?: boolean
    rightOpen?: boolean
  }>(),
  {
    yearSnapshot: null,
    glacierDetail: null,
    leftOpen: true,
    rightOpen: true,
  },
)

const emit = defineEmits<{
  selectGlacier: [rgiId: string | null]
  pausePlayback: []
  loading: [busy: boolean]
  frameReady: [yearIndex: number]
  rangeComputed: [range: RenderRange]
  scaleChange: [scale: ScaleBarState]
  pixelProbe: [info: PixelProbeInfo | null]
  error: [message: string]
}>()

// ---------------- High-Throughput Local Dual-Slot COG Engine Constants ----------------
const FRAME_FADE_MS = 48
const FRAME_DEBOUNCE_MS = 12
const RAPID_FRAME_DEBOUNCE_MS = 0
const FRAME_TIMEOUT_MS = 10000
const RAPID_FRAME_TIMEOUT_MS = 6000
const NORMAL_RENDER_SETTLE_MS = 16
const RAPID_RENDER_SETTLE_MS = 0
const LOADING_PILL_DELAY_MS = 160
const PRELOAD_OPACITY = 0.001
const SOURCE_RETIRE_MS = 2500
const SOURCE_CACHE_SIZE = 32
const PRELOAD_AHEAD = 2

const PLAYBACK_ACTIVITY_MAX_INTERVAL_MS = 1800
const PLAYBACK_ACTIVITY_HOLD_MS = 2100
const RAPID_PLAYBACK_INTERVAL_MS = 450
const RAPID_PLAYBACK_HOLD_MS = 1000
const PLAYBACK_PRELOAD_DELAY_MS = 16
const RAPID_PRELOAD_DELAY_MS = 8
const STATIC_METADATA_PRELOAD_DELAY_MS = 110
const IDLE_EXACT_FRAME_DELAY_MS = 420
const ZOOM_LOD_UPDATE_MS = 60

const REMOTE_TILE_TIMEOUT_MS = 6500
const MAX_REMOTE_TILE_INFLIGHT = 6

type SourceCacheEntry = {
  key: string
  frameIndex: number
  source: GeoTIFF
  abort: AbortController
  viewPromise: Promise<unknown>
  lastUsed: number
}

type RasterSlot = {
  name: 'A' | 'B'
  layer?: WebGLTileLayer
  source?: GeoTIFF
  sourceEntry?: SourceCacheEntry
  key?: string
  frameIndex?: number
  styleSignature?: string
  ready: boolean
  loading: boolean
  loadId: number
  abort?: AbortController
  promise?: Promise<boolean>
  loadMode?: 'foreground' | 'preload'
}

const mapTarget = ref<HTMLDivElement | null>(null)
const hostWidth = ref(1440)
const hostHeight = ref(838)
const rasterLoading = ref(false)
const rasterError = ref('')
const currentZoom = ref(10)
const displayedFrameIndex = ref(props.yearIndex)
const activeProbe = ref<PixelProbeInfo | null>(null)
const anchorScreen = ref<{ x: number; y: number } | null>(null)
const calloutDismissed = ref(false)

const isDarkBasemap = computed(() => getBasemapPreset(props.basemap).isDark)

const activeYear = computed(() => {
  const frames = props.manifest?.frames
  if (frames && frames.length > 0) {
    const idx = Math.max(0, Math.min(frames.length - 1, displayedFrameIndex.value))
    return frames[idx].year
  }
  const years = props.summary?.years
  if (years && years.length > 0) {
    const idx = Math.max(0, Math.min(years.length - 1, props.yearIndex))
    return years[idx]
  }
  return 2000 + Math.max(0, props.yearIndex)
})

const targetYear = computed(() => {
  const frames = props.manifest?.frames
  if (frames && frames.length > 0) {
    const idx = Math.max(0, Math.min(frames.length - 1, props.yearIndex))
    return frames[idx].year
  }
  return activeYear.value
})

const glacierIndexLookup = computed(() => {
  const idxMap = new Map<string, number>()
  const list = props.summary?.glaciers ?? []
  for (let i = 0; i < list.length; i++) {
    idxMap.set(list[i].rgiId, i)
  }
  return idxMap
})

const selectedGlacier = computed<GlacierIndexItem | null>(() => {
  if (!props.selectedRgiId || !props.summary) return null
  const idx = glacierIndexLookup.value.get(props.selectedRgiId)
  return idx !== undefined ? (props.summary.glaciers[idx] ?? null) : null
})

const effectiveRenderRange = computed<RenderRange>(() =>
  resolveMetricRange(
    props.manifest,
    props.metric,
    props.stretchMode,
    props.manualMin,
    props.manualMax,
  ),
)

const calloutVisible = computed(() => {
  if (calloutDismissed.value) return false
  return !!(selectedGlacier.value || activeProbe.value)
})

function formatLatLon(lat: number, lon: number): string {
  const latDir = lat >= 0 ? 'N' : 'S'
  const lonDir = lon >= 0 ? 'E' : 'W'
  return `${Math.abs(lat).toFixed(4)}°${latDir}, ${Math.abs(lon).toFixed(4)}°${lonDir}`
}

function formatSigned(val: number, digits = 2, suffix = ''): string {
  const sign = val > 0 ? '+' : ''
  return `${sign}${val.toFixed(digits)}${suffix}`
}

const calloutData = computed(() => {
  const glacier = selectedGlacier.value
  const probe = activeProbe.value
  if (!glacier && !probe) return null

  const year = activeYear.value
  let meanThicknessVal: number | null = null
  let deltaHVal: number | null = null
  let areaVal: number | null = null
  let areaChangeKm2: number | null = null
  let areaChangePct: number | null = null
  let activeCellsVal: number | null = null

  const detailMatch =
    glacier &&
    props.glacierDetail &&
    props.glacierDetail.rgiId === glacier.rgiId
      ? props.glacierDetail
      : null

  const detailPoint =
    detailMatch?.annual.find((pt) => pt.year === year) ??
    glacier?.annual?.find((pt) => pt.year === year) ??
    null

  if (detailPoint) {
    meanThicknessVal = detailPoint.meanThicknessM
    deltaHVal = detailPoint.meanDeltaHM
    areaVal = detailPoint.areaKm2
    areaChangeKm2 = detailPoint.areaChangeKm2
    areaChangePct = detailPoint.areaChangePct
    activeCellsVal = detailPoint.activeCells
  } else if (glacier && props.yearSnapshot && props.yearSnapshot.year === year) {
    const idx = glacierIndexLookup.value.get(glacier.rgiId)
    const tuple = idx !== undefined ? props.yearSnapshot.rows[idx] : undefined
    if (tuple) {
      areaVal = tuple[0]
      areaChangePct = tuple[1]
      deltaHVal = tuple[2]
      meanThicknessVal = tuple[3]
      activeCellsVal = tuple[4]
      areaChangeKm2 = Number((areaVal - glacier.areaInitKm2).toFixed(4))
    }
  }

  const useProbeCoords =
    probe && (!glacier || probe.rgiId === glacier.rgiId)

  const lat = useProbeCoords ? probe.lat : (glacier?.centerLat ?? probe?.lat ?? 0)
  const lon = useProbeCoords ? probe.lon : (glacier?.centerLon ?? probe?.lon ?? 0)

  const elevVal =
    useProbeCoords && probe.elevationM !== null
      ? probe.elevationM
      : (glacier?.elevMeanM ?? probe?.elevationM ?? null)

  const hasPixelMetrics = !!(
    useProbeCoords &&
    (probe.thicknessM !== null || probe.deltaHM !== null)
  )

  const depletionYear = glacier?.depletionYear ?? null
  const isDepletedNow =
    (depletionYear !== null && year >= depletionYear) ||
    (activeCellsVal !== null && activeCellsVal === 0)

  return {
    headerTitle: glacier ? '单元信息' : '像元信息',
    rgiId: glacier?.displayName || glacier?.rgiId || probe?.rgiId || '未归属冰川',
    coordText: formatLatLon(lat, lon),
    elevationText:
      elevVal !== null ? `${Math.round(elevVal).toLocaleString('en-US')} m` : '—',
    meanThicknessText:
      meanThicknessVal !== null ? `${meanThicknessVal.toFixed(1)} m` : null,
    deltaHText: deltaHVal !== null ? formatSigned(deltaHVal, 2, ' m') : null,
    deltaHClass:
      deltaHVal !== null && deltaHVal < 0
        ? 'val-negative'
        : deltaHVal !== null && deltaHVal > 0
          ? 'val-positive'
          : '',
    areaText: areaVal !== null ? `${areaVal.toFixed(2)} km²` : null,
    areaChangeText:
      areaChangeKm2 !== null && areaChangePct !== null
        ? `${formatSigned(areaChangeKm2, 2, ' km²')} / ${formatSigned(areaChangePct, 1, '%')}`
        : null,
    depletionText:
      depletionYear !== null
        ? isDepletedNow
          ? `${depletionYear}年 · 已完全消融`
          : `${depletionYear}年`
        : null,
    hasPixelMetrics,
    pixelThicknessText:
      probe?.thicknessM !== null && probe?.thicknessM !== undefined
        ? `${probe.thicknessM.toFixed(1)} m`
        : '—',
    pixelDeltaHText:
      probe?.deltaHM !== null && probe?.deltaHM !== undefined
        ? formatSigned(probe.deltaHM, 1, ' m')
        : '—',
  }
})

function clampVal(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v))
}

const calloutLayout = computed(() => {
  const w = Math.max(320, hostWidth.value)
  const h = Math.max(240, hostHeight.value)
  const cardW = 272
  const cardH = calloutData.value?.hasPixelMetrics ? 276 : 216

  // Safe inner viewport bounds inside .glacier-map-host
  const safeLeft = props.leftOpen && w > 1050 ? 298 : 16
  const safeRight = props.rightOpen && w > 1050 ? w - 426 : w - 66
  const safeTop = 16
  const safeBottom = h - 98

  const maxX = Math.max(safeLeft, safeRight - cardW)
  const maxY = Math.max(safeTop, safeBottom - cardH)
  // 68px horizontal clearance keeps centered RGI60-13.xxxxx map labels (~110px wide) completely unobstructed
  const gap = 68

  const anchor = anchorScreen.value
  const anchorUsable =
    !!anchor &&
    Number.isFinite(anchor.x) &&
    Number.isFinite(anchor.y) &&
    anchor.x >= -40 &&
    anchor.x <= w + 40 &&
    anchor.y >= -40 &&
    anchor.y <= h + 40

  let cardX = Math.round((safeLeft + maxX) * 0.5)
  let cardY = Math.round((safeTop + maxY) * 0.42)

  if (anchorUsable && anchor) {
    const ax = anchor.x
    const ay = anchor.y

    if (ax + gap + cardW <= safeRight) {
      // Place cleanly to the right of the glacier (matches mockup)
      cardX = ax + gap
      cardY = ay - cardH * 0.46
    } else if (ax - gap - cardW >= safeLeft) {
      // Place cleanly to the left of the glacier
      cardX = ax - gap - cardW
      cardY = ay - cardH * 0.46
    } else if (ay - gap - cardH >= safeTop) {
      // Place cleanly above the glacier
      cardX = ax - cardW * 0.5
      cardY = ay - gap - cardH
    } else if (ay + gap + cardH <= safeBottom) {
      // Place cleanly below the glacier
      cardX = ax - cardW * 0.5
      cardY = ay + gap
    } else {
      // Fallback: pick whichever horizontal side has more space
      const spaceRight = safeRight - ax
      const spaceLeft = ax - safeLeft
      cardX = spaceRight >= spaceLeft ? ax + gap : ax - gap - cardW
      cardY = ay - cardH * 0.46
    }
  }

  cardX = Math.round(clampVal(cardX, safeLeft, maxX))
  cardY = Math.round(clampVal(cardY, safeTop, maxY))

  let leader: {
    ax: number
    ay: number
    wedgePoints: string
  } | null = null

  if (
    anchor &&
    anchor.x >= 4 &&
    anchor.x <= w - 4 &&
    anchor.y >= 4 &&
    anchor.y <= h - 4
  ) {
    const ax = anchor.x
    const ay = anchor.y
    const insideCard =
      ax >= cardX - 4 &&
      ax <= cardX + cardW + 4 &&
      ay >= cardY - 4 &&
      ay <= cardY + cardH + 4

    if (!insideCard) {
      let b1x = cardX
      let b1y = cardY
      let b2x = cardX
      let b2y = cardY

      if (ax < cardX) {
        // Attach to left edge of card (tuck 2px under card edge for zero seam)
        const ex = cardX + 2
        const ey = clampVal(ay, cardY + 38, cardY + cardH - 22)
        b1x = ex
        b1y = ey - 5.5
        b2x = ex
        b2y = ey + 5.5
      } else if (ax > cardX + cardW) {
        // Attach to right edge of card
        const ex = cardX + cardW - 2
        const ey = clampVal(ay, cardY + 38, cardY + cardH - 22)
        b1x = ex
        b1y = ey - 5.5
        b2x = ex
        b2y = ey + 5.5
      } else if (ay < cardY) {
        // Attach to top edge of card
        const ex = clampVal(ax, cardX + 28, cardX + cardW - 28)
        const ey = cardY + 2
        b1x = ex - 5.5
        b1y = ey
        b2x = ex + 5.5
        b2y = ey
      } else {
        // Attach to bottom edge of card
        const ex = clampVal(ax, cardX + 28, cardX + cardW - 28)
        const ey = cardY + cardH - 2
        b1x = ex - 5.5
        b1y = ey
        b2x = ex + 5.5
        b2y = ey
      }

      leader = {
        ax,
        ay,
        wedgePoints: `${b1x.toFixed(1)},${b1y.toFixed(1)} ${ax.toFixed(1)},${ay.toFixed(1)} ${b2x.toFixed(1)},${b2y.toFixed(1)}`,
      }
    }
  }

  return {
    left: cardX,
    top: cardY,
    leader,
  }
})

const calloutStyle = computed(() => ({
  left: `${calloutLayout.value.left}px`,
  top: `${calloutLayout.value.top}px`,
}))

// ---------------- Map & Layer State ----------------
let map: OLMap | undefined
const basemapLayers = new Map<BasemapStyleId, TileLayer<XYZ>>()
let offlineGraticuleLayer: Graticule | undefined
let resizeObserver: ResizeObserver | undefined
let resolutionListenerKey: EventsKey | undefined
let elevationImagePromise: Promise<GeoTIFFImage | null> | null = null

let disposed = false
let webglSupported: boolean | undefined
let initialFitDone = false
let pendingInitialFit = false
let mapMoving = false
let pixelProbeSeq = 0
let outlinesLoadedUrl = ''

let activeSlot: RasterSlot | undefined
let rasterSwapAnimation: number | undefined
let rasterSwapToken = 0
let frameDebounceTimer: ReturnType<typeof setTimeout> | undefined
let preloadTimer: ReturnType<typeof setTimeout> | undefined
let playbackIdleTimer: ReturnType<typeof setTimeout> | undefined
let zoomLodTimer: ReturnType<typeof setTimeout> | undefined
let loadingPillTimer: ReturnType<typeof setTimeout> | undefined
let warmupTimer: ReturnType<typeof setTimeout> | undefined
let warmupGeneration = 0
let lastZoomLodLevel = -1
let aheadGeneration = 0
let sourceUseClock = 0

let desiredFrameIndex = props.yearIndex
let framePumpRunning = false
let framePumpForce = false

let lastObservedFrameIndex = props.yearIndex
let lastObservedFrameAt = 0
let frameCadenceMs = Number.POSITIVE_INFINITY
let playbackDirection: 1 | -1 = 1
let playbackActiveUntil = 0
let rapidPlaybackUntil = 0

const sourceCache = new Map<string, SourceCacheEntry>()

// Remote basemap concurrency & timeout gate: prevents slow/offline internet from
// ever hogging OpenLayers' TileQueue or blocking local COG frame loads.
type RemoteTileTask = {
  tile: ImageTile
  src: string
}
const remoteTileQueue: RemoteTileTask[] = []
const activeRemoteAborts = new Set<AbortController>()
let remoteTileInflight = 0

function pumpRemoteTileQueue() {
  while (!disposed && remoteTileInflight < MAX_REMOTE_TILE_INFLIGHT && remoteTileQueue.length > 0) {
    const task = remoteTileQueue.shift()!
    const img = task.tile.getImage() as HTMLImageElement | null
    if (!img) {
      task.tile.setState(3)
      continue
    }

    remoteTileInflight++
    const ac = new AbortController()
    activeRemoteAborts.add(ac)
    const timer = window.setTimeout(() => ac.abort(), REMOTE_TILE_TIMEOUT_MS)

    fetch(task.src, {
      signal: ac.signal,
      mode: 'cors',
      cache: 'force-cache',
    })
      .then((resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
        return resp.blob()
      })
      .then((blob) => {
        if (disposed) {
          task.tile.setState(3)
          return
        }
        const objUrl = URL.createObjectURL(blob)
        const revoke = () => URL.revokeObjectURL(objUrl)
        img.addEventListener('load', revoke, { once: true })
        img.addEventListener('error', revoke, { once: true })
        img.src = objUrl
      })
      .catch(() => {
        task.tile.setState(3)
      })
      .finally(() => {
        window.clearTimeout(timer)
        activeRemoteAborts.delete(ac)
        remoteTileInflight = Math.max(0, remoteTileInflight - 1)
        pumpRemoteTileQueue()
      })
  }
}

function safeRemoteTileLoadFunction(tile: Tile, src: string) {
  if (disposed) {
    tile.setState(3)
    return
  }
  // Cap backlog so rapid zooming on bad internet drops stale queued tiles cleanly
  if (remoteTileQueue.length >= 28) {
    const stale = remoteTileQueue.shift()
    stale?.tile.setState(3)
  }
  remoteTileQueue.push({ tile: tile as ImageTile, src })
  pumpRemoteTileQueue()
}

function abortPendingRemoteTiles() {
  while (remoteTileQueue.length > 0) {
    const task = remoteTileQueue.shift()
    task?.tile.setState(3)
  }
  for (const ac of activeRemoteAborts) {
    try {
      ac.abort()
    } catch {
      // ignore
    }
  }
  activeRemoteAborts.clear()
}

const slotA: RasterSlot = {
  name: 'A',
  ready: false,
  loading: false,
  loadId: 0,
}

const slotB: RasterSlot = {
  name: 'B',
  ready: false,
  loading: false,
  loadId: 0,
}

const rasterSlots = [slotA, slotB]

// Vector sources & layers (annual current-year extent is now rendered directly in WebGL COG shader
// with 0 KB per-frame vector transfer to support 2,000+ glaciers effortlessly)
const initialBoundarySource = new VectorSource<Feature<Geometry>>()
const selectedHighlightSource = new VectorSource<Feature<Geometry>>()
const glacierLabelSource = new VectorSource<Feature<Point>>()
const boundaryByRgiId = new Map<string, Feature<Geometry>[]>()

// 2000 Initial Boundary: fine dashed line adapted cleanly to light vs dark basemaps & zoom density
const lightBoundaryStyle = new Style({
  stroke: new Stroke({
    color: 'rgba(71, 85, 105, 0.78)',
    width: 1.15,
    lineDash: [4, 3],
  }),
})
const darkBoundaryStyle = new Style({
  stroke: new Stroke({
    color: 'rgba(203, 213, 225, 0.88)',
    width: 1.05,
    lineDash: [4, 3],
  }),
})
const lightBoundarySubtleStyle = new Style({
  stroke: new Stroke({
    color: 'rgba(71, 85, 105, 0.44)',
    width: 0.75,
    lineDash: [3, 3],
  }),
})
const darkBoundarySubtleStyle = new Style({
  stroke: new Stroke({
    color: 'rgba(203, 213, 225, 0.50)',
    width: 0.75,
    lineDash: [3, 3],
  }),
})

function getBoundaryZoomTier(zoom: number): number {
  if (zoom < 8.6) return 0
  if (zoom < 10.2) return 1
  return 2
}

let lastBoundaryZoomTier = -1

const initialBoundaryLayer = new VectorLayer({
  source: initialBoundarySource,
  visible: props.layers.initialBoundary,
  zIndex: 25,
  style: () => {
    const count = props.summary?.glacierCount ?? 0
    if (count > 40) {
      const tier = getBoundaryZoomTier(currentZoom.value)
      if (tier === 0) return undefined
      if (tier === 1) {
        return isDarkBasemap.value
          ? darkBoundarySubtleStyle
          : lightBoundarySubtleStyle
      }
    }
    return isDarkBasemap.value ? darkBoundaryStyle : lightBoundaryStyle
  },
})

// Selected glacier crisp amber/gold outline (adapted to light & dark basemaps)
const selectedHighlightLayer = new VectorLayer({
  source: selectedHighlightSource,
  visible: true,
  zIndex: 28,
  style: (feature: FeatureLike) => {
    const dark = isDarkBasemap.value
    const geomType = feature.getGeometry()?.getType()
    if (geomType === 'Point') {
      return new Style({
        image: new CircleStyle({
          radius: 4.5,
          fill: new Fill({ color: dark ? '#facc15' : '#f59e0b' }),
          stroke: new Stroke({ color: '#103258', width: 1.6 }),
        }),
      })
    }
    return [
      new Style({
        stroke: new Stroke({
          color: dark ? 'rgba(250, 204, 21, 0.28)' : 'rgba(217, 119, 6, 0.24)',
          width: 5.2,
          lineJoin: 'round',
          lineCap: 'round',
        }),
      }),
      new Style({
        stroke: new Stroke({
          color: dark ? '#facc15' : '#d97706',
          width: 2.3,
          lineJoin: 'round',
          lineCap: 'round',
        }),
      }),
    ]
  },
})

// Scale-aware borderless glacier labels: caps macro-zoom collision work for 2,000+ glaciers
function buildGlacierLabelStyle(feature: FeatureLike): Style | undefined {
  const rgiId = String(feature.get('rgiId') ?? '')
  const label = String(feature.get('displayName') || rgiId)
  const isSelected = !!props.selectedRgiId && rgiId === props.selectedRgiId

  if (!isSelected) {
    const rank = Number(feature.get('areaRank') ?? 0)
    const z = currentZoom.value
    if (z < 8.5 && rank >= 18) return undefined
    if (z < 9.5 && rank >= 40) return undefined
    if (z < 11.2 && rank >= 120) return undefined
  }

  const dark = isDarkBasemap.value

  return new Style({
    zIndex: isSelected ? 300 : 20,
    image: new CircleStyle({
      radius: isSelected ? 3.8 : 2.6,
      declutterMode: 'none',
      fill: new Fill({
        color: isSelected
          ? dark
            ? '#fde047'
            : '#d97706'
          : dark
            ? '#ffffff'
            : '#103258',
      }),
      stroke: new Stroke({
        color: dark ? 'rgba(8, 22, 42, 0.90)' : 'rgba(255, 255, 255, 0.94)',
        width: 1.3,
      }),
    }),
    text: new Text({
      text: label,
      offsetY: -13,
      font: isSelected
        ? '700 13px "Times New Roman", "SimHei", "黑体", sans-serif'
        : '700 12px "Times New Roman", "SimHei", "黑体", sans-serif',
      fill: new Fill({
        color: isSelected
          ? dark
            ? '#fde047'
            : '#b45309'
          : dark
            ? '#ffffff'
            : '#0f2e52',
      }),
      stroke: new Stroke({
        color: dark ? 'rgba(8, 22, 42, 0.92)' : 'rgba(255, 255, 255, 0.94)',
        width: 3.2,
        lineJoin: 'round',
      }),
    }),
  })
}

const glacierLabelsLayer = new VectorLayer({
  source: glacierLabelSource,
  visible: props.layers.labels,
  zIndex: 32,
  declutter: true,
  style: buildGlacierLabelStyle,
})

// ---------------- Utility & Formatting ----------------
function nowMs() {
  return performance.now()
}

function clampFrameIndex(index: number) {
  const total = props.manifest?.frames.length || 0
  if (!total) return 0
  return Math.max(0, Math.min(total - 1, index))
}

function setLoadingState(busy: boolean) {
  emit('loading', busy)
  if (!busy) {
    if (loadingPillTimer) {
      clearTimeout(loadingPillTimer)
      loadingPillTimer = undefined
    }
    rasterLoading.value = false
    return
  }
  // Delay showing the loading pill so fast local COG frames never flash a spinner
  if (!loadingPillTimer && !rasterLoading.value) {
    loadingPillTimer = setTimeout(() => {
      loadingPillTimer = undefined
      rasterLoading.value = true
    }, LOADING_PILL_DELAY_MS)
  }
}

function normalizedCrs(value: string | undefined) {
  const raw = (value || 'EPSG:3857').trim()
  if (/^EPSG:\d+$/i.test(raw)) return raw.toUpperCase()
  return 'EPSG:3857'
}

function getSafeFitPadding(): [number, number, number, number] {
  const size = map?.getSize()
  const w = size?.[0] ?? hostWidth.value ?? 1440
  const top = 120
  const bottom = 96
  const left = props.leftOpen ? (w > 1120 ? 320 : w > 840 ? 292 : 28) : 56
  const right = props.rightOpen ? (w > 1120 ? 428 : w > 840 ? 380 : 28) : 88
  return [top, right, bottom, left]
}

function getAnchorCoord3857(): [number, number] | null {
  const probe = activeProbe.value
  const glacier = selectedGlacier.value
  if (probe && (!glacier || probe.rgiId === glacier.rgiId)) {
    return fromLonLat([probe.lon, probe.lat]) as [number, number]
  }
  if (glacier) {
    return fromLonLat([glacier.centerLon, glacier.centerLat]) as [number, number]
  }
  return null
}

function syncAnchorScreenPosition() {
  if (!map || !calloutVisible.value) {
    if (anchorScreen.value !== null) anchorScreen.value = null
    return
  }
  const coord = getAnchorCoord3857()
  if (!coord) {
    if (anchorScreen.value !== null) anchorScreen.value = null
    return
  }
  const px = map.getPixelFromCoordinate(coord)
  if (!px || !Number.isFinite(px[0]) || !Number.isFinite(px[1])) return
  const prev = anchorScreen.value
  if (
    !prev ||
    Math.abs(prev.x - px[0]) > 0.4 ||
    Math.abs(prev.y - px[1]) > 0.4
  ) {
    anchorScreen.value = { x: px[0], y: px[1] }
  }
}

function updateScaleBar() {
  if (!map) return
  const view = map.getView()
  const resolution = view.getResolution()
  const center = view.getCenter()
  if (!resolution || !center) return

  const [, lat] = toLonLat(center)
  const cosLat = Math.max(0.15, Math.cos((lat * Math.PI) / 180))
  const metersPerPixel = resolution * cosLat

  const candidatesKm = [
    0.2, 0.4, 0.5, 1, 2, 4, 5, 10, 20, 40, 50, 100, 200, 400, 500, 1000,
  ]
  const targetMinPx = 112
  const targetMaxPx = 196

  let chosenKm = candidatesKm[candidatesKm.length - 1]
  let chosenWidthPx = 160

  for (const km of candidatesKm) {
    const px = (km * 1000) / metersPerPixel
    if (px >= targetMinPx && px <= targetMaxPx) {
      chosenKm = km
      chosenWidthPx = px
      break
    }
    if (px > targetMaxPx) {
      chosenKm = km
      chosenWidthPx = Math.min(208, Math.max(100, px))
      break
    }
    chosenKm = km
    chosenWidthPx = Math.max(96, px)
  }

  const ticksKm = [
    0,
    Number((chosenKm * 0.25).toFixed(2)),
    Number((chosenKm * 0.5).toFixed(2)),
    chosenKm,
  ]

  emit('scaleChange', {
    maxKm: chosenKm,
    widthPx: Math.round(chosenWidthPx),
    ticksKm,
  })
}

// ---------------- COG Style Memoization (Zero-Recompile Playback) ----------------
function buildCurrentStyleParams(): CogStyleParams {
  return {
    metric: props.metric,
    paletteId: props.paletteId,
    reversePalette: props.reversePalette,
    stretchMode: props.stretchMode,
    range: effectiveRenderRange.value,
    showCurrentExtent: props.layers.currentExtent,
    showRetreatZone: props.layers.retreatZone,
    opacity: targetRasterOpacity(),
    zoom: currentZoom.value,
    nodata: props.manifest?.nodata ?? -32768,
  }
}

/**
 * Only calls WebGLTileLayer.setStyle() when the style signature has actually changed,
 * preventing costly GLSL shader recompiles and GPU tile texture cache flushes on year swaps.
 * Opacity updates use WebGL style variables (zero shader recompile!).
 */
function syncSlotStyle(slot: RasterSlot): boolean {
  if (!slot.layer) return false
  const params = buildCurrentStyleParams()
  const sig = buildCogStyleSignature(params)
  if (slot.styleSignature === sig) {
    slot.layer.updateStyleVariables({ rasterOpacity: params.opacity })
    return false
  }

  try {
    slot.layer.setStyle(buildCogStyle(params) as any)
    slot.styleSignature = sig
    return true
  } catch (err) {
    console.warn(`[GlacierMap] 更新栅格样式失败 (${slot.name})`, err)
    return false
  }
}

function applyCogStyles() {
  let changed = false
  for (const slot of rasterSlots) {
    if (syncSlotStyle(slot)) changed = true
  }
  if (changed) map?.render()
}

function scheduleZoomLodUpdate() {
  const zoom = map?.getView().getZoom()
  if (zoom === undefined || zoom === null) return

  currentZoom.value = zoom
  glacierLabelsLayer.changed()

  const boundaryTier = getBoundaryZoomTier(zoom)
  if (boundaryTier !== lastBoundaryZoomTier) {
    lastBoundaryZoomTier = boundaryTier
    initialBoundaryLayer.changed()
  }

  const nextLevel = getZoomLod(zoom).levelIndex
  if (nextLevel === lastZoomLodLevel) return
  lastZoomLodLevel = nextLevel

  if (zoomLodTimer) clearTimeout(zoomLodTimer)
  zoomLodTimer = setTimeout(() => {
    zoomLodTimer = undefined
    applyCogStyles()
  }, ZOOM_LOD_UPDATE_MS)
}

// ---------------- Source Cache & Dual-Slot WebGL COG Loading ----------------
function createGeoTiffSource(cogUrl: string, sourceAbort: AbortController) {
  const nodata = props.manifest?.nodata ?? -32768

  return new GeoTIFF({
    sources: [
      {
        url: cogUrl,
        bands: [1, 2, 3],
        nodata,
        loader: async (url, headers, signal) => {
          let abortSignal = sourceAbort.signal
          if (signal && typeof AbortSignal.any === 'function') {
            abortSignal = AbortSignal.any([signal, sourceAbort.signal])
          }

          const response = await fetch(url, {
            headers,
            signal: abortSignal,
            credentials: 'same-origin',
            cache: 'force-cache',
          })

          if (!response.ok) {
            throw new Error(`COG 栅格加载失败 (${response.status}): ${url}`)
          }
          return response
        },
      },
    ],
    normalize: false,
    // Nearest-neighbor prevents any edge interpolation bleed across glacier margins
    interpolate: false,
    transition: 0,
    wrapX: false,
    sourceOptions: {
      credentials: 'same-origin',
      allowFullFile: false,
      blockSize: 256 * 1024,
      maxRanges: 8,
      cacheSize: 32,
    },
  })
}

function sourceStillAttached(rasterSource: GeoTIFF) {
  return rasterSlots.some((slot) => slot.source === rasterSource)
}

function touchSourceEntry(entry: SourceCacheEntry) {
  entry.lastUsed = ++sourceUseClock
}

function protectedCacheKeys() {
  const keys = new Set<string>()
  const frames = props.manifest?.frames || []
  const center = props.yearIndex

  for (
    let i = Math.max(0, center - 1);
    i <= Math.min(frames.length - 1, center + PRELOAD_AHEAD);
    i++
  ) {
    const url = frames[i]?.cogUrl
    if (url) keys.add(url)
  }

  for (const slot of rasterSlots) {
    if (slot.key) keys.add(slot.key)
  }
  return keys
}

function disposeSourceLater(entry: SourceCacheEntry, attempt = 0) {
  window.setTimeout(() => {
    if (sourceStillAttached(entry.source)) {
      if (!disposed && attempt < 8) disposeSourceLater(entry, attempt + 1)
      return
    }
    try {
      entry.abort.abort()
    } catch {
      // ignore
    }
    try {
      entry.source.dispose()
    } catch {
      // ignore
    }
  }, SOURCE_RETIRE_MS)
}

function enforceSourceCacheLimit() {
  if (sourceCache.size <= SOURCE_CACHE_SIZE) return
  const protectedKeys = protectedCacheKeys()

  while (sourceCache.size > SOURCE_CACHE_SIZE) {
    const candidates = [...sourceCache.values()]
      .filter(
        (entry) =>
          !protectedKeys.has(entry.key) && !sourceStillAttached(entry.source),
      )
      .sort((a, b) => a.lastUsed - b.lastUsed)

    const victim = candidates[0]
    if (!victim) break
    sourceCache.delete(victim.key)
    disposeSourceLater(victim)
  }
}

async function ensureSourceEntry(frameIndex: number) {
  const manifest = props.manifest
  const frame = manifest?.frames[frameIndex]
  if (!manifest || !frame || disposed) return null

  const key = frame.cogUrl
  const existing = sourceCache.get(key)
  if (existing) {
    touchSourceEntry(existing)
    try {
      await existing.viewPromise
      return existing
    } catch {
      sourceCache.delete(key)
      disposeSourceLater(existing)
    }
  }

  const abort = new AbortController()
  const source = createGeoTiffSource(frame.cogUrl, abort)
  const entry: SourceCacheEntry = {
    key,
    frameIndex,
    source,
    abort,
    viewPromise: Promise.resolve(null),
    lastUsed: ++sourceUseClock,
  }

  entry.viewPromise = source.getView()
  sourceCache.set(key, entry)

  try {
    await entry.viewPromise
    touchSourceEntry(entry)
    enforceSourceCacheLimit()
    return entry
  } catch (err) {
    if (sourceCache.get(key) === entry) {
      sourceCache.delete(key)
    }
    disposeSourceLater(entry)
    throw err
  }
}

function invalidateSourceEntry(entry?: SourceCacheEntry) {
  if (!entry) return
  if (sourceCache.get(entry.key) === entry) {
    sourceCache.delete(entry.key)
  }
  disposeSourceLater(entry)
}

function cancelSlotLoad(slot: RasterSlot) {
  slot.loadId++
  slot.abort?.abort()
  slot.abort = undefined
  slot.promise = undefined
  slot.loading = false
  slot.ready = false
  slot.loadMode = undefined
}

function waitUntilSlotRendered(
  slot: RasterSlot,
  rasterSource: GeoTIFF,
  layer: WebGLTileLayer,
  abortSignal: AbortSignal,
  loadId: number,
  settleMs: number,
  timeoutMs: number,
) {
  return new Promise<boolean>((resolve) => {
    let settled = false
    let rendered = false
    let tilePending = 0
    let settleTimer: ReturnType<typeof setTimeout> | undefined
    let timeoutTimer: ReturnType<typeof setTimeout> | undefined
    const keys: EventsKey[] = []

    const finish = (ok: boolean) => {
      if (settled) return
      settled = true
      if (settleTimer) clearTimeout(settleTimer)
      if (timeoutTimer) clearTimeout(timeoutTimer)
      if (keys.length) unByKey(keys)
      abortSignal.removeEventListener('abort', onAbort)
      resolve(ok)
    }

    const scheduleReady = () => {
      if (!rendered || tilePending > 0 || settled) return
      if (settleTimer) clearTimeout(settleTimer)
      settleTimer = setTimeout(() => {
        if (
          !disposed &&
          slot.loadId === loadId &&
          !abortSignal.aborted &&
          rendered &&
          tilePending === 0
        ) {
          finish(true)
        }
      }, settleMs)
    }

    const onAbort = () => finish(false)

    keys.push(
      rasterSource.on('tileloadstart', () => {
        if (slot.loadId !== loadId || settled) return
        tilePending++
        if (settleTimer) {
          clearTimeout(settleTimer)
          settleTimer = undefined
        }
      }),
    )

    keys.push(
      rasterSource.on('tileloadend', () => {
        if (slot.loadId !== loadId || settled) return
        tilePending = Math.max(0, tilePending - 1)
        scheduleReady()
      }),
    )

    keys.push(
      rasterSource.on('tileloaderror', () => {
        if (slot.loadId !== loadId || settled) return
        finish(false)
      }),
    )

    keys.push(
      layer.once('postrender', () => {
        if (slot.loadId !== loadId || settled) return
        rendered = true
        scheduleReady()
      }),
    )

    abortSignal.addEventListener('abort', onAbort, { once: true })
    timeoutTimer = setTimeout(() => finish(false), timeoutMs)
    map?.render()
  })
}

function inactiveSlot() {
  if (activeSlot === slotA) return slotB
  if (activeSlot === slotB) return slotA
  return slotA
}

function slotForKey(key: string) {
  return rasterSlots.find(
    (slot) => slot.key === key && slot.ready && slot.layer,
  )
}

function isPlaybackLike() {
  const now = nowMs()
  return (
    now <= playbackActiveUntil &&
    Number.isFinite(frameCadenceMs) &&
    frameCadenceMs <= PLAYBACK_ACTIVITY_MAX_INTERVAL_MS
  )
}

function isRapidPlayback() {
  const now = nowMs()
  return (
    now <= rapidPlaybackUntil &&
    Number.isFinite(frameCadenceMs) &&
    frameCadenceMs < RAPID_PLAYBACK_INTERVAL_MS
  )
}

function observeFrameChange(nextIndex: number) {
  const now = nowMs()
  if (nextIndex === lastObservedFrameIndex) return

  const prevIdx = lastObservedFrameIndex
  const prevAt = lastObservedFrameAt
  const deltaIdx = nextIndex - prevIdx
  const deltaAbs = Math.abs(deltaIdx)
  const deltaMs = prevAt > 0 ? now - prevAt : Number.POSITIVE_INFINITY

  lastObservedFrameIndex = nextIndex
  lastObservedFrameAt = now

  if (
    deltaAbs >= 1 &&
    deltaAbs <= 2 &&
    Number.isFinite(deltaMs) &&
    deltaMs >= 40 &&
    deltaMs <= PLAYBACK_ACTIVITY_MAX_INTERVAL_MS * 1.4
  ) {
    const perFrameMs = deltaMs / deltaAbs
    frameCadenceMs = Number.isFinite(frameCadenceMs)
      ? frameCadenceMs * 0.65 + perFrameMs * 0.35
      : perFrameMs
    playbackDirection = deltaIdx >= 0 ? 1 : -1
    playbackActiveUntil = now + PLAYBACK_ACTIVITY_HOLD_MS
    if (frameCadenceMs < RAPID_PLAYBACK_INTERVAL_MS) {
      rapidPlaybackUntil = now + RAPID_PLAYBACK_HOLD_MS
    }
  } else if (deltaAbs > 2 || deltaMs > PLAYBACK_ACTIVITY_MAX_INTERVAL_MS * 1.5) {
    frameCadenceMs = Number.POSITIVE_INFINITY
    playbackActiveUntil = 0
    rapidPlaybackUntil = 0
  }

  if (playbackIdleTimer) clearTimeout(playbackIdleTimer)
  playbackIdleTimer = setTimeout(() => {
    playbackIdleTimer = undefined
    frameCadenceMs = Number.POSITIVE_INFINITY
    playbackActiveUntil = 0
    rapidPlaybackUntil = 0
    desiredFrameIndex = clampFrameIndex(props.yearIndex)
    if (activeSlot?.frameIndex !== desiredFrameIndex) {
      requestFrame(false, true)
    }
  }, IDLE_EXACT_FRAME_DELAY_MS)
}

async function prepareSlot(
  slot: RasterSlot,
  frameIndex: number,
  foreground: boolean,
) {
  const manifest = props.manifest
  const frame = manifest?.frames[frameIndex]
  if (!manifest || !frame || disposed || !map) return false

  if (slot.key === frame.cogUrl && slot.ready && slot.source && slot.layer) {
    if (slot.sourceEntry) touchSourceEntry(slot.sourceEntry)
    syncSlotStyle(slot)
    return true
  }

  if (slot.key === frame.cogUrl && slot.loading && slot.promise) {
    return slot.promise
  }

  cancelSlotLoad(slot)
  const loadId = slot.loadId
  const renderAbort = new AbortController()
  slot.abort = renderAbort
  slot.loading = true
  slot.ready = false
  slot.loadMode = foreground ? 'foreground' : 'preload'
  slot.key = frame.cogUrl
  slot.frameIndex = frameIndex

  const promise = (async () => {
    let entry: SourceCacheEntry | null = null

    try {
      if (foreground) setLoadingState(true)

      if (webglSupported === undefined) {
        const canvas = document.createElement('canvas')
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl')
        webglSupported = !!gl
        gl?.getExtension('WEBGL_lose_context')?.loseContext()
      }

      if (!webglSupported) {
        throw new Error('当前浏览器不支持 WebGL 渲染上下文')
      }

      const crs = normalizedCrs(manifest.crs)
      if (!getProjection(crs)) {
        throw new Error(`未注册投影坐标系: ${crs}`)
      }

      entry = await ensureSourceEntry(frameIndex)
      if (!entry) return false

      await entry.viewPromise

      if (
        disposed ||
        renderAbort.signal.aborted ||
        slot.loadId !== loadId ||
        slot.key !== frame.cogUrl
      ) {
        return false
      }

      touchSourceEntry(entry)
      const nextSource = entry.source
      slot.sourceEntry = entry

      let layer = slot.layer
      const styleParams = buildCurrentStyleParams()
      const nextSig = buildCogStyleSignature(styleParams)

      if (!layer) {
        layer = new WebGLTileLayer({
          source: nextSource,
          opacity: PRELOAD_OPACITY,
          zIndex: activeSlot ? 19 : 20,
          preload: 0,
          cacheSize: 512,
          style: buildCogStyle(styleParams) as any,
        })
        slot.layer = layer
        slot.source = nextSource
        slot.styleSignature = nextSig
        map.addLayer(layer)
      } else {
        layer.setOpacity(PRELOAD_OPACITY)
        layer.setZIndex(19)
        layer.setVisible(true)
        // Only recompile WebGL shaders when style parameters actually changed
        if (slot.styleSignature !== nextSig) {
          layer.setStyle(buildCogStyle(styleParams) as any)
          slot.styleSignature = nextSig
        }
        if (slot.source !== nextSource) {
          layer.setSource(nextSource)
        }
        slot.source = nextSource
      }

      const rapid = isRapidPlayback() || isPlaybackLike()
      const ok = await waitUntilSlotRendered(
        slot,
        nextSource,
        layer,
        renderAbort.signal,
        loadId,
        rapid ? RAPID_RENDER_SETTLE_MS : NORMAL_RENDER_SETTLE_MS,
        rapid ? RAPID_FRAME_TIMEOUT_MS : FRAME_TIMEOUT_MS,
      )

      if (!ok) {
        if (!renderAbort.signal.aborted && slot.loadId === loadId) {
          invalidateSourceEntry(entry)
          throw new Error(`冰川栅格瓦片渲染超时 (${frame.year})`)
        }
        return false
      }

      if (
        disposed ||
        renderAbort.signal.aborted ||
        slot.loadId !== loadId ||
        slot.key !== frame.cogUrl
      ) {
        return false
      }

      slot.ready = true
      slot.loading = false
      slot.abort = undefined
      slot.loadMode = undefined

      enforceSourceCacheLimit()
      return true
    } catch (err) {
      if (slot.loadId !== loadId || renderAbort.signal.aborted || disposed) {
        return false
      }
      const message = err instanceof Error ? err.message : '栅格加载失败'
      console.error(`[GlacierMap] 帧加载失败 (${slot.name})`, err)
      slot.loading = false
      slot.ready = false
      slot.loadMode = undefined

      if (foreground) {
        rasterError.value = activeSlot ? `${message}（已保留当前帧）` : message
        emit('error', message)
      }
      return false
    } finally {
      if (slot.loadId === loadId) {
        slot.promise = undefined
        if (foreground) setLoadingState(false)
      }
    }
  })()

  slot.promise = promise
  return promise
}

function targetRasterOpacity() {
  return Math.max(0, Math.min(100, props.opacity)) / 100
}

function cancelRasterSwap() {
  rasterSwapToken++
  if (rasterSwapAnimation !== undefined) {
    cancelAnimationFrame(rasterSwapAnimation)
    rasterSwapAnimation = undefined
  }

  for (const slot of rasterSlots) {
    if (!slot.layer) continue
    if (slot === activeSlot) {
      slot.layer.setVisible(true)
      slot.layer.setOpacity(1)
      slot.layer.setZIndex(20)
    } else if (!slot.loading) {
      slot.layer.setOpacity(PRELOAD_OPACITY)
      slot.layer.setZIndex(19)
      slot.layer.setVisible(false)
    }
  }
  map?.render()
}

function finishFrameSwitch(slot: RasterSlot, frameIndex: number) {
  const prev = activeSlot

  if (prev?.layer && prev !== slot) {
    prev.layer.setOpacity(PRELOAD_OPACITY)
    prev.layer.setZIndex(19)
    prev.layer.setVisible(false)
  }

  if (slot.layer) {
    slot.layer.setVisible(true)
    slot.layer.setOpacity(1)
    slot.layer.setZIndex(20)
  }

  activeSlot = slot
  displayedFrameIndex.value = frameIndex
  setLoadingState(false)
  rasterError.value = ''
  emit('frameReady', frameIndex)

  scheduleNextPreload(frameIndex)
}

function crossfadeTo(slot: RasterSlot, frameIndex: number) {
  return new Promise<void>((resolve) => {
    if (!slot.layer || disposed) {
      resolve()
      return
    }

    cancelRasterSwap()

    const prev = activeSlot
    const nextLayer = slot.layer
    const prevLayer = prev?.layer

    // Instant crisp swap during playback so frames lock cleanly to playback cadence
    if (
      isPlaybackLike() ||
      isRapidPlayback() ||
      !prev ||
      prev === slot ||
      !prevLayer ||
      FRAME_FADE_MS <= 0
    ) {
      finishFrameSwitch(slot, frameIndex)
      map?.render()
      resolve()
      return
    }

    prevLayer.setVisible(true)
    prevLayer.setZIndex(20)
    prevLayer.setOpacity(1)
    nextLayer.setVisible(true)
    nextLayer.setZIndex(21)
    nextLayer.setOpacity(PRELOAD_OPACITY)

    const token = ++rasterSwapToken
    const startedAt = nowMs()

    const step = (now: number) => {
      if (disposed || token !== rasterSwapToken) {
        resolve()
        return
      }
      const progress = Math.min(1, (now - startedAt) / FRAME_FADE_MS)
      const eased = 1 - Math.pow(1 - progress, 3)
      const nextOp = eased
      const prevOp =
        nextOp >= 0.999999
          ? 0
          : Math.max(0, (1 - nextOp) / Math.max(1 - nextOp, 1e-6))

      nextLayer.setOpacity(Math.max(PRELOAD_OPACITY, nextOp))
      prevLayer.setOpacity(Math.max(PRELOAD_OPACITY, prevOp))
      map?.render()

      if (progress < 1) {
        rasterSwapAnimation = requestAnimationFrame(step)
        return
      }

      rasterSwapAnimation = undefined
      finishFrameSwitch(slot, frameIndex)
      resolve()
    }

    rasterSwapAnimation = requestAnimationFrame(step)
  })
}

function shouldCommitLoadedFrame(frameIndex: number) {
  const desired = clampFrameIndex(desiredFrameIndex)
  if (frameIndex === desired) return true
  if (!isPlaybackLike()) return false
  return Math.abs(desired - frameIndex) <= 2
}

async function renderFrame(frameIndex: number, force = false) {
  const manifest = props.manifest
  const frame = manifest?.frames[frameIndex]
  if (!map || disposed) return false

  if (!manifest || !frame) {
    setLoadingState(false)
    return false
  }

  rasterError.value = ''

  if (!force && activeSlot?.key === frame.cogUrl && activeSlot.ready) {
    syncSlotStyle(activeSlot)
    activeSlot.layer?.setVisible(true)
    activeSlot.layer?.setOpacity(1)
    displayedFrameIndex.value = frameIndex
    setLoadingState(false)
    emit('frameReady', frameIndex)
    scheduleNextPreload(frameIndex)
    return true
  }

  const alreadyPrepared = !force ? slotForKey(frame.cogUrl) : undefined
  if (alreadyPrepared) {
    // Only update shader if style actually changed since preloading
    syncSlotStyle(alreadyPrepared)
    await crossfadeTo(alreadyPrepared, frameIndex)
    return true
  }

  const targetSlot = inactiveSlot()
  const ok = await prepareSlot(targetSlot, frameIndex, true)

  if (!ok || disposed) {
    setLoadingState(false)
    return false
  }

  if (!shouldCommitLoadedFrame(frameIndex)) {
    if (targetSlot !== activeSlot && targetSlot.layer) {
      targetSlot.layer.setOpacity(PRELOAD_OPACITY)
      targetSlot.layer.setZIndex(19)
      targetSlot.layer.setVisible(false)
    }
    setLoadingState(false)
    return false
  }

  await crossfadeTo(targetSlot, frameIndex)
  return true
}

async function drainFrameQueue(exact = false) {
  if (framePumpRunning || disposed) return
  framePumpRunning = true

  try {
    let forceNext = framePumpForce
    framePumpForce = false
    let iterations = 0

    while (!disposed && iterations++ < 6) {
      const targetIndex = clampFrameIndex(desiredFrameIndex)

      if (
        !forceNext &&
        activeSlot?.ready &&
        activeSlot.frameIndex === targetIndex &&
        activeSlot.layer
      ) {
        activeSlot.layer.setVisible(true)
        displayedFrameIndex.value = targetIndex
        scheduleNextPreload(targetIndex)
        break
      }

      await renderFrame(targetIndex, forceNext)
      forceNext = false

      const nextTarget = clampFrameIndex(desiredFrameIndex)
      if (activeSlot?.frameIndex === nextTarget) break
    }
  } finally {
    framePumpRunning = false
    const nextTarget = clampFrameIndex(desiredFrameIndex)
    if (
      !disposed &&
      props.manifest?.frames.length &&
      activeSlot?.frameIndex !== nextTarget &&
      !exact
    ) {
      window.setTimeout(() => {
        if (!disposed) void drainFrameQueue(false)
      }, 0)
    }
  }
}

function requestFrame(force = false, exact = false) {
  if (!props.manifest?.frames.length) return
  desiredFrameIndex = clampFrameIndex(props.yearIndex)
  if (force) framePumpForce = true

  if (frameDebounceTimer) clearTimeout(frameDebounceTimer)
  ++aheadGeneration
  if (preloadTimer) {
    clearTimeout(preloadTimer)
    preloadTimer = undefined
  }

  const delay = force || isPlaybackLike() || isRapidPlayback()
    ? RAPID_FRAME_DEBOUNCE_MS
    : FRAME_DEBOUNCE_MS

  if (delay <= 0) {
    void drainFrameQueue(exact)
    return
  }

  frameDebounceTimer = setTimeout(() => {
    frameDebounceTimer = undefined
    void drainFrameQueue(exact)
  }, delay)
}

function nextPreloadIndex(frameIndex: number, offset = 1) {
  const frames = props.manifest?.frames || []
  if (!frames.length) return -1
  const dir = isPlaybackLike() ? playbackDirection : 1
  const next = (frameIndex + dir * offset + frames.length) % frames.length
  return next === frameIndex ? -1 : next
}

async function preloadAheadWindow(frameIndex: number, generation: number) {
  const manifest = props.manifest
  if (!manifest || disposed || mapMoving) return
  if (generation !== aheadGeneration) return

  const nextIdx = nextPreloadIndex(frameIndex, 1)
  if (nextIdx < 0) return

  const nextFrame = manifest.frames[nextIdx]
  if (!nextFrame || activeSlot?.key === nextFrame.cogUrl) return

  try {
    // Always pre-render the immediate next frame into the inactive GPU slot
    const prepared = slotForKey(nextFrame.cogUrl)
    if (!prepared) {
      const slot = inactiveSlot()
      const ok = await prepareSlot(slot, nextIdx, false)
      if (
        ok &&
        generation === aheadGeneration &&
        slot !== activeSlot &&
        slot.layer
      ) {
        slot.layer.setOpacity(PRELOAD_OPACITY)
        slot.layer.setZIndex(19)
        slot.layer.setVisible(false)
      }
    }
    // Warm the +2 frame's GeoTIFF header in background
    if (PRELOAD_AHEAD >= 2 && generation === aheadGeneration && !disposed) {
      const secondIdx = nextPreloadIndex(frameIndex, 2)
      if (secondIdx >= 0 && secondIdx !== nextIdx) {
        const secondFrame = manifest.frames[secondIdx]
        if (secondFrame) {
          void ensureSourceEntry(secondIdx).catch(() => {})
        }
      }
    }
  } catch {
    // Non-fatal background preload miss
  }
  enforceSourceCacheLimit()
}

function scheduleNextPreload(frameIndex: number) {
  if (preloadTimer) clearTimeout(preloadTimer)
  const generation = ++aheadGeneration

  const delay = isRapidPlayback()
    ? RAPID_PRELOAD_DELAY_MS
    : isPlaybackLike()
      ? PLAYBACK_PRELOAD_DELAY_MS
      : STATIC_METADATA_PRELOAD_DELAY_MS

  preloadTimer = setTimeout(() => {
    preloadTimer = undefined
    void preloadAheadWindow(frameIndex, generation)
  }, delay)
}

/**
 * Gently warms up the small COG IFD headers (~8 KB each) around the active year
 * during idle time so scrubbing or looping never pauses to parse TIFF metadata.
 */
function scheduleBackgroundHeaderWarmup() {
  if (warmupTimer) clearTimeout(warmupTimer)
  const manifest = props.manifest
  if (!manifest?.frames.length || disposed) return

  const gen = ++warmupGeneration
  const total = manifest.frames.length
  const anchor = clampFrameIndex(props.yearIndex)
  // Build a bounded priority order: forward window around active year + endpoints
  const warmupLimit = Math.min(total, 12, Math.max(4, SOURCE_CACHE_SIZE - 4))
  const order: number[] = []
  const seen = new Set<number>([anchor])
  const pushIdx = (i: number) => {
    const idx = ((i % total) + total) % total
    if (!seen.has(idx) && order.length < warmupLimit) {
      seen.add(idx)
      order.push(idx)
    }
  }
  for (let offset = 1; offset <= 8; offset++) pushIdx(anchor + offset)
  for (let offset = 1; offset <= 2; offset++) pushIdx(anchor - offset)
  pushIdx(0)
  pushIdx(total - 1)

  let cursor = 0

  const stepWarmup = async () => {
    if (disposed || gen !== warmupGeneration) return
    const frames = props.manifest?.frames || []
    if (cursor >= order.length) return

    if (mapMoving || isRapidPlayback()) {
      warmupTimer = setTimeout(() => void stepWarmup(), 350)
      return
    }

    const idx = order[cursor++]
    const frame = frames[idx]
    if (frame && !sourceCache.has(frame.cogUrl)) {
      try {
        await ensureSourceEntry(idx)
      } catch {
        // Ignore non-fatal warmup miss
      }
    }

    if (!disposed && gen === warmupGeneration && cursor < order.length) {
      warmupTimer = setTimeout(() => void stepWarmup(), 140)
    }
  }

  warmupTimer = setTimeout(() => void stepWarmup(), 650)
}

// ---------------- Vector Overlays & Scale-Aware Labels ----------------
const geoJsonFormat = new GeoJSON()

async function loadInitialOutlines() {
  const url = props.manifest?.initialOutlinesUrl || '/data/vectors/glacier_outlines_2000.geojson'
  if (outlinesLoadedUrl === url && !initialBoundarySource.isEmpty()) return

  try {
    const json = await loadInitialOutlinesGeoJson(url)
    if (disposed) return
    const features = geoJsonFormat.readFeatures(json, {
      dataProjection: 'EPSG:4326',
      featureProjection: 'EPSG:3857',
    }) as Feature<Geometry>[]

    initialBoundarySource.clear()
    boundaryByRgiId.clear()
    for (const feat of features) {
      const id = String(feat.get('rgiId') ?? '')
      if (id) {
        const list = boundaryByRgiId.get(id)
        if (list) list.push(feat)
        else boundaryByRgiId.set(id, [feat])
      }
    }
    initialBoundarySource.addFeatures(features)
    outlinesLoadedUrl = url
    refreshSelectedHighlight()
    if (!initialFitDone) fitBasinExtent(false)
  } catch (err) {
    console.warn('[GlacierMap] 2000 年初始边界矢量加载失败', err)
  }
}

function rebuildGlacierLabels() {
  glacierLabelSource.clear()
  const glaciers = props.summary?.glaciers || []
  if (!glaciers.length) return

  // Assign areaRank (0 = largest glacier) so macro zoom caps label clutter at 2,000+ glaciers
  const sortedByArea = [...glaciers].sort((a, b) => b.areaInitKm2 - a.areaInitKm2)
  const rankMap = new Map<string, number>()
  sortedByArea.forEach((g, idx) => rankMap.set(g.rgiId, idx))

  const features = glaciers.map((g) => {
    const feat = new Feature({
      geometry: new Point(fromLonLat([g.centerLon, g.centerLat])),
    })
    feat.setId(g.rgiId)
    feat.set('rgiId', g.rgiId)
    feat.set('displayName', g.displayName || g.rgiId)
    feat.set('areaRank', rankMap.get(g.rgiId) ?? 0)
    return feat
  })

  glacierLabelSource.addFeatures(features)
  glacierLabelsLayer.changed()
}

function refreshSelectedHighlight() {
  selectedHighlightSource.clear()
  const targetId = props.selectedRgiId
  if (!targetId) {
    glacierLabelsLayer.changed()
    syncAnchorScreenPosition()
    return
  }

  // Highlight selected glacier's 2000 boundary via O(1) index (encloses both active ice and retreated zone)
  const initialMatches = boundaryByRgiId.get(targetId) ?? []

  for (const feat of initialMatches) {
    const geom = feat.getGeometry()
    if (!geom) continue
    selectedHighlightSource.addFeature(
      new Feature({ geometry: geom.clone() }),
    )
  }

  // Add golden anchor dot at probed pixel or glacier centroid
  const anchorCoord = getAnchorCoord3857()
  if (anchorCoord) {
    selectedHighlightSource.addFeature(
      new Feature({ geometry: new Point(anchorCoord) }),
    )
  }

  glacierLabelsLayer.changed()
  syncAnchorScreenPosition()
}

const REMOTE_BASEMAP_SPECS: Record<
  Exclude<BasemapStyleId, 'offline'>,
  { url: string; maxZoom: number; attributions: string }
> = {
  lightGray: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
    maxZoom: 16,
    attributions: 'Tiles © Esri',
  },
  terrain: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Terrain_Base/MapServer/tile/{z}/{y}/{x}',
    maxZoom: 13,
    attributions: 'Tiles © Esri',
  },
  darkGray: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
    maxZoom: 16,
    attributions: 'Tiles © Esri',
  },
  satellite: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    maxZoom: 19,
    attributions: 'Tiles © Esri',
  },
}

function ensureRemoteBasemapLayer(
  id: Exclude<BasemapStyleId, 'offline'>,
): TileLayer<XYZ> {
  const existing = basemapLayers.get(id)
  if (existing) return existing

  const spec = REMOTE_BASEMAP_SPECS[id]
  const layer = new TileLayer({
    source: new XYZ({
      url: spec.url,
      attributions: spec.attributions,
      crossOrigin: 'anonymous',
      maxZoom: spec.maxZoom,
      wrapX: true,
      tileLoadFunction: safeRemoteTileLoadFunction,
    }),
    visible: false,
    preload: 0,
    zIndex: 0,
  })
  basemapLayers.set(id, layer)
  map?.addLayer(layer)
  return layer
}

function applyBasemapSelection() {
  const active = props.basemap
  // Abort stale in-flight tiles from a previous remote basemap immediately
  abortPendingRemoteTiles()

  for (const [id, layer] of basemapLayers.entries()) {
    layer.setVisible(id === active)
  }

  if (active === 'offline') {
    offlineGraticuleLayer?.setVisible(true)
  } else {
    offlineGraticuleLayer?.setVisible(false)
    const activeLayer = ensureRemoteBasemapLayer(active)
    activeLayer.setVisible(true)
  }

  // Refresh adaptive light/dark vector overlay styles
  initialBoundaryLayer.changed()
  selectedHighlightLayer.changed()
  glacierLabelsLayer.changed()
  map?.render()
}

function applyLayerVisibility() {
  initialBoundaryLayer.setVisible(props.layers.initialBoundary)
  glacierLabelsLayer.setVisible(props.layers.labels)

  applyCogStyles()
  map?.render()
}

// ---------------- Elevation COG Pixel Lookup ----------------
async function sampleInitialElevation(
  coord3857: [number, number],
): Promise<number | null> {
  const url = props.manifest?.elevationCogUrl
  if (!url) return null

  try {
    if (!elevationImagePromise) {
      elevationImagePromise = geotiffFromUrl(url, {
        allowFullFile: false,
        blockSize: 256 * 1024,
        maxRanges: 1,
        cacheSize: 4,
      })
        .then((tiff) => tiff.getImage(0))
        .catch((err) => {
          console.warn('[GlacierMap] 静态高程 COG 打开失败', err)
          elevationImagePromise = null
          return null
        })
    }

    const image = await elevationImagePromise
    if (!image) return null

    const [originX, originY] = image.getOrigin()
    const [resX, resY] = image.getResolution()
    const width = image.getWidth()
    const height = image.getHeight()

    const px = Math.floor((coord3857[0] - originX) / resX)
    const py = Math.floor((coord3857[1] - originY) / resY)
    if (px < 0 || px >= width || py < 0 || py >= height) return null

    const raster = await image.readRasters({
      window: [px, py, px + 1, py + 1],
      samples: [0],
    })
    const band0 = raster[0] as ArrayLike<number> | undefined
    const val = band0 ? Number(band0[0]) : NaN
    const nodata = props.manifest?.nodata ?? -32768
    if (!Number.isFinite(val) || val === nodata || val <= -30000) return null
    return val
  } catch {
    return null
  }
}

// ---------------- Navigation & View Control ----------------
function zoomBy(delta: number) {
  const view = map?.getView()
  if (!view) return
  view.animate({
    zoom: (view.getZoom() ?? 10) + delta,
    duration: 200,
  })
}

function fitBasinExtent(animate = true) {
  if (!map) return
  const size = map.getSize()
  if (!size || size[0] <= 0 || size[1] <= 0) {
    pendingInitialFit = true
    return
  }

  let extent: number[] | null = null
  if (props.manifest?.basinExtent3857?.length === 4) {
    extent = [...props.manifest.basinExtent3857]
  } else if (props.manifest?.basinExtent4326?.length === 4) {
    extent = transformExtent(
      props.manifest.basinExtent4326,
      'EPSG:4326',
      'EPSG:3857',
    )
  } else if (!initialBoundarySource.isEmpty()) {
    extent = initialBoundarySource.getExtent()
  }

  if (!extent || !extent.every(Number.isFinite)) return

  pendingInitialFit = false
  initialFitDone = true

  map.getView().fit(extent, {
    padding: getSafeFitPadding(),
    duration: animate ? 380 : 0,
    maxZoom: 13.5,
  })
}

function flyToGlacierById(rgiId: string | null) {
  if (!map) return
  if (!rgiId) {
    fitBasinExtent(true)
    return
  }

  const idx = glacierIndexLookup.value.get(rgiId)
  const glacier = idx !== undefined ? (props.summary?.glaciers[idx] ?? null) : null
  if (!glacier) return

  const extent =
    glacier.bbox3857?.length === 4
      ? glacier.bbox3857
      : transformExtent(glacier.bbox4326, 'EPSG:4326', 'EPSG:3857')

  calloutDismissed.value = false

  map.getView().fit(extent, {
    padding: getSafeFitPadding(),
    duration: 420,
    maxZoom: 13.6,
  })
  syncAnchorScreenPosition()
}

function dismissSelection() {
  ++pixelProbeSeq
  calloutDismissed.value = true
  activeProbe.value = null
  anchorScreen.value = null
  emit('pixelProbe', null)
  emit('selectGlacier', null)
}

function findGlacierAtCoordinate(coord3857: [number, number]): string | null {
  const hits = initialBoundarySource.getFeaturesAtCoordinate(coord3857)
  if (hits.length > 0) {
    const id = hits[0].get('rgiId')
    if (typeof id === 'string' && id) return id
  }
  return null
}

// ---------------- Map Initialization ----------------
onMounted(() => {
  if (mapTarget.value) {
    hostWidth.value = mapTarget.value.clientWidth || 1440
    hostHeight.value = mapTarget.value.clientHeight || 838
  }

  offlineGraticuleLayer = new Graticule({
    strokeStyle: new Stroke({
      color: 'rgba(100, 128, 160, 0.24)',
      width: 1,
      lineDash: [3, 3],
    }),
    showLabels: true,
    wrapX: false,
    visible: props.basemap === 'offline',
    zIndex: 1,
    lonLabelStyle: new Text({
      font: '600 11px "Times New Roman", "SimHei", sans-serif',
      fill: new Fill({ color: 'rgba(51, 80, 114, 0.78)' }),
      stroke: new Stroke({ color: 'rgba(239, 244, 249, 0.92)', width: 2.5 }),
    }),
    latLabelStyle: new Text({
      font: '600 11px "Times New Roman", "SimHei", sans-serif',
      fill: new Fill({ color: 'rgba(51, 80, 114, 0.78)' }),
      stroke: new Stroke({ color: 'rgba(239, 244, 249, 0.92)', width: 2.5 }),
    }),
  })

  map = new OLMap({
    target: mapTarget.value!,
    // High tile queue concurrency ensures local COG tiles are never starved by slow remote basemaps
    maxTilesLoading: 96,
    layers: [
      offlineGraticuleLayer,
      initialBoundaryLayer,
      selectedHighlightLayer,
      glacierLabelsLayer,
    ],
    view: new View({
      center: fromLonLat([94.22, 30.19]),
      zoom: 10,
      minZoom: 4,
      maxZoom: 18,
      enableRotation: false,
    }),
    controls: defaultControls({
      zoom: false,
      rotate: false,
      attribution: true,
    }),
    interactions: defaultInteractions({
      altShiftDragRotate: false,
      pinchRotate: false,
    }),
  })

  applyBasemapSelection()

  // Single-click: hit glacier label / glacier polygon / live COG pixel probe
  map.on('singleclick', async (event) => {
    emit('pausePlayback')

    const coord = event.coordinate as [number, number]
    const [lon, lat] = toLonLat(coord)
    const pixel = event.pixel as [number, number]

    // 1. Check glacier label hit first
    let hitRgiId: string | null = null
    try {
      const labelFeat = map?.forEachFeatureAtPixel(
        pixel,
        (f) => f,
        {
          layerFilter: (l) => l === glacierLabelsLayer,
          hitTolerance: 10,
        },
      )
      if (labelFeat) {
        hitRgiId = String(labelFeat.get('rgiId') ?? '') || null
      }
    } catch {
      hitRgiId = null
    }

    // 2. Fallback to glacier polygon containment (works even if outline layer is toggled off)
    if (!hitRgiId) {
      hitRgiId = findGlacierAtCoordinate(coord)
    }

    // 3. Probe live 3-band COG data at clicked pixel (Band 1 = thickness, Band 2 = ΔH)
    let thicknessM: number | null = null
    let deltaHM: number | null = null
    let hasValidRaster = false

    try {
      const raw = activeSlot?.layer?.getData(pixel)
      if (raw && !(raw instanceof DataView) && raw.length >= 4 && Number(raw[3]) > 0.5) {
        const b1 = Number(raw[0])
        const b2 = Number(raw[1])
        if (
          Number.isFinite(b1) &&
          Number.isFinite(b2) &&
          b1 > -30000 &&
          b2 > -30000
        ) {
          thicknessM = Number((Math.max(0, b1) * 0.1).toFixed(2))
          deltaHM = Number((b2 * 0.1).toFixed(2))
          hasValidRaster = true
        }
      }
    } catch {
      // Ignore WebGL read errors outside tile bounds
    }

    if (!hitRgiId && !hasValidRaster) {
      dismissSelection()
      return
    }

    calloutDismissed.value = false
    anchorScreen.value = { x: pixel[0], y: pixel[1] }

    const hitIdx = hitRgiId ? glacierIndexLookup.value.get(hitRgiId) : undefined
    const glacierItem =
      hitIdx !== undefined ? (props.summary?.glaciers[hitIdx] ?? null) : null

    // Immediately show callout with fast fallback elevation, then refine from elevation COG
    const probeSeq = ++pixelProbeSeq
    const initialProbe: PixelProbeInfo = {
      lon,
      lat,
      rgiId: hitRgiId,
      elevationM: glacierItem?.elevMeanM ?? null,
      thicknessM,
      deltaHM,
      year: activeYear.value,
      screenX: pixel[0],
      screenY: pixel[1],
    }

    activeProbe.value = initialProbe
    emit('pixelProbe', initialProbe)
    if (hitRgiId !== props.selectedRgiId) {
      emit('selectGlacier', hitRgiId)
    } else {
      refreshSelectedHighlight()
    }

    if (hasValidRaster) {
      const initElev = await sampleInitialElevation(coord)
      if (disposed || probeSeq !== pixelProbeSeq) return
      if (initElev !== null) {
        const refined: PixelProbeInfo = {
          ...initialProbe,
          elevationM: Math.round(initElev + (deltaHM ?? 0)),
        }
        activeProbe.value = refined
        emit('pixelProbe', refined)
      }
    }
  })

  // Hover pointer cursor over glaciers & labels
  map.on('pointermove', (event) => {
    if (!mapTarget.value || event.dragging) return
    const coord = event.coordinate as [number, number]
    let overGlacier = findGlacierAtCoordinate(coord) !== null
    if (!overGlacier && props.layers.labels) {
      try {
        overGlacier = !!map?.hasFeatureAtPixel(event.pixel, {
          layerFilter: (l) => l === glacierLabelsLayer,
          hitTolerance: 8,
        })
      } catch {
        overGlacier = false
      }
    }
    mapTarget.value.style.cursor = overGlacier ? 'pointer' : ''
  })

  // Keep callout & SVG leader smoothly tethered during pan, zoom & fly-to animations
  map.on('postrender', () => {
    if (calloutVisible.value) {
      syncAnchorScreenPosition()
    }
  })

  map.on('movestart', () => {
    mapMoving = true
    ++aheadGeneration
    if (preloadTimer) {
      clearTimeout(preloadTimer)
      preloadTimer = undefined
    }
    for (const slot of rasterSlots) {
      if (slot !== activeSlot && slot.loading && slot.loadMode === 'preload') {
        cancelSlotLoad(slot)
        slot.layer?.setVisible(false)
      }
    }
  })

  map.on('moveend', () => {
    mapMoving = false
    updateScaleBar()
    syncAnchorScreenPosition()
    if (activeSlot?.frameIndex !== undefined) {
      scheduleNextPreload(activeSlot.frameIndex)
    }
  })

  currentZoom.value = map.getView().getZoom() ?? 10
  lastZoomLodLevel = getZoomLod(currentZoom.value).levelIndex
  resolutionListenerKey = map.getView().on('change:resolution', () => {
    scheduleZoomLodUpdate()
    updateScaleBar()
  })

  resizeObserver = new ResizeObserver(() => {
    if (
      !mapTarget.value ||
      mapTarget.value.clientWidth <= 0 ||
      mapTarget.value.clientHeight <= 0
    ) {
      return
    }
    hostWidth.value = mapTarget.value.clientWidth
    hostHeight.value = mapTarget.value.clientHeight
    map?.updateSize()
    updateScaleBar()
    syncAnchorScreenPosition()
    if (pendingInitialFit) fitBasinExtent(false)
  })
  resizeObserver.observe(mapTarget.value!)

  applyLayerVisibility()
  rebuildGlacierLabels()
  updateScaleBar()
  emit('rangeComputed', effectiveRenderRange.value)

  if (props.manifest) {
    fitBasinExtent(false)
    void loadInitialOutlines()
    desiredFrameIndex = clampFrameIndex(props.yearIndex)
    lastObservedFrameIndex = desiredFrameIndex
    lastObservedFrameAt = nowMs()
    requestFrame(true, true)
    scheduleBackgroundHeaderWarmup()
  }
})

// ---------------- Reactive Watchers ----------------
watch(
  () => props.manifest,
  (nextManifest) => {
    if (!nextManifest || !map) return
    elevationImagePromise = null
    fitBasinExtent(false)
    void loadInitialOutlines()
    desiredFrameIndex = clampFrameIndex(props.yearIndex)
    displayedFrameIndex.value = desiredFrameIndex
    lastObservedFrameIndex = desiredFrameIndex
    lastObservedFrameAt = nowMs()
    requestFrame(true, true)
    scheduleBackgroundHeaderWarmup()
  },
)

watch(
  () => props.summary,
  () => {
    rebuildGlacierLabels()
    initialBoundaryLayer.changed()
    refreshSelectedHighlight()
  },
)

watch(
  () => props.yearIndex,
  (nextIndex) => {
    observeFrameChange(nextIndex)
    desiredFrameIndex = clampFrameIndex(nextIndex)
    requestFrame(false, false)
  },
)

watch(
  () => props.basemap,
  () => {
    applyBasemapSelection()
  },
)

watch(
  () => props.metric,
  () => {
    applyCogStyles()
  },
)

watch(
  () => [props.paletteId, props.reversePalette],
  () => {
    applyCogStyles()
  },
)

watch(
  () => [props.stretchMode, props.manualMin, props.manualMax],
  () => {
    applyCogStyles()
  },
)

watch(
  effectiveRenderRange,
  (nextRange) => {
    emit('rangeComputed', nextRange)
  },
  { deep: true },
)

watch(
  () => [props.layers, props.opacity],
  () => {
    applyLayerVisibility()
  },
  { deep: true },
)

watch(
  () => props.selectedRgiId,
  (nextId) => {
    if (!nextId) {
      ++pixelProbeSeq
      activeProbe.value = null
      anchorScreen.value = null
      calloutDismissed.value = true
    } else {
      calloutDismissed.value = false
      if (activeProbe.value && activeProbe.value.rgiId !== nextId) {
        ++pixelProbeSeq
        activeProbe.value = null
      }
    }
    refreshSelectedHighlight()
  },
)

watch(
  () => props.flyToRequest?.nonce,
  () => {
    if (!props.flyToRequest) return
    flyToGlacierById(props.flyToRequest.rgiId)
  },
)

onBeforeUnmount(() => {
  disposed = true
  ++rasterSwapToken
  ++aheadGeneration
  ++warmupGeneration
  ++pixelProbeSeq

  if (frameDebounceTimer) clearTimeout(frameDebounceTimer)
  if (preloadTimer) clearTimeout(preloadTimer)
  if (playbackIdleTimer) clearTimeout(playbackIdleTimer)
  if (zoomLodTimer) clearTimeout(zoomLodTimer)
  if (loadingPillTimer) clearTimeout(loadingPillTimer)
  if (warmupTimer) clearTimeout(warmupTimer)
  if (rasterSwapAnimation !== undefined) {
    cancelAnimationFrame(rasterSwapAnimation)
  }
  if (resolutionListenerKey) unByKey(resolutionListenerKey)

  abortPendingRemoteTiles()
  resizeObserver?.disconnect()

  for (const slot of rasterSlots) {
    slot.abort?.abort()
    slot.loadId++
  }

  const layersToDispose = rasterSlots.map((slot) => slot.layer)
  const uniqueSources = new Set<GeoTIFF>()
  const uniqueEntries = new Set<SourceCacheEntry>()

  for (const slot of rasterSlots) {
    if (slot.source) uniqueSources.add(slot.source)
    if (slot.sourceEntry) uniqueEntries.add(slot.sourceEntry)
  }
  for (const entry of sourceCache.values()) {
    uniqueSources.add(entry.source)
    uniqueEntries.add(entry)
  }

  map?.setTarget(undefined)
  map?.dispose()
  map = undefined
  basemapLayers.clear()
  offlineGraticuleLayer = undefined

  for (const layer of layersToDispose) {
    try {
      layer?.dispose()
    } catch {
      // ignore
    }
  }
  for (const entry of uniqueEntries) {
    try {
      entry.abort.abort()
    } catch {
      // ignore
    }
  }
  for (const src of uniqueSources) {
    try {
      src.dispose()
    } catch {
      // ignore
    }
  }
  sourceCache.clear()
})
</script>

<style scoped>
.glacier-map-host {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  font-family: var(--font-base);
  /* Clean alpine paper-light canvas for light/offline basemaps */
  background: #eff4f9;
}

.glacier-map-host.is-dark-basemap {
  background: #182230;
}

.glacier-map-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

/* Floating vertical map toolbar animated cleanly in lockstep with rightOpen */
.map-toolbar {
  position: absolute;
  top: 12px;
  right: 382px;
  z-index: 25;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: auto;
  transition: right var(--panel-duration, 0.36s) var(--panel-ease, cubic-bezier(0.22, 1, 0.36, 1));
}

.map-toolbar.is-right-closed {
  right: 16px;
}

.toolbar-group {
  display: flex;
  flex-direction: column;
  background: var(--glass-bg-strong);
  border: 1px solid var(--glass-border);
  border-radius: 0;
  box-shadow: 0 6px 18px rgba(16, 50, 88, 0.16);
  backdrop-filter: blur(10px);
  overflow: hidden;
}

.toolbar-btn {
  width: 34px;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--navy-900);
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}

.toolbar-btn:hover {
  background: rgba(45, 127, 211, 0.12);
  color: var(--ice-blue);
}

.compass-btn {
  flex-direction: column;
  gap: 1px;
  height: 44px;
  background: var(--glass-bg-strong);
  border: 1px solid var(--glass-border);
  border-radius: 0;
  box-shadow: 0 6px 18px rgba(16, 50, 88, 0.16);
  backdrop-filter: blur(10px);
}

.compass-n {
  font-family: var(--font-base);
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
  color: var(--navy-900);
  letter-spacing: 0.02em;
}

.toolbar-sep {
  height: 1px;
  margin: 0 5px;
  background: var(--divider);
}

/* Loading & Error floating indicators */
.map-loading-pill {
  position: absolute;
  top: 12px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 24;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 13px;
  border-radius: 0;
  background: var(--glass-bg-strong);
  border: 1px solid var(--glass-border);
  box-shadow: 0 4px 14px rgba(16, 50, 88, 0.14);
  font-size: 12px;
  font-weight: 500;
  color: var(--navy-800);
  pointer-events: none;
}

.loading-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ice-blue);
  animation: pulse-dot 1s ease-in-out infinite;
}

@keyframes pulse-dot {
  0%, 100% {
    opacity: 0.35;
    transform: scale(0.85);
  }
  50% {
    opacity: 1;
    transform: scale(1.12);
  }
}

.map-error-pill {
  position: absolute;
  top: 48px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 26;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 6px 12px;
  border-radius: 0;
  background: rgba(254, 242, 242, 0.96);
  border: 1px solid rgba(220, 38, 38, 0.35);
  box-shadow: 0 6px 18px rgba(127, 29, 29, 0.16);
  color: #991b1b;
  font-size: 12px;
}

.map-error-pill button {
  padding: 2px 9px;
  border: 1px solid rgba(185, 28, 28, 0.35);
  border-radius: 0;
  background: #ffffff;
  color: #991b1b;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

/* SVG Leader Pointer overlay */
.callout-leader-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: 29;
  pointer-events: none;
  overflow: visible;
}

/* Rectangular Unit Info Callout Card */
.unit-callout {
  position: absolute;
  z-index: 30;
  width: 272px;
  background: rgba(248, 251, 255, 0.95);
  border: 1px solid rgba(173, 200, 228, 0.92);
  border-radius: 0;
  box-shadow:
    0 12px 30px rgba(16, 50, 88, 0.22),
    0 2px 6px rgba(16, 50, 88, 0.1);
  overflow: hidden;
  pointer-events: auto;
  font-family: var(--font-base);
}

.unit-callout-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 11px 7px;
  background: linear-gradient(180deg, rgba(230, 241, 253, 0.88), rgba(243, 248, 254, 0.75));
  border-bottom: 1px solid var(--divider);
}

.unit-callout-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 700;
  color: var(--navy-900);
}

.unit-callout-close {
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 17px;
  line-height: 1;
  cursor: pointer;
}

.unit-callout-close:hover {
  background: rgba(16, 50, 88, 0.08);
  color: var(--navy-900);
}

.unit-callout-body {
  padding: 9px 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.callout-row {
  display: grid;
  grid-template-columns: 78px 1fr;
  align-items: baseline;
  gap: 6px;
  font-size: 12px;
  line-height: 1.45;
}

.callout-key {
  color: var(--text-secondary);
  white-space: nowrap;
}

.callout-key sub {
  font-size: 0.76em;
}

.callout-val {
  color: var(--text-primary);
  font-weight: 500;
}

.callout-id {
  color: var(--navy-900);
  font-weight: 700;
}

.val-thickness {
  color: #134e9b;
  font-weight: 700;
}

.val-negative {
  color: #1657b8;
  font-weight: 600;
}

.val-positive {
  color: var(--positive-green);
  font-weight: 600;
}

.val-depletion {
  color: #c2410c;
  font-weight: 700;
}

.pixel-probe-strip {
  margin-top: 6px;
  padding-top: 7px;
  border-top: 1px dashed var(--divider);
}

.pixel-probe-caption {
  font-size: 10.5px;
  font-weight: 600;
  color: var(--navy-700);
  margin-bottom: 5px;
}

.pixel-probe-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}

.pixel-metric {
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 5px 6px;
  border-radius: 0;
  background: rgba(232, 243, 254, 0.74);
  border: 1px solid rgba(185, 208, 232, 0.58);
  text-align: center;
}

.pixel-label {
  font-size: 10.5px;
  color: var(--text-muted);
}

.pixel-label sub {
  font-size: 0.76em;
}

.pixel-metric strong {
  font-size: 12px;
  font-weight: 700;
  color: var(--navy-900);
}

.fade-fast-enter-active,
.fade-fast-leave-active {
  transition: opacity 0.16s ease;
}

.fade-fast-enter-from,
.fade-fast-leave-to {
  opacity: 0;
}

.popup-pop-enter-active,
.popup-pop-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.popup-pop-enter-from,
.popup-pop-leave-to {
  opacity: 0;
  transform: translateY(4px) scale(0.98);
}

@media (max-width: 1050px) {
  .map-toolbar,
  .map-toolbar.is-right-closed {
    right: 14px;
  }
}
</style>
