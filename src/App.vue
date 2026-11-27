<template>
  <div class="app-viewport">
    <!-- Fixed frosted alpine top banner -->
    <TopHeader
      :title="manifest?.title"
      :subtitle="manifest?.subtitle"
    />

    <!-- Full-bleed WebGL COG & OpenLayers map stage -->
    <main
      class="map-stage"
      :class="{
        'left-collapsed': !leftOpen,
        'right-collapsed': !rightOpen,
      }"
    >
      <GlacierMap
        :manifest="manifest"
        :summary="summary"
        :year-index="yearIndex"
        :year-snapshot="yearSnapshot"
        :glacier-detail="glacierDetail"
        :basemap="basemap"
        :metric="metric"
        :palette-id="paletteId"
        :reverse-palette="reversePalette"
        :layers="layers"
        :opacity="opacity"
        :stretch-mode="stretchMode"
        :manual-min="manualMin"
        :manual-max="manualMax"
        :selected-rgi-id="selectedRgiId"
        :fly-to-request="flyToRequest"
        :left-open="leftOpen"
        :right-open="rightOpen"
        @select-glacier="onMapSelectGlacier"
        @pause-playback="stopPlayback"
        @loading="onMapLoading"
        @frame-ready="onFrameReady"
        @range-computed="onRangeComputed"
        @scale-change="onScaleChange"
        @pixel-probe="onPixelProbe"
        @error="onMapError"
      />
    </main>

    <!-- Floating Left Control Panel -->
    <div class="left-dock">
      <LeftControlPanel
        v-model:open="leftOpen"
        v-model:basemap="basemap"
        v-model:metric="metric"
        v-model:layers="layers"
        v-model:opacity="opacity"
        v-model:stretch-mode="stretchMode"
        v-model:manual-min="manualMin"
        v-model:manual-max="manualMax"
        v-model:palette-id="paletteId"
        v-model:reverse-palette="reversePalette"
        :render-range="renderRange"
        :current-year="currentYear"
        :historical-end-year="historicalEndYear"
        :scale-bar="scaleBar"
      />
    </div>

    <!-- Floating Right Analysis Panel -->
    <div class="right-dock">
      <RightAnalysisPanel
        v-model:open="rightOpen"
        :summary="summary"
        :year-snapshot="yearSnapshot"
        :selected-rgi-id="selectedRgiId"
        :glacier-detail="glacierDetail"
        :glacier-detail-loading="glacierDetailLoading"
        :year-index="yearIndex"
        @select-glacier="onListSelectGlacier"
        @select-year="onJumpToYear"
      />
    </div>

    <!-- Floating Background-Free Bottom Timeline Dock -->
    <div
      class="bottom-dock"
      :class="{
        'left-collapsed': !leftOpen,
        'right-collapsed': !rightOpen,
      }"
    >
      <div class="bottom-dock-inner">
        <TimelineBar
          :years="years"
          :model-value="yearIndex"
          :is-playing="isPlaying"
          :playback-speed="playbackSpeed"
          :is-loading="isFrameLoading"
          :historical-end-year="historicalEndYear"
          :scenario-label="scenarioLabel"
          :is-dark-basemap="isDarkBasemap"
          @update:model-value="onScrubYear"
          @toggle-play="togglePlayback"
          @step-prev="stepYear(-1)"
          @step-next="stepYear(1)"
          @update:playback-speed="onSpeedChange"
        />
      </div>
    </div>

    <!-- Initial bootstrap or runtime error toast -->
    <Transition name="fade-toast">
      <div v-if="errorMessage" class="error-toast glass-panel" role="alert">
        <span class="error-text">{{ errorMessage }}</span>
        <button
          type="button"
          class="error-dismiss"
          aria-label="关闭提示"
          @click="errorMessage = null"
        >
          ×
        </button>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import GlacierMap from './components/GlacierMap.vue'
import LeftControlPanel from './components/LeftControlPanel.vue'
import RightAnalysisPanel from './components/RightAnalysisPanel.vue'
import TimelineBar, { type PlaybackSpeed } from './components/TimelineBar.vue'
import TopHeader from './components/TopHeader.vue'
import {
  DEFAULT_BASEMAP_ID,
  DEFAULT_DELTAH_PALETTE_ID,
  DEFAULT_PALETTE_ID,
  getBasemapPreset,
  resolveMetricRange,
} from './lib/cog-style'
import {
  loadAnnualYearSnapshot,
  loadBasinSummary,
  loadGlacierDetail,
  loadManifest,
} from './lib/data-client'
import type {
  AnnualYearSnapshot,
  BasemapStyleId,
  BasinSummary,
  DisplayMetric,
  FlyToRequest,
  GlacierDetailStats,
  GlacierManifest,
  LayerToggleState,
  PaletteId,
  PixelProbeInfo,
  RenderRange,
  ScaleBarState,
  StretchMode,
} from './types/glacier'

const DEFAULT_YEARS = Array.from({ length: 20 }, (_, i) => 2000 + i)
const SPEED_INTERVAL_MS: Record<PlaybackSpeed, number> = {
  0.5: 1000,
  1: 560,
  2: 280,
  4: 150,
}

const manifest = ref<GlacierManifest | null>(null)
const summary = ref<BasinSummary | null>(null)
const yearSnapshot = ref<AnnualYearSnapshot | null>(null)
const errorMessage = ref<string | null>(null)
let yearSnapshotToken = 0

// Visualization & Layer State (default: clean light-gray basemap + 2019 remaining thickness + retreat zone)
const yearIndex = ref<number>(19)
const basemap = ref<BasemapStyleId>(DEFAULT_BASEMAP_ID)
const metric = ref<DisplayMetric>('thickness')
const paletteByMetric: Record<DisplayMetric, PaletteId> = {
  thickness: DEFAULT_PALETTE_ID,
  deltaH: DEFAULT_DELTAH_PALETTE_ID,
}
const paletteId = ref<PaletteId>(DEFAULT_PALETTE_ID)
const reversePalette = ref<boolean>(false)
const opacity = ref<number>(88)
const stretchMode = ref<StretchMode>('thinEnhanced')
const manualMin = ref<number>(0)
const manualMax = ref<number>(180)
const renderRange = ref<RenderRange>({ min: 0, max: 180 })

const layers = ref<LayerToggleState>({
  initialBoundary: true,
  currentExtent: true,
  retreatZone: true,
  labels: true,
})

const scaleBar = ref<ScaleBarState>({
  maxKm: 10,
  widthPx: 180,
  ticksKm: [0, 2.5, 5, 10],
})

// Coordinated dual-sidebar visibility
const leftOpen = ref<boolean>(true)
const rightOpen = ref<boolean>(true)

// Selection, detail stats & map fly-to state
const selectedRgiId = ref<string | null>(null)
const glacierDetail = ref<GlacierDetailStats | null>(null)
const glacierDetailLoading = ref<boolean>(false)
const flyToRequest = ref<FlyToRequest | null>(null)
const lastPixelProbe = ref<PixelProbeInfo | null>(null)
let flyNonce = 0
let detailRequestToken = 0

// Playback state
const isPlaying = ref<boolean>(false)
const playbackSpeed = ref<PlaybackSpeed>(1)
const isFrameLoading = ref<boolean>(false)
let playbackTimer: ReturnType<typeof setInterval> | null = null

const years = computed<number[]>(() => {
  if (manifest.value?.years?.length) return manifest.value.years
  if (summary.value?.years?.length) return summary.value.years
  return DEFAULT_YEARS
})

const currentYear = computed<number>(
  () => years.value[yearIndex.value] ?? years.value[years.value.length - 1] ?? 2019
)

const historicalEndYear = computed<number | null>(
  () => manifest.value?.historicalEndYear ?? summary.value?.historicalEndYear ?? null
)

const scenarioLabel = computed<string | null>(
  () => manifest.value?.scenarioLabel ?? summary.value?.scenarioLabel ?? null
)

const isDarkBasemap = computed<boolean>(() => getBasemapPreset(basemap.value).isDark)

function clearPlaybackTimer(): void {
  if (playbackTimer !== null) {
    clearInterval(playbackTimer)
    playbackTimer = null
  }
}

function startPlaybackTimer(): void {
  clearPlaybackTimer()
  const intervalMs = SPEED_INTERVAL_MS[playbackSpeed.value]
  playbackTimer = setInterval(() => {
    if (!isPlaying.value) {
      clearPlaybackTimer()
      return
    }
    // Wait gracefully for current COG tile frame to settle before advancing
    if (isFrameLoading.value) {
      return
    }
    const maxIdx = Math.max(0, years.value.length - 1)
    yearIndex.value = yearIndex.value >= maxIdx ? 0 : yearIndex.value + 1
  }, intervalMs)
}

function stopPlayback(): void {
  isPlaying.value = false
  clearPlaybackTimer()
}

function togglePlayback(): void {
  if (isPlaying.value) {
    stopPlayback()
    return
  }
  const maxIdx = Math.max(0, years.value.length - 1)
  if (yearIndex.value >= maxIdx) {
    yearIndex.value = 0
  }
  isPlaying.value = true
  startPlaybackTimer()
}

function onSpeedChange(speed: PlaybackSpeed): void {
  playbackSpeed.value = speed
  if (isPlaying.value) {
    startPlaybackTimer()
  }
}

function stepYear(delta: number): void {
  stopPlayback()
  const maxIdx = Math.max(0, years.value.length - 1)
  yearIndex.value = Math.max(0, Math.min(maxIdx, yearIndex.value + delta))
}

function onScrubYear(nextIdx: number): void {
  stopPlayback()
  const maxIdx = Math.max(0, years.value.length - 1)
  yearIndex.value = Math.max(0, Math.min(maxIdx, nextIdx))
}

function onJumpToYear(nextIdx: number): void {
  onScrubYear(nextIdx)
}

async function fetchDetailForSelection(rgiId: string | null): Promise<void> {
  detailRequestToken += 1
  const token = detailRequestToken

  if (!rgiId) {
    glacierDetail.value = null
    glacierDetailLoading.value = false
    return
  }

  glacierDetailLoading.value = true
  try {
    const template = manifest.value?.glacierStatsUrlTemplate || '/data/stats/glaciers/{rgiId}.json'
    const detail = await loadGlacierDetail(rgiId, template)
    if (token === detailRequestToken) {
      glacierDetail.value = detail
    }
  } catch (err) {
    if (token === detailRequestToken) {
      glacierDetail.value = null
      errorMessage.value = err instanceof Error ? err.message : `加载冰川 ${rgiId} 详情失败`
    }
  } finally {
    if (token === detailRequestToken) {
      glacierDetailLoading.value = false
    }
  }
}

function onListSelectGlacier(rgiId: string | null): void {
  selectedRgiId.value = rgiId
  flyNonce += 1
  flyToRequest.value = { rgiId, nonce: flyNonce }
}

function onMapSelectGlacier(rgiId: string | null): void {
  selectedRgiId.value = rgiId
}

function onMapLoading(loading: boolean): void {
  isFrameLoading.value = loading
}

function onFrameReady(): void {
  isFrameLoading.value = false
}

function onRangeComputed(range: RenderRange): void {
  renderRange.value = { min: range.min, max: range.max }
}

function onScaleChange(nextScale: ScaleBarState): void {
  scaleBar.value = nextScale
}

function onPixelProbe(info: PixelProbeInfo | null): void {
  lastPixelProbe.value = info
}

function onMapError(message: string): void {
  errorMessage.value = message
}

function syncManualDefaults(): void {
  const computed = resolveMetricRange(
    manifest.value,
    metric.value,
    stretchMode.value === 'manual' ? 'thinEnhanced' : stretchMode.value,
    manualMin.value,
    manualMax.value
  )
  manualMin.value = Number(computed.min.toFixed(1))
  manualMax.value = Number(computed.max.toFixed(1))
  if (stretchMode.value !== 'manual') {
    renderRange.value = computed
  }
}

async function fetchYearSnapshotForIndex(idx: number): Promise<void> {
  const yr = years.value[idx]
  if (!Number.isFinite(yr)) return
  const token = ++yearSnapshotToken

  const template = manifest.value?.annualYearStatsUrlTemplate || '/data/stats/years/{year}.json'
  const explicitUrl = manifest.value?.frames?.[idx]?.yearStatsUrl

  try {
    const snap = await loadAnnualYearSnapshot(yr, template, explicitUrl)
    if (token === yearSnapshotToken) {
      yearSnapshot.value = snap
    }
    // Silently prefetch next 2 years' compact snapshots for zero-wait playback
    const total = years.value.length
    for (const offset of [1, 2]) {
      const nextIdx = (idx + offset) % total
      const nextYr = years.value[nextIdx]
      if (Number.isFinite(nextYr)) {
        const nextUrl = manifest.value?.frames?.[nextIdx]?.yearStatsUrl
        void loadAnnualYearSnapshot(nextYr, template, nextUrl).catch(() => {})
      }
    }
  } catch {
    // Non-fatal fallback for legacy v1.x datasets without stats/years/{year}.json
  }
}

watch(selectedRgiId, (rgiId) => {
  void fetchDetailForSelection(rgiId)
})

watch(
  [yearIndex, manifest],
  ([idx, loadedManifest]) => {
    if (!loadedManifest) return
    void fetchYearSnapshotForIndex(idx)
  },
  { immediate: true }
)

watch(paletteId, (nextPalette) => {
  paletteByMetric[metric.value] = nextPalette
})

watch(metric, (nextMetric) => {
  paletteId.value = paletteByMetric[nextMetric]
  syncManualDefaults()
})

watch(stretchMode, (nextStretch) => {
  if (nextStretch === 'manual') {
    manualMin.value = Number(renderRange.value.min.toFixed(1))
    manualMax.value = Number(renderRange.value.max.toFixed(1))
  }
})

function onKeyDown(ev: KeyboardEvent): void {
  const tag = (ev.target as HTMLElement | null)?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return

  if (ev.code === 'Space') {
    ev.preventDefault()
    togglePlayback()
  } else if (ev.code === 'ArrowLeft') {
    ev.preventDefault()
    stepYear(-1)
  } else if (ev.code === 'ArrowRight') {
    ev.preventDefault()
    stepYear(1)
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeyDown)
  try {
    const [loadedManifest, loadedSummary] = await Promise.all([
      loadManifest(),
      loadBasinSummary(),
    ])
    manifest.value = loadedManifest
    summary.value = loadedSummary

    // Land on historical end year (2019) when future projections exist, else final year
    const yrList = loadedManifest.years ?? DEFAULT_YEARS
    const histEnd = loadedManifest.historicalEndYear
    const histIdx =
      histEnd !== null && histEnd !== undefined ? yrList.indexOf(histEnd) : -1
    yearIndex.value = histIdx >= 0 ? histIdx : Math.max(0, yrList.length - 1)
    syncManualDefaults()
  } catch (err) {
    errorMessage.value =
      err instanceof Error ? err.message : '初始化冰川数据集失败，请确认 public/data 已生成。'
  }
})

onBeforeUnmount(() => {
  stopPlayback()
  window.removeEventListener('keydown', onKeyDown)
})
</script>

<style scoped>
.app-viewport {
  position: relative;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
  background: #dce7f2;
  font-family: var(--font-base);
}

.map-stage {
  position: absolute;
  top: var(--header-height, 82px);
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1;
  --map-right-inset: calc(var(--right-panel-width, 356px) + 22px);
}

.map-stage.right-collapsed {
  --map-right-inset: 60px;
}

.left-dock {
  position: absolute;
  top: calc(var(--header-height, 82px) + 12px);
  left: 12px;
  bottom: 12px;
  z-index: 20;
  pointer-events: none;
}

.right-dock {
  position: absolute;
  top: calc(var(--header-height, 82px) + 12px);
  right: 12px;
  bottom: 12px;
  z-index: 20;
  pointer-events: none;
}

.bottom-dock {
  position: absolute;
  left: calc(var(--left-panel-width, 272px) + 26px);
  right: calc(var(--right-panel-width, 356px) + 26px);
  bottom: 14px;
  z-index: 20;
  display: flex;
  justify-content: center;
  background: transparent;
  pointer-events: none;
  transition:
    left var(--panel-duration, 0.36s) var(--panel-ease, cubic-bezier(0.22, 1, 0.36, 1)),
    right var(--panel-duration, 0.36s) var(--panel-ease, cubic-bezier(0.22, 1, 0.36, 1));
}

.bottom-dock.left-collapsed {
  left: 56px;
}

.bottom-dock.right-collapsed {
  right: 56px;
}

.bottom-dock-inner {
  width: 100%;
  max-width: 920px;
  background: transparent;
  pointer-events: auto;
}

.error-toast {
  position: fixed;
  top: calc(var(--header-height, 82px) + 16px);
  left: 50%;
  transform: translateX(-50%);
  z-index: 50;
  display: flex;
  align-items: center;
  gap: 10px;
  max-width: 480px;
  padding: 8px 14px;
  border-radius: 0;
  border-color: rgba(194, 65, 58, 0.45);
  background: rgba(255, 246, 246, 0.96);
  color: #8f221c;
  font-family: var(--font-base);
  font-size: 12px;
  font-weight: 500;
}

.error-dismiss {
  border: 0;
  background: transparent;
  color: #8f221c;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  padding: 0 2px;
}

.fade-toast-enter-active,
.fade-toast-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.fade-toast-enter-from,
.fade-toast-leave-to {
  opacity: 0;
  transform: translate(-50%, -6px);
}
</style>
