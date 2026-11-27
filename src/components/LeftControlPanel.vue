<template>
  <aside
    class="left-panel-shell"
    :class="{ 'is-collapsed': !open }"
    aria-label="图层与可视化控制"
  >
    <!-- Frosted-glass left-edge expand handle -->
    <button
      type="button"
      class="left-expand-handle glass-panel"
      :class="{ 'is-visible': !open }"
      :tabindex="open ? -1 : 0"
      :aria-hidden="open ? 'true' : 'false'"
      title="展开图层控制"
      aria-label="展开图层控制"
      @click="emit('update:open', true)"
    >
      <svg class="handle-chevron" viewBox="0 0 12 12" width="11" height="11" fill="none" aria-hidden="true">
        <path
          d="M4.2 2.2 8 6l-3.8 3.8"
          stroke="#15406f"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <svg viewBox="0 0 20 20" width="15" height="15" fill="none" aria-hidden="true">
        <path
          d="M10 3 2.8 6.8 10 10.6l7.2-3.8L10 3Z"
          fill="#2a79ce"
          fill-opacity="0.22"
          stroke="#15406f"
          stroke-width="1.5"
          stroke-linejoin="round"
        />
        <path
          d="M2.8 10.4 10 14.2l7.2-3.8"
          stroke="#15406f"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <path
          d="M2.8 13.8 10 17.4l7.2-3.6"
          stroke="#2a79ce"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <span class="vertical-label">图层控制</span>
    </button>

    <!-- Main rectangular frosted-glass control panel -->
    <div
      class="left-panel glass-panel"
      :class="{ 'is-collapsed': !open }"
      :aria-hidden="!open ? 'true' : 'false'"
    >
      <!-- Panel Header -->
      <div class="panel-header">
        <div class="header-left">
          <svg class="header-icon" viewBox="0 0 20 20" width="17" height="17" fill="none" aria-hidden="true">
            <path
              d="M10 2.8 2.6 6.7 10 10.6l7.4-3.9L10 2.8Z"
              fill="#2a79ce"
              fill-opacity="0.22"
              stroke="#19528f"
              stroke-width="1.5"
              stroke-linejoin="round"
            />
            <path
              d="M2.6 10.2 10 14.1l7.4-3.9"
              stroke="#19528f"
              stroke-width="1.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <path
              d="M2.6 13.7 10 17.4l7.4-3.7"
              stroke="#2a79ce"
              stroke-width="1.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <h2 class="panel-title">图层与可视化控制</h2>
        </div>

        <button
          type="button"
          class="collapse-btn"
          title="收起图层控制"
          aria-label="收起图层控制"
          @click="emit('update:open', false)"
        >
          <svg viewBox="0 0 12 12" width="11" height="11" fill="none" aria-hidden="true">
            <path
              d="M7.8 2.2 4 6l3.8 3.8"
              stroke="currentColor"
              stroke-width="1.65"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>

      <div class="panel-scroll">
        <!-- 1. Layer Overlays (Hillshade removed; no parenthetical notes) -->
        <section class="control-section">
          <h3 class="section-title">图层叠加</h3>

          <div class="layer-list">
            <label class="layer-row">
              <span class="layer-left">
                <input
                  type="checkbox"
                  class="alpine-check"
                  :checked="layers.initialBoundary"
                  @change="toggleLayer('initialBoundary', $event)"
                />
                <span class="check-box" aria-hidden="true" />
                <span class="layer-label">2000年冰川边界</span>
              </span>
              <span class="layer-swatch swatch-boundary-2000" aria-hidden="true" />
            </label>

            <label class="layer-row">
              <span class="layer-left">
                <input
                  type="checkbox"
                  class="alpine-check"
                  :checked="layers.currentExtent"
                  @change="toggleLayer('currentExtent', $event)"
                />
                <span class="check-box" aria-hidden="true" />
                <span class="layer-label">当年冰川范围</span>
              </span>
              <span class="layer-swatch swatch-extent-cur" aria-hidden="true" />
            </label>

            <label class="layer-row">
              <span class="layer-left">
                <input
                  type="checkbox"
                  class="alpine-check"
                  :checked="layers.retreatZone"
                  @change="toggleLayer('retreatZone', $event)"
                />
                <span class="check-box" aria-hidden="true" />
                <span class="layer-label">已退缩消融区</span>
              </span>
              <span class="layer-swatch swatch-retreat" aria-hidden="true" />
            </label>

            <label class="layer-row">
              <span class="layer-left">
                <input
                  type="checkbox"
                  class="alpine-check"
                  :checked="layers.labels"
                  @change="toggleLayer('labels', $event)"
                />
                <span class="check-box" aria-hidden="true" />
                <span class="layer-label">冰川编号与标注</span>
              </span>
              <span class="layer-swatch swatch-aa" aria-hidden="true">Aa</span>
            </label>
          </div>

          <div class="param-block basemap-block">
            <label class="param-label" for="basemap-style-select">底图风格</label>
            <select
              id="basemap-style-select"
              class="alpine-select"
              :value="basemap"
              @change="onBasemapChange"
            >
              <option
                v-for="item in BASEMAP_PRESETS"
                :key="item.id"
                :value="item.id"
              >
                {{ item.name }}
              </option>
            </select>
          </div>
        </section>

        <div class="section-divider" />

        <!-- 2. Visualization Parameters -->
        <section class="control-section">
          <h3 class="section-title">可视化参数</h3>

          <div class="param-block">
            <div class="param-label">不透明度</div>
            <div class="opacity-row">
              <input
                type="range"
                class="alpine-slider opacity-slider"
                min="0"
                max="100"
                step="1"
                :value="opacity"
                :style="opacityTrackStyle"
                aria-label="栅格图层不透明度"
                @input="onOpacityInput"
              />
              <span class="opacity-val tnum">{{ opacity }}%</span>
            </div>
          </div>

          <div class="param-block">
            <label class="param-label" for="stretch-mode-select">色标刻度</label>
            <select
              id="stretch-mode-select"
              class="alpine-select"
              :value="stretchMode"
              @change="onStretchChange"
            >
              <option value="thinEnhanced">薄冰增强</option>
              <option value="fixedLinear">等距固定</option>
              <option value="minmax">极值固定</option>
              <option value="manual">手动范围</option>
            </select>

            <div v-if="stretchMode === 'manual'" class="manual-range-grid">
              <label class="manual-field">
                <span class="manual-label">最小值 / m</span>
                <input
                  type="number"
                  class="manual-input tnum"
                  step="1"
                  :min="metric === 'thickness' ? 0 : undefined"
                  :value="manualMin"
                  @change="onManualMinChange"
                />
              </label>
              <label class="manual-field">
                <span class="manual-label">最大值 / m</span>
                <input
                  type="number"
                  class="manual-input tnum"
                  step="1"
                  :min="metric === 'thickness' ? 1 : undefined"
                  :value="manualMax"
                  @change="onManualMaxChange"
                />
              </label>
            </div>
          </div>

          <!-- Compact Custom Color Ramp Dropdown + Reverse Toggle -->
          <div ref="paletteDropdownRef" class="param-block palette-block">
            <div class="palette-head-row">
              <span class="param-label">配色方案</span>
              <label
                class="reverse-toggle"
                :class="{ 'is-active': reversePalette }"
                title="反转当前色带"
              >
                <input
                  type="checkbox"
                  class="reverse-checkbox"
                  :checked="reversePalette"
                  aria-label="反转色带"
                  @change="onReverseChange"
                />
                <svg class="reverse-icon" viewBox="0 0 14 14" width="11" height="11" fill="none" aria-hidden="true">
                  <path
                    d="M2.5 4.8h9M9 2.5 11.5 4.8 9 7.1M11.5 9.2h-9M5 6.9 2.5 9.2 5 11.5"
                    stroke="currentColor"
                    stroke-width="1.35"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
                <span>反转色带</span>
              </label>
            </div>

            <div class="palette-dropdown">
              <button
                type="button"
                class="palette-trigger"
                :class="{ 'is-open': paletteMenuOpen }"
                aria-haspopup="listbox"
                :aria-expanded="paletteMenuOpen"
                aria-label="选择配色方案"
                @click="paletteMenuOpen = !paletteMenuOpen"
              >
                <span
                  class="palette-bar"
                  :style="{ background: paletteGradient(activePreset.colors) }"
                  aria-hidden="true"
                />
                <span class="palette-name">{{ activePreset.name }}</span>
                <svg
                  class="palette-caret"
                  :class="{ 'is-open': paletteMenuOpen }"
                  viewBox="0 0 10 6"
                  width="10"
                  height="6"
                  aria-hidden="true"
                >
                  <path
                    d="M1 1l4 4 4-4"
                    fill="none"
                    stroke="#235080"
                    stroke-width="1.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>

              <div
                v-if="paletteMenuOpen"
                class="palette-menu"
                role="listbox"
                aria-label="冰厚配色列表"
              >
                <button
                  v-for="preset in PALETTE_PRESETS"
                  :key="preset.id"
                  type="button"
                  class="palette-option"
                  :class="{ 'is-active': preset.id === paletteId }"
                  :data-palette-id="preset.id"
                  role="option"
                  :aria-selected="preset.id === paletteId"
                  @click="onPaletteSelect(preset.id)"
                >
                  <span
                    class="palette-bar"
                    :style="{ background: paletteGradient(preset.colors) }"
                    aria-hidden="true"
                  />
                  <span class="palette-name">{{ preset.name }}</span>
                </button>
              </div>
            </div>
          </div>
        </section>

        <div class="section-divider" />

        <!-- 3. Fixed Temporal Legend: Remaining Ice Thickness / Cumulative Thinning -->
        <section class="control-section legend-section">
          <div class="legend-header-row">
            <div class="metric-tabs" role="tablist" aria-label="图例指标切换">
              <button
                type="button"
                role="tab"
                class="metric-tab"
                :class="{ 'is-active': metric === 'thickness' }"
                :aria-selected="metric === 'thickness'"
                @click="onMetricSelect('thickness')"
              >
                剩余冰厚
              </button>
              <button
                type="button"
                role="tab"
                class="metric-tab"
                :class="{ 'is-active': metric === 'deltaH' }"
                :aria-selected="metric === 'deltaH'"
                @click="onMetricSelect('deltaH')"
              >
                累计减薄
              </button>
            </div>
            <span class="legend-sub tnum">
              {{ currentYear }}{{ periodTag }} · m
            </span>
          </div>

          <div class="legend-ramp">
            <div
              v-for="(bin, idx) in legendBins"
              :key="`${metric}-${paletteId}-${reversePalette}-${idx}-${bin.label}`"
              class="legend-bin-row"
            >
              <span
                class="legend-chip"
                :style="{ backgroundColor: bin.color }"
                aria-hidden="true"
              />
              <span class="legend-bin-label tnum">{{ bin.label }} m</span>
            </div>
          </div>

          <div class="legend-vectors">
            <div v-if="layers.retreatZone" class="legend-vec-row">
              <span class="vec-chip vec-chip-retreat" aria-hidden="true" />
              <span class="vec-label">已退缩消融区</span>
            </div>
            <div class="legend-vec-row">
              <span class="vec-chip vec-chip-selected" aria-hidden="true" />
              <span class="vec-label">当前研究冰川</span>
            </div>
            <div class="legend-vec-row">
              <span class="vec-chip vec-chip-extent" aria-hidden="true" />
              <span class="vec-label">当年冰川范围</span>
            </div>
            <div class="legend-vec-row">
              <span class="vec-chip vec-chip-boundary" aria-hidden="true" />
              <span class="vec-label">2000年冰川边界</span>
            </div>
          </div>
        </section>
      </div>

      <!-- 4. Metric Scale Bar Footer -->
      <div class="scale-footer">
        <div class="scale-heading">比例尺</div>
        <div class="scale-ruler-wrap" :style="{ width: `${clampedScaleWidth}px` }">
          <div class="scale-labels">
            <span
              v-for="(tick, idx) in scaleTicks"
              :key="`tick-lbl-${idx}`"
              class="scale-tick-label tnum"
              :class="{
                'is-first': idx === 0,
                'is-last': idx === scaleTicks.length - 1,
              }"
              :style="{ left: `${tickPercent(tick)}%` }"
            >
              {{ formatScaleTick(tick, idx === scaleTicks.length - 1) }}
            </span>
          </div>
          <div class="scale-bar-line">
            <span
              v-for="(tick, idx) in scaleTicks"
              :key="`tick-mark-${idx}`"
              class="scale-tick-mark"
              :style="{ left: `${tickPercent(tick)}%` }"
            />
          </div>
        </div>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { BASEMAP_PRESETS, getLegendBins, PALETTE_PRESETS } from '../lib/cog-style'
import type {
  BasemapStyleId,
  DisplayMetric,
  LayerToggleState,
  PaletteId,
  RenderRange,
  ScaleBarState,
  StretchMode,
} from '../types/glacier'

const props = defineProps<{
  open: boolean
  basemap: BasemapStyleId
  metric: DisplayMetric
  layers: LayerToggleState
  opacity: number
  stretchMode: StretchMode
  manualMin: number
  manualMax: number
  paletteId: PaletteId
  reversePalette: boolean
  renderRange: RenderRange
  currentYear: number
  historicalEndYear?: number | null
  scaleBar: ScaleBarState
}>()

const emit = defineEmits<{
  'update:open': [open: boolean]
  'update:basemap': [basemap: BasemapStyleId]
  'update:metric': [metric: DisplayMetric]
  'update:layers': [layers: LayerToggleState]
  'update:opacity': [opacity: number]
  'update:stretchMode': [stretchMode: StretchMode]
  'update:manualMin': [value: number]
  'update:manualMax': [value: number]
  'update:paletteId': [paletteId: PaletteId]
  'update:reversePalette': [reverse: boolean]
}>()

const paletteMenuOpen = ref(false)
const paletteDropdownRef = ref<HTMLElement | null>(null)

const activePreset = computed(
  () => PALETTE_PRESETS.find((p) => p.id === props.paletteId) ?? PALETTE_PRESETS[0]
)

const periodTag = computed(() => {
  const endYr = props.historicalEndYear
  if (endYr === null || endYr === undefined) return ''
  return props.currentYear > endYr ? ' 预估' : ' 历史'
})

const legendBins = computed(() =>
  getLegendBins(
    props.metric,
    props.paletteId,
    props.reversePalette,
    props.stretchMode,
    props.renderRange
  )
)

const opacityTrackStyle = computed(() => {
  const pct = Math.max(0, Math.min(100, props.opacity))
  return {
    background: `linear-gradient(90deg, #2474cc 0%, #2474cc ${pct}%, #cbdcee ${pct}%, #cbdcee 100%)`,
  }
})

const clampedScaleWidth = computed(() => {
  const raw = Number.isFinite(props.scaleBar.widthPx) ? props.scaleBar.widthPx : 180
  return Math.max(108, Math.min(218, Math.round(raw)))
})

const scaleTicks = computed(() => {
  const ticks = props.scaleBar.ticksKm
  if (Array.isArray(ticks) && ticks.length >= 2) {
    return ticks
  }
  const maxKm = props.scaleBar.maxKm > 0 ? props.scaleBar.maxKm : 10
  return [0, maxKm * 0.25, maxKm * 0.5, maxKm]
})

function paletteGradient(colors: string[]): string {
  const ordered = props.reversePalette ? [...colors].reverse() : colors
  return `linear-gradient(90deg, ${ordered.join(', ')})`
}

function tickPercent(tickVal: number): number {
  const max =
    props.scaleBar.maxKm > 0
      ? props.scaleBar.maxKm
      : scaleTicks.value[scaleTicks.value.length - 1] || 1
  return Math.max(0, Math.min(100, (tickVal / max) * 100))
}

function formatScaleTick(val: number, isLast: boolean): string {
  const max = props.scaleBar.maxKm
  if (val === 0) return '0'
  if (max < 1) {
    const meters = Math.round(val * 1000)
    return isLast ? `${meters} m` : `${meters}`
  }
  const text = Number.isInteger(val) ? String(val) : String(Number(val.toFixed(2)))
  return isLast ? `${text} km` : text
}

function toggleLayer(key: keyof LayerToggleState, ev: Event): void {
  const checked = (ev.target as HTMLInputElement).checked
  emit('update:layers', {
    ...props.layers,
    [key]: checked,
  })
}

function onBasemapChange(ev: Event): void {
  const val = (ev.target as HTMLSelectElement).value as BasemapStyleId
  emit('update:basemap', val)
}

function onMetricSelect(next: DisplayMetric): void {
  if (next !== props.metric) {
    emit('update:metric', next)
  }
}

function onOpacityInput(ev: Event): void {
  const val = Number((ev.target as HTMLInputElement).value)
  if (Number.isFinite(val)) {
    emit('update:opacity', Math.max(0, Math.min(100, Math.round(val))))
  }
}

function onStretchChange(ev: Event): void {
  const val = (ev.target as HTMLSelectElement).value as StretchMode
  emit('update:stretchMode', val)
}

function onManualMinChange(ev: Event): void {
  const val = Number((ev.target as HTMLInputElement).value)
  if (Number.isFinite(val)) {
    emit('update:manualMin', props.metric === 'thickness' ? Math.max(0, val) : val)
  }
}

function onManualMaxChange(ev: Event): void {
  const val = Number((ev.target as HTMLInputElement).value)
  if (Number.isFinite(val)) {
    emit('update:manualMax', props.metric === 'thickness' ? Math.max(0.5, val) : val)
  }
}

function onPaletteSelect(id: PaletteId): void {
  paletteMenuOpen.value = false
  if (id !== props.paletteId) {
    emit('update:paletteId', id)
  }
}

function onReverseChange(ev: Event): void {
  const checked = (ev.target as HTMLInputElement).checked
  emit('update:reversePalette', checked)
}

function onDocumentClick(ev: MouseEvent): void {
  if (!paletteMenuOpen.value) return
  const target = ev.target as Node | null
  if (paletteDropdownRef.value && target && !paletteDropdownRef.value.contains(target)) {
    paletteMenuOpen.value = false
  }
}

function onDocumentKeydown(ev: KeyboardEvent): void {
  if (ev.key === 'Escape' && paletteMenuOpen.value) {
    paletteMenuOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onDocumentKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onDocumentKeydown)
})
</script>

<style scoped>
.left-panel-shell {
  position: relative;
  width: var(--left-panel-width, 272px);
  height: 100%;
  font-family: var(--font-base);
  user-select: none;
  pointer-events: none;
}

/* Left-edge rectangular frosted expand handle */
.left-expand-handle {
  position: absolute;
  top: 50%;
  left: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 12px 8px;
  border-radius: 0;
  cursor: pointer;
  color: var(--navy-900, #103258);
  font-family: var(--font-base);
  transform: translate(-26px, -50%);
  opacity: 0;
  pointer-events: none;
  transition:
    transform 0.24s ease,
    opacity 0.2s ease,
    background-color 0.14s ease;
  z-index: 2;
}

.left-expand-handle.is-visible {
  transform: translate(0, -50%);
  opacity: 1;
  pointer-events: auto;
  transition:
    transform 0.34s var(--panel-ease, cubic-bezier(0.22, 1, 0.36, 1)) 0.08s,
    opacity 0.26s ease 0.08s,
    background-color 0.14s ease;
}

.left-expand-handle.is-visible:hover {
  background: rgba(252, 254, 255, 0.97);
  transform: translate(2px, -50%);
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

/* Main rectangular sliding control panel */
.left-panel {
  width: var(--left-panel-width, 272px);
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

.left-panel.is-collapsed {
  transform: translateX(calc(-100% - 20px));
  opacity: 0;
  pointer-events: none;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 11px 9px 13px;
  background: linear-gradient(180deg, rgba(235, 244, 253, 0.92) 0%, rgba(224, 237, 250, 0.75) 100%);
  border-bottom: 1px solid var(--divider, rgba(173, 198, 224, 0.65));
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.header-icon {
  flex-shrink: 0;
}

.panel-title {
  margin: 0;
  font-family: var(--font-base);
  font-size: 14.5px;
  font-weight: 700;
  color: var(--navy-900, #103258);
  letter-spacing: 0.3px;
  white-space: nowrap;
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

.panel-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 12px 13px 12px;
}

.control-section {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.section-divider {
  height: 1px;
  margin: 11px 0;
  background: var(--divider, rgba(173, 198, 224, 0.55));
}

.section-title {
  margin: 0;
  font-family: var(--font-base);
  font-size: 13px;
  font-weight: 700;
  color: var(--navy-800, #15406f);
  line-height: 1.3;
}

/* Layer checkboxes + swatches */
.layer-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.layer-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 2.5px 2px;
  border-radius: 0;
  cursor: pointer;
  transition: background-color 0.12s ease;
}

.layer-row:hover {
  background: var(--surface-hover, rgba(45, 127, 211, 0.08));
}

.layer-left {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.alpine-check {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}

.check-box {
  width: 14px;
  height: 14px;
  border-radius: 0;
  border: 1.5px solid #8aa6c4;
  background: #ffffff;
  flex-shrink: 0;
  position: relative;
  transition: background-color 0.12s ease, border-color 0.12s ease;
}

.alpine-check:checked + .check-box {
  background: #1d64b6;
  border-color: #1d64b6;
}

.alpine-check:checked + .check-box::after {
  content: '';
  position: absolute;
  left: 3.5px;
  top: 1px;
  width: 4px;
  height: 7.5px;
  border: solid #ffffff;
  border-width: 0 1.8px 1.8px 0;
  transform: rotate(42deg);
}

.layer-label {
  font-family: var(--font-base);
  font-size: 12.5px;
  color: var(--text-primary, #102a46);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.layer-swatch {
  width: 34px;
  height: 15px;
  border-radius: 0;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

/* Fine gray dashed outline, no fill */
.swatch-boundary-2000 {
  border: 1.2px dashed #94a3b8;
  background: transparent;
}

/* 100% opaque solid ice-blue fill, no border */
.swatch-extent-cur {
  border: none;
  background: #7ec5f7;
}

/* Vivid coral-red retreated ablation zone */
.swatch-retreat {
  border: none;
  background: #e85d3f;
}

.basemap-block {
  margin-top: 4px;
}

.swatch-aa {
  border: none;
  background: transparent;
  color: #15406f;
  font-family: var(--font-base);
  font-size: 13px;
  font-weight: 700;
  line-height: 1;
}

/* Parameters */
.param-block {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.param-label {
  font-family: var(--font-base);
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary, #3a5572);
}

.opacity-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.opacity-slider {
  flex: 1;
  margin: 0;
}

.opacity-val {
  min-width: 36px;
  text-align: right;
  font-family: var(--font-base);
  font-size: 12.5px;
  font-weight: 700;
  color: var(--navy-900, #103258);
}

.alpine-select {
  width: 100%;
  height: 29px;
  padding: 0 26px 0 9px;
  border: 1px solid #b8cde3;
  border-radius: 0;
  background-color: rgba(255, 255, 255, 0.94);
  color: var(--navy-900, #103258);
  font-family: var(--font-base);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  outline: none;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23235080' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 9px center;
}

.alpine-select:hover,
.alpine-select:focus {
  border-color: var(--ice-blue, #2d7fd3);
}

.manual-range-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 4px;
}

.manual-field {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.manual-label {
  font-size: 11px;
  color: var(--text-muted, #657f9a);
}

.manual-input {
  width: 100%;
  height: 26px;
  padding: 0 7px;
  border: 1px solid #b8cde3;
  border-radius: 0;
  background: rgba(255, 255, 255, 0.96);
  color: var(--navy-900, #103258);
  font-family: var(--font-base);
  font-size: 12px;
  outline: none;
}

.manual-input:focus {
  border-color: var(--ice-blue, #2d7fd3);
}

/* Color Ramp Dropdown & Reverse Toggle */
.palette-block {
  margin-top: 2px;
  gap: 5px;
}

.palette-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.reverse-toggle {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 7px;
  border-radius: 0;
  border: 1px solid #b8cde3;
  background: rgba(255, 255, 255, 0.9);
  color: var(--navy-800, #15406f);
  font-family: var(--font-base);
  font-size: 11px;
  font-weight: 600;
  line-height: 1.3;
  cursor: pointer;
  transition: background-color 0.14s ease, border-color 0.14s ease, color 0.14s ease;
}

.reverse-toggle:hover {
  background: #eaf3fd;
  border-color: #79aad9;
}

.reverse-toggle.is-active {
  background: #1d64b6;
  border-color: #165095;
  color: #ffffff;
}

.reverse-checkbox {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}

.reverse-icon {
  flex-shrink: 0;
}

.palette-dropdown {
  position: relative;
}

.palette-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  height: 29px;
  padding: 0 9px;
  border: 1px solid #b8cde3;
  border-radius: 0;
  background: rgba(255, 255, 255, 0.94);
  color: var(--navy-900, #103258);
  font-family: var(--font-base);
  font-size: 12px;
  cursor: pointer;
  transition: border-color 0.14s ease, background-color 0.14s ease;
}

.palette-trigger:hover,
.palette-trigger.is-open {
  border-color: var(--ice-blue, #2d7fd3);
  background: #ffffff;
}

.palette-caret {
  flex-shrink: 0;
  transition: transform 0.15s ease;
}

.palette-caret.is-open {
  transform: rotate(180deg);
}

.palette-menu {
  position: absolute;
  top: calc(100% + 2px);
  left: 0;
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  border: 1px solid #8cb3da;
  border-radius: 0;
  background: rgba(252, 254, 255, 0.99);
  box-shadow: 0 8px 20px rgba(16, 50, 88, 0.18);
}

.palette-option {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  height: 28px;
  padding: 0 9px;
  border: 0;
  border-bottom: 1px solid rgba(196, 214, 232, 0.5);
  border-radius: 0;
  background: transparent;
  color: var(--text-primary, #102a46);
  font-family: var(--font-base);
  font-size: 12px;
  cursor: pointer;
  transition: background-color 0.12s ease;
}

.palette-option:last-child {
  border-bottom: 0;
}

.palette-option:hover {
  background: rgba(232, 243, 254, 0.85);
}

.palette-option.is-active {
  background: rgba(222, 238, 253, 0.95);
  box-shadow: inset 3px 0 0 #1d64b6;
  font-weight: 700;
  color: var(--navy-900, #103258);
}

.palette-bar {
  flex: 1;
  height: 11px;
  border-radius: 0;
  box-shadow: inset 0 0 0 0.5px rgba(16, 42, 70, 0.2);
}

.palette-name {
  width: 62px;
  text-align: right;
  white-space: nowrap;
  flex-shrink: 0;
}

/* Legend */
.legend-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.metric-tabs {
  display: inline-flex;
  border: 1px solid #b8cde3;
  background: rgba(255, 255, 255, 0.85);
}

.metric-tab {
  padding: 2px 8px;
  border: 0;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary, #3a5572);
  font-family: var(--font-base);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.35;
  cursor: pointer;
  transition: background-color 0.14s ease, color 0.14s ease;
}

.metric-tab + .metric-tab {
  border-left: 1px solid #b8cde3;
}

.metric-tab:hover:not(.is-active) {
  background: rgba(226, 239, 252, 0.8);
  color: var(--navy-900, #103258);
}

.metric-tab.is-active {
  background: #1d64b6;
  color: #ffffff;
}

.legend-sub {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--navy-700, #1b4f82);
  white-space: nowrap;
}

.legend-ramp {
  display: flex;
  flex-direction: column;
  margin-top: 2px;
}

.legend-bin-row {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 20px;
}

.legend-chip {
  width: 38px;
  height: 20px;
  border-radius: 0;
  flex-shrink: 0;
  box-shadow: inset 0 0 0 0.5px rgba(24, 66, 114, 0.18);
}

.legend-bin-label {
  flex: 1;
  text-align: right;
  padding-right: 4px;
  font-family: var(--font-base);
  font-size: 12px;
  color: var(--text-primary, #102a46);
  line-height: 1.2;
}

.legend-vectors {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 10px;
}

.legend-vec-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.vec-chip {
  width: 38px;
  height: 14px;
  border-radius: 0;
  flex-shrink: 0;
}

.vec-chip-retreat {
  border: none;
  background: #e85d3f;
}

.vec-chip-selected {
  border: 2px solid #f5c518;
  background: rgba(250, 204, 21, 0.15);
}

/* 100% opaque solid ice-blue fill, NO border */
.vec-chip-extent {
  border: none;
  background: #7ec5f7;
}

/* Fine gray dashed line, NO fill */
.vec-chip-boundary {
  border: 1.2px dashed #94a3b8;
  background: transparent;
}

.vec-label {
  font-family: var(--font-base);
  font-size: 12px;
  color: var(--text-primary, #102a46);
}

/* Scale bar footer */
.scale-footer {
  flex-shrink: 0;
  padding: 8px 13px 10px;
  border-top: 1px solid var(--divider, rgba(173, 198, 224, 0.6));
  background: rgba(240, 247, 254, 0.78);
}

.scale-heading {
  font-family: var(--font-base);
  font-size: 12px;
  font-weight: 700;
  color: var(--navy-800, #15406f);
  margin-bottom: 4px;
}

.scale-ruler-wrap {
  position: relative;
  padding-top: 14px;
}

.scale-labels {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 13px;
}

.scale-tick-label {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  font-family: var(--font-base);
  font-size: 11px;
  font-weight: 700;
  color: var(--navy-900, #103258);
  white-space: nowrap;
}

.scale-tick-label.is-first {
  transform: translateX(0);
}

.scale-tick-label.is-last {
  transform: translateX(-82%);
}

.scale-bar-line {
  position: relative;
  height: 6px;
  border-bottom: 1.6px solid var(--navy-900, #103258);
}

.scale-tick-mark {
  position: absolute;
  bottom: 0;
  width: 1.5px;
  height: 6px;
  background: var(--navy-900, #103258);
  transform: translateX(-50%);
}
</style>
