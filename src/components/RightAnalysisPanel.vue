<template>
  <aside
    class="right-panel-shell"
    :class="{ 'is-collapsed': !open }"
    aria-label="研究区统计与冰川分析"
  >
    <!-- Frosted-glass right-edge expand handle (smoothly flies/fades in when collapsed) -->
    <button
      type="button"
      class="right-expand-handle glass-panel"
      :class="{ 'is-visible': !open }"
      :tabindex="open ? -1 : 0"
      :aria-hidden="open ? 'true' : 'false'"
      title="展开研究区分析面板"
      aria-label="展开研究区分析面板"
      @click="emit('update:open', true)"
    >
      <svg class="handle-chevron" viewBox="0 0 12 12" width="11" height="11" fill="none" aria-hidden="true">
        <path
          d="M7.8 2.2 4 6l3.8 3.8"
          stroke="#15406f"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <svg viewBox="0 0 20 20" width="15" height="15" fill="none" aria-hidden="true">
        <rect x="2.8" y="10" width="3.2" height="7" rx="0.8" fill="#1b599c" />
        <rect x="8.4" y="6" width="3.2" height="11" rx="0.8" fill="#2d7fd3" />
        <rect x="14" y="3" width="3.2" height="14" rx="0.8" fill="#103258" />
      </svg>
      <span class="vertical-label">研究区分析</span>
    </button>

    <!-- Main frosted-glass analysis panel (smooth fly-out/fly-in right) -->
    <div
      class="right-panel glass-panel"
      :class="{ 'is-collapsed': !open }"
      :aria-hidden="!open ? 'true' : 'false'"
    >
      <!-- Header -->
      <div class="panel-header">
        <div class="header-left">
          <svg class="header-icon" viewBox="0 0 20 20" width="17" height="17" fill="none" aria-hidden="true">
            <rect x="2.5" y="10.5" width="3.2" height="6.5" rx="0.7" fill="#3283d6" />
            <rect x="8.2" y="6.5" width="3.2" height="10.5" rx="0.7" fill="#1d60aa" />
            <rect x="13.9" y="3.2" width="3.2" height="13.8" rx="0.7" fill="#103766" />
          </svg>
          <h2 class="panel-title">研究区分析</h2>
        </div>

        <div class="header-actions">
          <span
            v-if="!selectedRgiId"
            class="scope-pill scope-basin"
            :title="`全研究区共 ${glacierCount} 条冰川`"
          >
            全研究区
          </span>
          <template v-else>
            <span class="scope-pill scope-single" :title="selectedRgiId">
              {{ selectedRgiId }}
            </span>
            <button
              type="button"
              class="reset-scope-btn"
              title="返回全研究区统计"
              @click="emit('selectGlacier', null)"
            >
              返回全区
            </button>
          </template>

          <button
            type="button"
            class="collapse-btn"
            title="收起研究区分析面板"
            aria-label="收起研究区分析面板"
            @click="emit('update:open', false)"
          >
            <svg viewBox="0 0 12 12" width="11" height="11" fill="none" aria-hidden="true">
              <path
                d="M4.2 2.2 8 6l-3.8 3.8"
                stroke="currentColor"
                stroke-width="1.65"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
        </div>
      </div>

      <!-- Main scrollable body -->
      <div class="panel-body">
        <!-- 1. Overview KPI 2x2 Grid -->
        <section class="analysis-section">
          <div class="chart-title-row">
            <h3 class="section-title">
              {{ selectedRgiId ? '单冰川概况' : '研究区概况' }}
            </h3>
            <span
              class="phase-pill tnum"
              :class="{ 'is-projection': isProjectionYear }"
            >
              {{ phaseBadgeText }}
            </span>
          </div>

          <div class="kpi-grid">
            <!-- Glacier Area -->
            <div class="kpi-card">
              <div class="kpi-icon-wrap" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="21" height="21" fill="none">
                  <path
                    d="M3 18.5 9.2 7.5l4.2 6.8 2.6-3.8L21 18.5H3Z"
                    stroke="#2268b6"
                    stroke-width="1.65"
                    stroke-linejoin="round"
                    fill="#2d7fd3"
                    fill-opacity="0.14"
                  />
                  <path d="M9.2 7.5 11 10.6 9.3 10.2 7.8 11.1 9.2 7.5Z" fill="#ffffff" />
                </svg>
              </div>
              <div class="kpi-meta">
                <div class="kpi-label">冰川面积</div>
                <div class="kpi-value tnum">
                  {{ formatArea(currentPoint?.areaKm2) }} <span class="kpi-unit">km²</span>
                </div>
                <div class="kpi-delta tnum" :class="deltaToneClass(currentPoint?.areaChangePct)">
                  {{ formatSignedPct(currentPoint?.areaChangePct) }}
                </div>
              </div>
            </div>

            <!-- Glacier Volume -->
            <div class="kpi-card">
              <div class="kpi-icon-wrap" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="21" height="21" fill="none">
                  <path
                    d="M12 3.5 19.5 7.6v8.8L12 20.5 4.5 16.4V7.6L12 3.5Z"
                    stroke="#2268b6"
                    stroke-width="1.6"
                    stroke-linejoin="round"
                    fill="#2d7fd3"
                    fill-opacity="0.14"
                  />
                  <path
                    d="M4.5 7.6 12 11.7l7.5-4.1M12 11.7v8.8"
                    stroke="#2268b6"
                    stroke-width="1.45"
                    stroke-linejoin="round"
                  />
                </svg>
              </div>
              <div class="kpi-meta">
                <div class="kpi-label">冰川储量</div>
                <div class="kpi-value tnum">
                  {{ formatVolume(currentPoint?.volumeKm3) }} <span class="kpi-unit">km³</span>
                </div>
                <div class="kpi-delta tnum" :class="deltaToneClass(currentPoint?.volumeChangePct)">
                  {{ formatSignedPct(currentPoint?.volumeChangePct) }}
                </div>
              </div>
            </div>

            <!-- Mean Thickness -->
            <div class="kpi-card">
              <div class="kpi-icon-wrap" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="21" height="21" fill="none">
                  <path d="M6 5h12M6 19h12M12 5.8v12.4" stroke="#2268b6" stroke-width="1.65" stroke-linecap="round" />
                  <path
                    d="M9.5 8.5 12 5.8l2.5 2.7M9.5 15.5 12 18.2l2.5-2.7"
                    stroke="#2268b6"
                    stroke-width="1.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </div>
              <div class="kpi-meta">
                <div class="kpi-label">平均冰厚</div>
                <div class="kpi-value tnum">
                  {{ formatNumber(currentPoint?.meanThicknessM, 1) }} <span class="kpi-unit">m</span>
                </div>
                <div class="kpi-delta tnum" :class="deltaToneClass(currentPoint?.thicknessChangePct)">
                  {{ formatSignedPct(currentPoint?.thicknessChangePct) }}
                </div>
              </div>
            </div>

            <!-- Mean Annual Mass Balance -->
            <div class="kpi-card">
              <div class="kpi-icon-wrap" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="21" height="21" fill="none">
                  <path d="M12 4.5v14M7.5 18.5h9M5.5 8.5h13" stroke="#2268b6" stroke-width="1.6" stroke-linecap="round" />
                  <path
                    d="M5.5 8.5 3.8 13h3.4L5.5 8.5ZM18.5 8.5 16.8 13h3.4l-1.7-4.5Z"
                    stroke="#2268b6"
                    stroke-width="1.35"
                    stroke-linejoin="round"
                    fill="#2d7fd3"
                    fill-opacity="0.16"
                  />
                </svg>
              </div>
              <div class="kpi-meta">
                <div class="kpi-label">年均物质平衡</div>
                <div class="kpi-value kpi-value-sm tnum">
                  {{ formatSignedNumber(periodMeanMassBalance, 2) }}
                  <span class="kpi-unit">m w.e. a<sup>−1</sup></span>
                </div>
                <div class="kpi-sub-note tnum">
                  {{ currentYear }} 年: {{ formatSignedNumber(currentPoint?.massBalanceMwe, 2) }} m w.e.
                </div>
              </div>
            </div>
          </div>

          <!-- Single-glacier projected depletion indicator -->
          <div
            v-if="selectedRgiId && selectedDepletionYear !== null"
            class="depletion-strip tnum"
            :class="{ 'is-depleted': isSelectedDepletedNow }"
          >
            <span class="depletion-dot" aria-hidden="true" />
            <span v-if="isSelectedDepletedNow">
              已完全消融 · 消亡年份 {{ selectedDepletionYear }} 年
            </span>
            <span v-else>
              预计消亡年份 · {{ selectedDepletionYear }} 年
            </span>
          </div>
        </section>

        <div class="section-divider" />

        <!-- 2. Area & Ice Mass Dual-Axis Line Chart -->
        <section class="analysis-section">
          <div class="chart-title-row">
            <h3 class="section-title">面积与冰储量变化</h3>
            <span class="chart-unit-tag tnum">{{ yearRangeText }}</span>
          </div>
          <div ref="lineChartEl" class="chart-box chart-line" />
        </section>

        <div class="section-divider" />

        <!-- 3. Annual Mass Balance Bar Chart -->
        <section class="analysis-section">
          <div class="chart-title-row">
            <h3 class="section-title">年物质平衡</h3>
            <span class="chart-unit-tag tnum">m w.e.</span>
          </div>
          <div ref="barChartEl" class="chart-box chart-bar" />
        </section>

        <!-- 4. Single-Glacier NSGA-II Accuracy Summary (auto-hidden when accuracy files absent) -->
        <section v-if="selectedRgiId && hasAccuracyData" class="nsga-card">
          <button
            type="button"
            class="nsga-toggle"
            :aria-expanded="nsgaExpanded"
            @click="nsgaExpanded = !nsgaExpanded"
          >
            <span class="nsga-title">NSGA-II 精度验证</span>
            <span class="nsga-summary tnum">
              <template v-if="glacierDetailLoading">加载中…</template>
              <template v-else-if="glacierDetail">
                RMSE {{ formatOptNumber(glacierDetail.calibrationMetrics.fourWindowRmseMwe, 2) }}
                <template v-if="glacierDetail.calibrationMetrics.r2 !== null">
                  · R² {{ formatOptNumber(glacierDetail.calibrationMetrics.r2, 2) }}
                </template>
              </template>
              <template v-else>暂无验证指标</template>
            </span>
            <svg
              class="nsga-chevron"
              :class="{ 'is-open': nsgaExpanded }"
              viewBox="0 0 12 12"
              width="11"
              height="11"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M2.5 4.2 6 7.7l3.5-3.5"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>

          <div v-if="nsgaExpanded && glacierDetail" class="nsga-body">
            <div class="nsga-metrics-strip tnum">
              <span>四时段 RMSE: <strong>{{ formatOptNumber(glacierDetail.calibrationMetrics.fourWindowRmseMwe, 3) }}</strong> m w.e.</span>
              <span>20年 RMSE: <strong>{{ formatOptNumber(glacierDetail.calibrationMetrics.twentyYearRmseMwe, 3) }}</strong></span>
            </div>
            <table v-if="glacierDetail.accuracyWindows.length > 0" class="nsga-table tnum">
              <thead>
                <tr>
                  <th>时段</th>
                  <th>观测</th>
                  <th>模拟</th>
                  <th>残差</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="w in glacierDetail.accuracyWindows" :key="w.window">
                  <td>{{ w.window }}</td>
                  <td>{{ formatSignedNumber(w.observedMwePerYear, 2) }}</td>
                  <td>{{ formatSignedNumber(w.simulatedMwePerYear, 2) }}</td>
                  <td :class="Math.abs(w.residualMwePerYear) <= 0.15 ? 'res-good' : 'res-warn'">
                    {{ formatSignedNumber(w.residualMwePerYear, 2) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <div class="section-divider" />

        <!-- 5. Searchable Scalable Glacier List -->
        <section class="analysis-section list-section">
          <div class="list-header">
            <h3 class="section-title">冰川列表</h3>

            <div class="search-box">
              <input
                v-model.trim="searchQuery"
                type="text"
                class="search-input"
                placeholder="请输入冰川编号"
                aria-label="搜索冰川编号"
              />
              <button
                v-if="searchQuery"
                type="button"
                class="search-clear"
                aria-label="清除搜索"
                @click="searchQuery = ''"
              >
                ×
              </button>
              <svg v-else class="search-icon" viewBox="0 0 16 16" width="12" height="12" fill="none" aria-hidden="true">
                <circle cx="7" cy="7" r="4.6" stroke="#4d6d90" stroke-width="1.5" />
                <path d="M10.6 10.6 14 14" stroke="#4d6d90" stroke-width="1.5" stroke-linecap="round" />
              </svg>
            </div>
          </div>

          <div class="glacier-table-wrap">
            <div class="glacier-table-head">
              <span class="col-idx">序号</span>
              <span class="col-id">冰川编号</span>
              <span class="col-area">面积/km²</span>
              <span class="col-rate">变化率/%</span>
              <span class="col-dh">ΔH/m</span>
            </div>

            <div
              ref="listViewportRef"
              class="glacier-table-body"
              @scroll="onListScroll"
            >
              <div v-if="filteredGlaciers.length === 0" class="list-empty">
                未找到匹配的冰川编号
              </div>

              <!-- Virtualized spacer supporting 6..2,000+ glaciers smoothly -->
              <div
                v-else
                class="virtual-spacer"
                :style="{ height: `${filteredGlaciers.length * ROW_HEIGHT}px` }"
              >
                <div
                  class="virtual-slice"
                  :style="{ transform: `translateY(${visibleRange.start * ROW_HEIGHT}px)` }"
                >
                  <button
                    v-for="(row, localIdx) in visibleRows"
                    :key="row.rgiId"
                    type="button"
                    class="glacier-row tnum"
                    :class="{ 'is-selected': row.rgiId === selectedRgiId }"
                    :style="{ height: `${ROW_HEIGHT}px` }"
                    @click="onRowClick(row.rgiId)"
                  >
                    <span class="col-idx">{{ visibleRange.start + localIdx + 1 }}</span>
                    <span class="col-id" :title="row.rgiId">{{ row.rgiId }}</span>
                    <span class="col-area">{{ formatArea(row.areaKm2) }}</span>
                    <span class="col-rate" :class="deltaToneClass(row.areaChangePct)">
                      {{ formatSignedNumber(row.areaChangePct, 2) }}
                    </span>
                    <span class="col-dh">{{ formatSignedNumber(row.meanDeltaHM, 2) }}</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import type { ECharts } from 'echarts'
import type {
  AnnualMetricPoint,
  AnnualYearSnapshot,
  BasinSummary,
  GlacierDetailStats,
  GlacierIndexItem,
} from '../types/glacier'

const ROW_HEIGHT = 24
const OVERSCAN_ROWS = 6
const CHART_FONT = '"Times New Roman", "SimHei", "黑体", "Heiti SC", sans-serif'

const props = withDefaults(
  defineProps<{
    open: boolean
    summary: BasinSummary | null
    yearSnapshot?: AnnualYearSnapshot | null
    selectedRgiId: string | null
    glacierDetail: GlacierDetailStats | null
    glacierDetailLoading?: boolean
    yearIndex: number
  }>(),
  {
    yearSnapshot: null,
    glacierDetailLoading: false,
  }
)

const emit = defineEmits<{
  'update:open': [open: boolean]
  selectGlacier: [rgiId: string | null]
  selectYear: [yearIndex: number]
}>()

const searchQuery = ref('')
const nsgaExpanded = ref(false)
const lineChartEl = ref<HTMLElement | null>(null)
const barChartEl = ref<HTMLElement | null>(null)
const listViewportRef = ref<HTMLElement | null>(null)
const scrollTop = ref(0)
const viewportHeight = ref(160)

let lineChart: ECharts | null = null
let barChart: ECharts | null = null
let resizeObserver: ResizeObserver | null = null

const years = computed<number[]>(() => {
  if (props.summary?.years?.length) return props.summary.years
  return Array.from({ length: 20 }, (_, i) => 2000 + i)
})

const currentYear = computed(() => years.value[props.yearIndex] ?? years.value[years.value.length - 1] ?? 2019)
const historicalEndYear = computed<number | null>(() => props.summary?.historicalEndYear ?? null)
const scenarioLabel = computed<string | null>(() => props.summary?.scenarioLabel ?? null)
const hasFutureSplit = computed(() => {
  const endYr = historicalEndYear.value
  const yrs = years.value
  return endYr !== null && yrs.length > 1 && yrs[0] <= endYr && yrs[yrs.length - 1] > endYr
})
const isProjectionYear = computed(
  () => hasFutureSplit.value && historicalEndYear.value !== null && currentYear.value > historicalEndYear.value
)
const yearRangeText = computed(() => {
  const yrs = years.value
  if (!yrs.length) return '2000 – 2019'
  return `${yrs[0]} – ${yrs[yrs.length - 1]}`
})
const phaseBadgeText = computed(() => {
  if (!hasFutureSplit.value) return `${currentYear.value} 年`
  if (isProjectionYear.value) {
    return scenarioLabel.value ? `${currentYear.value} · ${scenarioLabel.value} 预估` : `${currentYear.value} · 预估`
  }
  return `${currentYear.value} · 历史`
})
const glacierCount = computed(() => props.summary?.glacierCount ?? props.summary?.glaciers?.length ?? 0)

const selectedIndexItem = computed<GlacierIndexItem | null>(() => {
  if (!props.selectedRgiId || !props.summary) return null
  return props.summary.glaciers.find((g) => g.rgiId === props.selectedRgiId) ?? null
})

const selectedDepletionYear = computed<number | null>(() => {
  if (!props.selectedRgiId) return null
  return (
    props.glacierDetail?.depletionYear ??
    selectedIndexItem.value?.depletionYear ??
    null
  )
})

const isSelectedDepletedNow = computed(() => {
  if (selectedDepletionYear.value !== null && currentYear.value >= selectedDepletionYear.value) {
    return true
  }
  return currentPoint.value !== null && currentPoint.value.activeCells === 0
})

const hasAccuracyData = computed(() => {
  if (props.glacierDetailLoading) return false
  const detail = props.glacierDetail
  if (!detail) return false
  return (
    detail.accuracyWindows.length > 0 ||
    detail.calibrationMetrics.fourWindowRmseMwe !== null ||
    detail.calibrationMetrics.twentyYearRmseMwe !== null
  )
})

const activeAnnual = computed<AnnualMetricPoint[]>(() => {
  if (props.selectedRgiId) {
    if (props.glacierDetail && props.glacierDetail.rgiId === props.selectedRgiId && props.glacierDetail.annual.length) {
      return props.glacierDetail.annual
    }
    if (selectedIndexItem.value?.annual?.length) {
      return selectedIndexItem.value.annual
    }
  }
  return props.summary?.annual ?? []
})

const currentPoint = computed<AnnualMetricPoint | null>(() => {
  const list = activeAnnual.value
  if (!list.length) return null
  const idx = Math.max(0, Math.min(list.length - 1, props.yearIndex))
  return list[idx] ?? null
})

const periodMeanMassBalance = computed<number | null>(() => {
  const list = activeAnnual.value
  if (!list.length) return null
  const idx = Math.max(0, Math.min(list.length - 1, props.yearIndex))
  if (idx === list.length - 1) {
    if (props.selectedRgiId) {
      return (
        props.glacierDetail?.meanAnnualMassBalanceMwe ??
        selectedIndexItem.value?.meanAnnualMassBalanceMwe ??
        null
      )
    }
    return props.summary?.meanAnnualMassBalanceMwe ?? null
  }
  const slice = list.slice(0, idx + 1)
  if (!slice.length) return null
  const sum = slice.reduce((acc, p) => acc + (Number.isFinite(p.massBalanceMwe) ? p.massBalanceMwe : 0), 0)
  return sum / slice.length
})

interface GlacierRowView {
  rgiId: string
  areaKm2: number | null
  areaChangePct: number | null
  meanDeltaHM: number | null
}

const filteredGlaciers = computed<GlacierRowView[]>(() => {
  const glaciers = props.summary?.glaciers ?? []
  const snapshot = props.yearSnapshot
  const q = searchQuery.value.toLowerCase()
  const idx = Math.max(0, props.yearIndex)
  const result: GlacierRowView[] = []

  for (let i = 0; i < glaciers.length; i++) {
    const g = glaciers[i]
    if (q && !g.rgiId.toLowerCase().includes(q) && !g.displayName.toLowerCase().includes(q)) {
      continue
    }

    // Prefer ultra-compact v2.0 per-year snapshot tuple [areaKm2, areaChangePct, meanDeltaHM, meanThicknessM, activeCells]
    const tuple = snapshot?.rows?.[i]
    if (tuple) {
      result.push({
        rgiId: g.rgiId,
        areaKm2: tuple[0],
        areaChangePct: tuple[1],
        meanDeltaHM: tuple[2],
      })
      continue
    }

    // Backward-compatible fallback for v1.x summaries with nested annual[]
    const legacyList = g.annual
    const legacyPt = legacyList?.length
      ? legacyList[Math.min(idx, legacyList.length - 1)]
      : null
    result.push({
      rgiId: g.rgiId,
      areaKm2: legacyPt ? legacyPt.areaKm2 : g.areaInitKm2,
      areaChangePct: legacyPt ? legacyPt.areaChangePct : null,
      meanDeltaHM: legacyPt ? legacyPt.meanDeltaHM : null,
    })
  }
  return result
})

const visibleRange = computed(() => {
  const total = filteredGlaciers.value.length
  if (total === 0) return { start: 0, end: 0 }
  const start = Math.max(0, Math.floor(scrollTop.value / ROW_HEIGHT) - OVERSCAN_ROWS)
  const visibleCount = Math.ceil(viewportHeight.value / ROW_HEIGHT) + OVERSCAN_ROWS * 2
  const end = Math.min(total, start + visibleCount)
  return { start, end }
})

const visibleRows = computed(() =>
  filteredGlaciers.value.slice(visibleRange.value.start, visibleRange.value.end)
)

function onListScroll(ev: Event): void {
  const el = ev.target as HTMLElement
  scrollTop.value = el.scrollTop
  if (el.clientHeight > 0) {
    viewportHeight.value = el.clientHeight
  }
}

function onRowClick(rgiId: string): void {
  emit('selectGlacier', rgiId)
}

function formatNumber(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--'
  return val.toFixed(digits)
}

function formatOptNumber(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--'
  return val.toFixed(digits)
}

function formatArea(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--'
  if (val >= 1000) return val.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return val.toFixed(2)
}

function formatVolume(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--'
  if (val >= 100) return val.toFixed(1)
  if (val >= 10) return val.toFixed(2)
  return val.toFixed(3)
}

function formatSignedNumber(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--'
  if (Math.abs(val) < 0.0005) return (0).toFixed(digits)
  const sign = val > 0 ? '+' : '−'
  return `${sign}${Math.abs(val).toFixed(digits)}`
}

function formatSignedPct(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--'
  if (Math.abs(val) < 0.05) return '0.0%'
  const sign = val > 0 ? '+' : '−'
  return `${sign}${Math.abs(val).toFixed(1)}%`
}

function deltaToneClass(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return ''
  if (val > 0.05) return 'tone-gain'
  if (val < -0.05) return 'tone-loss'
  return 'tone-neutral'
}

function jumpToYearByIndex(rawIdx: number): void {
  const maxIdx = Math.max(0, years.value.length - 1)
  if (rawIdx >= 0 && rawIdx <= maxIdx) {
    emit('selectYear', rawIdx)
  }
}

function bindChartClick(chart: ECharts): void {
  chart.off('click')
  chart.on('click', (params: { dataIndex?: number }) => {
    if (typeof params.dataIndex === 'number') {
      jumpToYearByIndex(params.dataIndex)
    }
  })

  const zr = chart.getZr()
  zr.off('click')
  zr.on('click', (event: { offsetX: number; offsetY: number }) => {
    const pt = [event.offsetX, event.offsetY]
    if (!chart.containPixel('grid', pt)) return
    const converted = chart.convertFromPixel({ seriesIndex: 0 }, pt)
    if (Array.isArray(converted) && typeof converted[0] === 'number') {
      jumpToYearByIndex(Math.round(converted[0]))
    }
  })
}

function initCharts(): void {
  if (lineChartEl.value && !lineChart) {
    lineChart = echarts.init(lineChartEl.value)
    bindChartClick(lineChart)
  }

  if (barChartEl.value && !barChart) {
    barChart = echarts.init(barChartEl.value)
    bindChartClick(barChart)
  }

  updateCharts()
}

function disposeCharts(): void {
  if (lineChart) {
    lineChart.dispose()
    lineChart = null
  }
  if (barChart) {
    barChart.dispose()
    barChart = null
  }
}

function niceStep(rawStep: number): number {
  if (!Number.isFinite(rawStep) || rawStep <= 0) return 1
  const exp = Math.floor(Math.log10(rawStep))
  const mag = Math.pow(10, exp)
  const norm = rawStep / mag
  if (norm <= 1.2) return 1 * mag
  if (norm <= 2.4) return 2 * mag
  if (norm <= 3.5) return 2.5 * mag
  if (norm <= 6) return 5 * mag
  return 10 * mag
}

function separatedAxisBounds(
  values: number[],
  padBottomFactor: number,
  padTopFactor: number
): { min: number; max: number; interval: number } {
  const finite = values.filter((v) => Number.isFinite(v))
  if (!finite.length) return { min: 0, max: 10, interval: 2.5 }
  const minVal = Math.min(...finite)
  const maxVal = Math.max(...finite)
  const span = Math.max(maxVal - minVal, Math.abs(maxVal) * 0.08, 1e-4)
  const rawMin = Math.max(0, minVal - span * padBottomFactor)
  const rawMax = maxVal + span * padTopFactor
  const step = niceStep((rawMax - rawMin) / 4)
  const lo = Math.max(0, Math.floor(rawMin / step) * step)
  const hi = Math.ceil(rawMax / step) * step
  return {
    min: Number(lo.toFixed(6)),
    max: Number(Math.max(hi, lo + step * 2).toFixed(6)),
    interval: Number(step.toFixed(6)),
  }
}

function formatAxisTick(val: number, step: number): string {
  if (step >= 1) return val.toFixed(0)
  if (step >= 0.1) return val.toFixed(1)
  if (step >= 0.01) return val.toFixed(2)
  return val.toFixed(3)
}

function updateCharts(): void {
  const seriesData = activeAnnual.value
  const yearLabels = seriesData.length
    ? seriesData.map((d) => String(d.year))
    : years.value.map(String)
  const isLongSeries = yearLabels.length > 35
  const activeIdx = Math.max(0, Math.min(yearLabels.length - 1, props.yearIndex))
  const activeYearLabel = yearLabels[activeIdx]

  const histEndYr = historicalEndYear.value
  const splitLabel =
    hasFutureSplit.value && histEndYr !== null && yearLabels.includes(String(histEndYr))
      ? String(histEndYr)
      : null
  const lastYearLabel = yearLabels[yearLabels.length - 1]

  const xAxisInterval = (index: number, value: string): boolean => {
    if (!isLongSeries) {
      return index % 2 === 0 || index === yearLabels.length - 1
    }
    const yr = Number(value)
    return index === 0 || index === yearLabels.length - 1 || yr % 20 === 0
  }

  if (lineChart) {
    const areaValues = seriesData.map((d) => Number(d.areaKm2.toFixed(4)))
    const rawMassGt = seriesData.map((d) => d.massGt)
    const maxMassGt = rawMassGt.length ? Math.max(...rawMassGt) : 0
    // Use Mt automatically for small-glacier basins (< 0.5 Gt) so Y-axis values stay clean and legible
    const useMt = maxMassGt > 0 && maxMassGt < 0.5
    const massUnit = useMt ? 'Mt' : 'Gt'
    const massValues = rawMassGt.map((v) =>
      Number((useMt ? v * 1000 : v).toFixed(useMt ? 2 : 3))
    )

    // Visually separate dual curves: Area occupies upper band, Ice Mass occupies lower band
    const areaBounds = separatedAxisBounds(areaValues, 0.56, 0.14)
    const massBounds = separatedAxisBounds(massValues, 0.14, 0.6)

    const lineMarkLines: Record<string, unknown>[] = []
    if (splitLabel) {
      lineMarkLines.push({
        xAxis: splitLabel,
        lineStyle: { color: '#c2591a', width: 1.2, type: 'dashed' },
        label: {
          show: true,
          position: 'insideEndTop',
          formatter: '历史 | 预估',
          color: '#b45309',
          fontSize: 9.5,
          fontWeight: 700,
          fontFamily: CHART_FONT,
          distance: 3,
        },
      })
    }
    if (activeYearLabel) {
      lineMarkLines.push({
        xAxis: activeYearLabel,
        lineStyle: { color: '#174880', width: 1.2, type: 'dashed' },
        label: { show: false },
      })
    }

    lineChart.setOption(
      {
        textStyle: {
          fontFamily: CHART_FONT,
        },
        animationDuration: 220,
        tooltip: {
          trigger: 'axis',
          confine: true,
          backgroundColor: 'rgba(16, 46, 82, 0.96)',
          borderColor: 'rgba(147, 197, 253, 0.5)',
          borderWidth: 1,
          extraCssText: 'border-radius: 0;',
          textStyle: {
            color: '#f1f7ff',
            fontSize: 11.5,
            fontFamily: CHART_FONT,
          },
          axisPointer: {
            type: 'line',
            lineStyle: { color: '#2b7cd3', width: 1, type: 'dashed' },
          },
          formatter: (params: unknown) => {
            const items = Array.isArray(params) ? params : []
            if (!items.length) return ''
            const yr = Number(items[0].axisValue)
            const tag =
              hasFutureSplit.value && histEndYr !== null
                ? yr > histEndYr
                  ? ` · ${scenarioLabel.value || '预估'}`
                  : ' · 历史'
                : ''
            const lines = [`<strong>${yr} 年${tag}</strong>`]
            for (const item of items) {
              const unit = item.seriesName === '冰川面积' ? 'km²' : massUnit
              const val = Number(item.value)
              const txt = Number.isFinite(val)
                ? val.toFixed(val >= 100 ? 1 : val >= 1 ? 2 : 3)
                : '--'
              lines.push(`${item.marker} ${item.seriesName}: <b>${txt} ${unit}</b>`)
            }
            return lines.join('<br/>')
          },
        },
        legend: {
          top: 0,
          left: 'center',
          itemWidth: 15,
          itemHeight: 8,
          itemGap: 18,
          textStyle: {
            fontSize: 11.5,
            color: '#204268',
            fontFamily: CHART_FONT,
          },
          data: ['冰川面积', '冰储量'],
        },
        grid: {
          top: 30,
          left: 44,
          right: 44,
          bottom: 22,
        },
        xAxis: {
          type: 'category',
          data: yearLabels,
          boundaryGap: false,
          axisLine: { lineStyle: { color: '#b4cae0' } },
          axisTick: { show: false },
          axisLabel: {
            color: '#325171',
            fontSize: 10.5,
            fontFamily: CHART_FONT,
            interval: xAxisInterval,
          },
        },
        yAxis: [
          {
            type: 'value',
            name: '面积 km²',
            nameLocation: 'end',
            nameGap: 10,
            nameTextStyle: {
              color: '#1b5fae',
              fontSize: 10.5,
              fontWeight: 700,
              fontFamily: CHART_FONT,
              align: 'left',
              padding: [0, 0, 0, -28],
            },
            min: areaBounds.min,
            max: areaBounds.max,
            interval: areaBounds.interval,
            axisLine: { show: false },
            axisTick: { show: false },
            axisLabel: {
              color: '#1b5fae',
              fontSize: 10.5,
              fontFamily: CHART_FONT,
              formatter: (v: number) => formatAxisTick(v, areaBounds.interval),
            },
            splitLine: { lineStyle: { color: 'rgba(173, 198, 224, 0.42)', type: 'dashed' } },
          },
          {
            type: 'value',
            name: `冰储量 ${massUnit}`,
            nameLocation: 'end',
            nameGap: 10,
            nameTextStyle: {
              color: '#d97724',
              fontSize: 10.5,
              fontWeight: 700,
              fontFamily: CHART_FONT,
              align: 'right',
              padding: [0, -28, 0, 0],
            },
            min: massBounds.min,
            max: massBounds.max,
            interval: massBounds.interval,
            axisLine: { show: false },
            axisTick: { show: false },
            axisLabel: {
              color: '#d97724',
              fontSize: 10.5,
              fontFamily: CHART_FONT,
              formatter: (v: number) => formatAxisTick(v, massBounds.interval),
            },
            splitLine: { show: false },
          },
        ],
        series: [
          {
            name: '冰川面积',
            type: 'line',
            yAxisIndex: 0,
            smooth: 0.15,
            symbol: 'circle',
            showAllSymbol: !isLongSeries,
            symbolSize: (_val: unknown, params: { dataIndex: number }) =>
              params.dataIndex === activeIdx ? 7.5 : isLongSeries ? 0 : 4.5,
            itemStyle: {
              color: '#ffffff',
              borderColor: '#2474cc',
              borderWidth: 2,
            },
            lineStyle: { color: '#2474cc', width: 2.1 },
            areaStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: 'rgba(45, 127, 211, 0.15)' },
                { offset: 1, color: 'rgba(45, 127, 211, 0.01)' },
              ]),
            },
            data: areaValues,
            markArea:
              splitLabel && lastYearLabel
                ? {
                    silent: true,
                    itemStyle: { color: 'rgba(251, 146, 60, 0.07)' },
                    data: [[{ xAxis: splitLabel }, { xAxis: lastYearLabel }]],
                  }
                : undefined,
            markLine: lineMarkLines.length
              ? {
                  symbol: ['none', 'none'],
                  silent: true,
                  animation: false,
                  data: lineMarkLines,
                }
              : undefined,
          },
          {
            name: '冰储量',
            type: 'line',
            yAxisIndex: 1,
            smooth: 0.15,
            symbol: 'circle',
            showAllSymbol: !isLongSeries,
            symbolSize: (_val: unknown, params: { dataIndex: number }) =>
              params.dataIndex === activeIdx ? 7.5 : isLongSeries ? 0 : 4.5,
            itemStyle: {
              color: '#ffffff',
              borderColor: '#eb8323',
              borderWidth: 2,
            },
            lineStyle: { color: '#eb8323', width: 2.1 },
            data: massValues,
          },
        ],
      },
      true
    )
  }

  if (barChart) {
    const mbValues = seriesData.map((d) => Number(d.massBalanceMwe.toFixed(3)))
    const maxNeg = Math.max(0, ...mbValues.map((v) => (v < 0 ? -v : 0)))
    const maxPos = Math.max(0, ...mbValues.map((v) => (v > 0 ? v : 0)))
    const mbStep = niceStep((maxNeg + maxPos + 0.15) / 4)
    const yMin = Number((-Math.ceil((maxNeg + mbStep * 0.25) / mbStep) * mbStep).toFixed(3))
    const yMax =
      maxPos > 0.02
        ? Number((Math.ceil((maxPos + mbStep * 0.25) / mbStep) * mbStep).toFixed(3))
        : 0

    barChart.setOption(
      {
        textStyle: {
          fontFamily: CHART_FONT,
        },
        animationDuration: 200,
        tooltip: {
          trigger: 'axis',
          confine: true,
          backgroundColor: 'rgba(16, 46, 82, 0.96)',
          borderColor: 'rgba(147, 197, 253, 0.5)',
          borderWidth: 1,
          extraCssText: 'border-radius: 0;',
          textStyle: {
            color: '#f1f7ff',
            fontSize: 11.5,
            fontFamily: CHART_FONT,
          },
          axisPointer: { type: 'shadow' },
          formatter: (params: unknown) => {
            const items = Array.isArray(params) ? params : []
            if (!items.length) return ''
            const item = items[0]
            const yr = Number(item.axisValue)
            const tag =
              hasFutureSplit.value && histEndYr !== null
                ? yr > histEndYr
                  ? ` · ${scenarioLabel.value || '预估'}`
                  : ' · 历史'
                : ''
            const val = Number(item.value)
            const txt = Number.isFinite(val)
              ? `${val > 0 ? '+' : ''}${val.toFixed(2)} m w.e.`
              : '--'
            return `<strong>${yr} 年${tag}</strong><br/>年物质平衡: <b>${txt}</b>`
          },
        },
        grid: {
          top: 12,
          left: 38,
          right: 12,
          bottom: 22,
        },
        xAxis: {
          type: 'category',
          data: yearLabels,
          axisLine: { onZero: true, lineStyle: { color: '#8da9c7', width: 1 } },
          axisTick: { show: false },
          axisLabel: {
            color: '#325171',
            fontSize: 10.5,
            fontFamily: CHART_FONT,
            margin: 6,
            interval: xAxisInterval,
          },
        },
        yAxis: {
          type: 'value',
          min: yMin,
          max: yMax,
          interval: mbStep,
          axisLine: { show: false },
          axisTick: { show: false },
          axisLabel: {
            color: '#325171',
            fontSize: 10.5,
            fontFamily: CHART_FONT,
            formatter: (v: number) => v.toFixed(1),
          },
          splitLine: { lineStyle: { color: 'rgba(173, 198, 224, 0.42)', type: 'dashed' } },
        },
        series: [
          {
            name: '年物质平衡',
            type: 'bar',
            barMaxWidth: isLongSeries ? 5 : 11,
            barCategoryGap: isLongSeries ? '14%' : '28%',
            markArea:
              splitLabel && lastYearLabel
                ? {
                    silent: true,
                    itemStyle: { color: 'rgba(251, 146, 60, 0.07)' },
                    data: [[{ xAxis: splitLabel }, { xAxis: lastYearLabel }]],
                  }
                : undefined,
            markLine: splitLabel
              ? {
                  symbol: ['none', 'none'],
                  silent: true,
                  animation: false,
                  lineStyle: { color: '#c2591a', width: 1.2, type: 'dashed' },
                  label: { show: false },
                  data: [{ xAxis: splitLabel }],
                }
              : undefined,
            data: mbValues.map((v, idx) => {
              const yr = Number(yearLabels[idx])
              const isActive = idx === activeIdx
              const isPositive = v >= 0
              const isProj = hasFutureSplit.value && histEndYr !== null && yr > histEndYr
              return {
                value: v,
                itemStyle: {
                  borderRadius: 0,
                  borderColor: isActive ? '#f5c518' : 'transparent',
                  borderWidth: isActive ? 1.5 : 0,
                  color: isActive
                    ? isProj
                      ? '#9a3412'
                      : '#134682'
                    : isProj
                      ? isPositive
                        ? '#0d9488'
                        : '#dd7d32'
                      : isPositive
                        ? '#2c6eb8'
                        : '#3d8ee0',
                },
              }
            }),
          },
        ],
      },
      true
    )
  }
}

watch(
  () => [props.summary, props.selectedRgiId, props.glacierDetail, props.yearIndex],
  () => {
    updateCharts()
  }
)

watch(
  () => props.selectedRgiId,
  (rgiId) => {
    nsgaExpanded.value = false
    if (!rgiId || !listViewportRef.value) return
    const idx = filteredGlaciers.value.findIndex((item) => item.rgiId === rgiId)
    if (idx < 0) return
    const targetTop = idx * ROW_HEIGHT
    const el = listViewportRef.value
    if (targetTop < el.scrollTop || targetTop + ROW_HEIGHT > el.scrollTop + el.clientHeight) {
      el.scrollTo({ top: Math.max(0, targetTop - ROW_HEIGHT * 2), behavior: 'smooth' })
    }
  }
)

watch(
  () => props.open,
  async (isOpen) => {
    if (isOpen) {
      await nextTick()
      lineChart?.resize()
      barChart?.resize()
      updateCharts()
    }
  }
)

function attachResizeObserver(): void {
  if (resizeObserver) {
    resizeObserver.disconnect()
  }
  resizeObserver = new ResizeObserver(() => {
    lineChart?.resize()
    barChart?.resize()
    if (listViewportRef.value && listViewportRef.value.clientHeight > 0) {
      viewportHeight.value = listViewportRef.value.clientHeight
    }
  })
  if (lineChartEl.value) resizeObserver.observe(lineChartEl.value)
  if (barChartEl.value) resizeObserver.observe(barChartEl.value)
  if (listViewportRef.value) resizeObserver.observe(listViewportRef.value)
}

onMounted(async () => {
  await nextTick()
  initCharts()
  attachResizeObserver()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  disposeCharts()
})
</script>

<style scoped>
.right-panel-shell {
  position: relative;
  width: var(--right-panel-width, 356px);
  height: 100%;
  font-family: var(--font-base);
  user-select: none;
  pointer-events: none;
}

/* Right-edge rectangular frosted expand handle */
.right-expand-handle {
  position: absolute;
  top: 50%;
  right: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 12px 8px;
  border-radius: 0;
  cursor: pointer;
  color: var(--navy-900, #103258);
  font-family: var(--font-base);
  transform: translate(26px, -50%);
  opacity: 0;
  pointer-events: none;
  transition:
    transform 0.24s ease,
    opacity 0.2s ease,
    background-color 0.14s ease;
  z-index: 2;
}

.right-expand-handle.is-visible {
  transform: translate(0, -50%);
  opacity: 1;
  pointer-events: auto;
  transition:
    transform 0.34s var(--panel-ease, cubic-bezier(0.22, 1, 0.36, 1)) 0.08s,
    opacity 0.26s ease 0.08s,
    background-color 0.14s ease;
}

.right-expand-handle.is-visible:hover {
  background: rgba(252, 254, 255, 0.97);
  transform: translate(-2px, -50%);
}

.handle-chevron {
  flex-shrink: 0;
}

.vertical-label {
  writing-mode: vertical-rl;
  font-family: var(--font-base);
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: 2px;
  color: var(--navy-900, #103258);
}

/* Main rectangular sliding panel */
.right-panel {
  width: var(--right-panel-width, 356px);
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 0;
  font-family: var(--font-base);
  pointer-events: auto;
  transform: translateX(0);
  opacity: 1;
  transition:
    transform var(--panel-duration, 0.36s) var(--panel-ease, cubic-bezier(0.22, 1, 0.36, 1)),
    opacity 0.28s ease;
  will-change: transform, opacity;
}

.right-panel.is-collapsed {
  transform: translateX(calc(100% + 20px));
  opacity: 0;
  pointer-events: none;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 11px 8px 13px;
  background: linear-gradient(180deg, rgba(235, 244, 253, 0.92) 0%, rgba(224, 237, 250, 0.75) 100%);
  border-bottom: 1px solid var(--divider, rgba(173, 198, 224, 0.65));
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.panel-title {
  margin: 0;
  font-family: var(--font-base);
  font-size: 14.5px;
  font-weight: 700;
  color: var(--navy-900, #103258);
  white-space: nowrap;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.scope-pill {
  padding: 2px 7px;
  border-radius: 0;
  font-size: 10.5px;
  font-weight: 600;
  white-space: nowrap;
  max-width: 118px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.scope-basin {
  background: rgba(45, 127, 211, 0.14);
  color: var(--navy-800, #15406f);
  border: 1px solid rgba(45, 127, 211, 0.28);
}

.scope-single {
  background: #1a4f8a;
  color: #ffffff;
}

.reset-scope-btn {
  padding: 2px 6px;
  border: 1px solid #96b8da;
  border-radius: 0;
  background: rgba(255, 255, 255, 0.92);
  color: #16487d;
  font-family: var(--font-base);
  font-size: 10.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.12s ease;
}

.reset-scope-btn:hover {
  background: #e6f2ff;
}

.collapse-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 23px;
  height: 23px;
  padding: 0;
  border: 1px solid rgba(154, 184, 214, 0.78);
  border-radius: 0;
  background: rgba(255, 255, 255, 0.88);
  color: #1b4b7c;
  cursor: pointer;
  flex-shrink: 0;
  transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease;
}

.collapse-btn:hover {
  background: #e5f1fd;
  border-color: #6ea2d5;
  color: #0e3259;
}

.panel-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 7px 12px 8px;
  display: flex;
  flex-direction: column;
}

.analysis-section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.section-divider {
  height: 1px;
  margin: 6px 0;
  background: var(--divider, rgba(173, 198, 224, 0.55));
  flex-shrink: 0;
}

.section-title {
  margin: 0;
  font-family: var(--font-base);
  font-size: 12.5px;
  font-weight: 700;
  color: var(--navy-800, #15406f);
  line-height: 1.3;
}

/* KPI 2x2 Grid */
.kpi-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 7px;
}

.kpi-card {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 5px 6px 4px;
  border-radius: 0;
  background: rgba(255, 255, 255, 0.58);
  border: 1px solid rgba(196, 216, 236, 0.65);
  min-width: 0;
}

.kpi-icon-wrap {
  padding-top: 2px;
  flex-shrink: 0;
}

.kpi-meta {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.kpi-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary, #3a5572);
  line-height: 1.2;
}

.kpi-value {
  font-family: var(--font-base);
  font-size: 14px;
  font-weight: 700;
  color: var(--navy-900, #103258);
  line-height: 1.2;
  white-space: nowrap;
}

.kpi-value-sm {
  font-size: 13px;
}

.kpi-unit {
  font-size: 10.5px;
  font-weight: 600;
  color: #34567a;
}

.kpi-delta {
  font-family: var(--font-base);
  font-size: 11px;
  font-weight: 700;
  line-height: 1.18;
}

.kpi-sub-note {
  font-family: var(--font-base);
  font-size: 10px;
  color: var(--text-muted, #5c7794);
  line-height: 1.18;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tone-loss {
  color: var(--positive-green, #158052);
}

.tone-gain {
  color: #1d64b8;
}

.tone-neutral {
  color: var(--text-muted, #657f9a);
}

.phase-pill {
  padding: 1px 6px;
  border: 1px solid rgba(140, 174, 208, 0.72);
  border-radius: 0;
  background: rgba(232, 243, 254, 0.85);
  color: #164e8c;
  font-family: var(--font-base);
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1.4;
  white-space: nowrap;
}

.phase-pill.is-projection {
  border-color: rgba(234, 154, 72, 0.78);
  background: rgba(255, 243, 228, 0.92);
  color: #b45309;
}

.depletion-strip {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 2px;
  padding: 4px 8px;
  border: 1px solid rgba(234, 154, 72, 0.65);
  border-radius: 0;
  background: rgba(255, 247, 237, 0.88);
  color: #9a3412;
  font-family: var(--font-base);
  font-size: 11.5px;
  font-weight: 700;
}

.depletion-strip.is-depleted {
  border-color: rgba(220, 74, 56, 0.72);
  background: rgba(254, 242, 242, 0.92);
  color: #b91c1c;
}

.depletion-dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  background: #d97706;
}

.depletion-strip.is-depleted .depletion-dot {
  background: #dc2626;
}

/* Enlarged Charts */
.chart-title-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
}

.chart-unit-tag {
  font-family: var(--font-base);
  font-size: 10.5px;
  font-weight: 600;
  color: var(--text-secondary, #3a5572);
}

.chart-box {
  width: 100%;
  cursor: pointer;
}

.chart-line {
  height: 176px;
}

.chart-bar {
  height: 136px;
}

/* NSGA-II Collapsible Validation Card */
.nsga-card {
  margin-top: 5px;
  border: 1px solid rgba(169, 198, 226, 0.72);
  border-radius: 0;
  background: rgba(240, 247, 255, 0.78);
  overflow: hidden;
  flex-shrink: 0;
}

.nsga-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 5px 8px;
  border: 0;
  background: transparent;
  cursor: pointer;
  color: var(--navy-900, #103258);
  font-family: var(--font-base);
  font-size: 11px;
}

.nsga-toggle:hover {
  background: rgba(45, 127, 211, 0.08);
}

.nsga-title {
  font-weight: 700;
  white-space: nowrap;
}

.nsga-summary {
  flex: 1;
  text-align: right;
  font-size: 10.5px;
  color: var(--navy-700, #1b4f82);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.nsga-chevron {
  transition: transform 0.16s ease;
  flex-shrink: 0;
}

.nsga-chevron.is-open {
  transform: rotate(180deg);
}

.nsga-body {
  padding: 5px 8px 7px;
  border-top: 1px solid rgba(182, 206, 232, 0.55);
  background: rgba(255, 255, 255, 0.72);
}

.nsga-metrics-strip {
  display: flex;
  justify-content: space-between;
  gap: 6px;
  font-size: 10.5px;
  color: var(--text-secondary, #3a5572);
  margin-bottom: 4px;
}

.nsga-table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--font-base);
  font-size: 10.5px;
}

.nsga-table th,
.nsga-table td {
  padding: 2px 4px;
  text-align: right;
  border-bottom: 1px solid rgba(196, 214, 232, 0.45);
}

.nsga-table th:first-child,
.nsga-table td:first-child {
  text-align: left;
}

.nsga-table th {
  font-weight: 600;
  color: var(--text-muted, #5c7794);
}

.res-good {
  color: var(--positive-green, #158052);
  font-weight: 600;
}

.res-warn {
  color: var(--warning-amber, #c26a09);
  font-weight: 600;
}

/* Searchable Glacier List (compact for 6 rows, scrollable for 2,000 rows) */
.list-section {
  flex: 0 1 auto;
  min-height: 0;
}

.list-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.search-box {
  position: relative;
  width: 152px;
  flex-shrink: 0;
}

.search-input {
  width: 100%;
  height: 24px;
  padding: 0 22px 0 8px;
  border: 1px solid #b9cee3;
  border-radius: 0;
  background: rgba(255, 255, 255, 0.94);
  font-family: var(--font-base);
  font-size: 11px;
  color: var(--navy-900, #103258);
  outline: none;
}

.search-input::placeholder {
  color: #7c95af;
}

.search-input:focus {
  border-color: var(--ice-blue, #2d7fd3);
}

.search-icon,
.search-clear {
  position: absolute;
  right: 6px;
  top: 50%;
  transform: translateY(-50%);
}

.search-clear {
  border: 0;
  padding: 0 2px;
  background: transparent;
  color: #557393;
  font-family: var(--font-base);
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
}

.glacier-table-wrap {
  display: flex;
  flex-direction: column;
  border: 1px solid rgba(186, 208, 232, 0.72);
  border-radius: 0;
  background: rgba(255, 255, 255, 0.74);
  overflow: hidden;
}

.glacier-table-head {
  display: grid;
  grid-template-columns: 30px 1fr 64px 60px 54px;
  align-items: center;
  padding: 4px 6px;
  background: rgba(230, 241, 252, 0.88);
  border-bottom: 1px solid rgba(182, 206, 232, 0.72);
  font-family: var(--font-base);
  font-size: 10.5px;
  font-weight: 700;
  color: var(--navy-800, #15406f);
  flex-shrink: 0;
}

.glacier-table-body {
  max-height: 170px;
  min-height: 72px;
  overflow-y: auto;
  overflow-x: hidden;
}

.virtual-spacer {
  position: relative;
  width: 100%;
}

.virtual-slice {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
}

.glacier-row {
  width: 100%;
  display: grid;
  grid-template-columns: 30px 1fr 64px 60px 54px;
  align-items: center;
  padding: 0 6px;
  border: 0;
  border-bottom: 1px solid rgba(204, 220, 236, 0.45);
  background: transparent;
  font-family: var(--font-base);
  font-size: 11.5px;
  color: var(--text-primary, #102a46);
  text-align: left;
  cursor: pointer;
  transition: background-color 0.12s ease;
}

.glacier-row:hover {
  background: var(--surface-hover, rgba(45, 127, 211, 0.09));
}

.glacier-row.is-selected {
  background: var(--surface-selected, rgba(45, 127, 211, 0.18));
  box-shadow: inset 3px 0 0 #1c65b8;
  font-weight: 700;
  color: var(--navy-900, #103258);
}

.col-idx {
  text-align: center;
  color: var(--text-muted, #657f9a);
}

.col-id {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  padding-right: 4px;
}

.col-area,
.col-rate,
.col-dh {
  text-align: right;
}

.list-empty {
  padding: 20px 10px;
  text-align: center;
  font-size: 11.5px;
  color: var(--text-muted, #657f9a);
}
</style>
