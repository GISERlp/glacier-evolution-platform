<template>
  <section
    class="timeline-dock"
    :class="{ 'is-dark-map': isDarkBasemap }"
    aria-label="冰川演化时间轴控制"
  >
    <!-- Playback & step controls -->
    <div class="timeline-controls">
      <button
        type="button"
        class="play-btn"
        :class="{ 'is-playing': isPlaying }"
        :title="isPlaying ? '暂停播放' : '播放演化动画'"
        :aria-label="isPlaying ? '暂停播放' : '播放演化动画'"
        @click="$emit('togglePlay')"
      >
        <svg v-if="isPlaying" viewBox="0 0 16 16" width="13" height="13" fill="currentColor" aria-hidden="true">
          <rect x="3" y="2.5" width="3.5" height="11" rx="0.9" />
          <rect x="9.5" y="2.5" width="3.5" height="11" rx="0.9" />
        </svg>
        <svg v-else viewBox="0 0 16 16" width="13" height="13" fill="currentColor" aria-hidden="true">
          <path d="M4 2.6a.75.75 0 0 1 1.14-.64l8.2 5.4a.75.75 0 0 1 0 1.28l-8.2 5.4A.75.75 0 0 1 4 13.4V2.6Z" />
        </svg>
      </button>

      <button
        type="button"
        class="step-btn"
        :disabled="modelValue <= 0"
        title="上一年"
        aria-label="上一年"
        @click="$emit('stepPrev')"
      >
        <svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true">
          <rect x="2.6" y="3" width="1.8" height="10" rx="0.6" />
          <path d="M12.6 3.2a.65.65 0 0 0-1-.54L5.2 7.46a.65.65 0 0 0 0 1.08l6.4 4.8a.65.65 0 0 0 1-.54V3.2Z" />
        </svg>
      </button>

      <button
        type="button"
        class="step-btn"
        :disabled="modelValue >= years.length - 1"
        title="下一年"
        aria-label="下一年"
        @click="$emit('stepNext')"
      >
        <svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true">
          <path d="M3.4 3.2a.65.65 0 0 1 1-.54l6.4 4.8a.65.65 0 0 1 0 1.08l-6.4 4.8a.65.65 0 0 1-1-.54V3.2Z" />
          <rect x="11.6" y="3" width="1.8" height="10" rx="0.6" />
        </svg>
      </button>

      <label class="speed-control">
        <span class="speed-label">速度:</span>
        <select
          class="speed-select"
          :value="playbackSpeed"
          aria-label="播放速度"
          @change="onSpeedChange"
        >
          <option :value="0.5">0.5×</option>
          <option :value="1">1.0×</option>
          <option :value="2">2.0×</option>
          <option :value="4">4.0×</option>
        </select>
      </label>
    </div>

    <!-- Interactive continuous rail floating directly over map (zero background box) -->
    <div class="timeline-rail-wrap">
      <div
        ref="railRef"
        class="timeline-rail"
        @pointerdown="onRailPointerDown"
      >
        <!-- Floating active year badge -->
        <div
          class="active-year-bubble"
          :class="{
            'is-loading': isLoading,
            'is-projection': isProjectionActive,
          }"
          :style="{ left: `${progressPercent}%` }"
        >
          <span class="bubble-year">{{ activeYear }}</span>
          <span v-if="hasFutureSplit" class="bubble-phase">
            {{ isProjectionActive ? '预估' : '历史' }}
          </span>
          <span v-if="isLoading" class="bubble-dot" title="正在加载当前年份栅格" />
        </div>

        <!-- Track base: solid historical segment + dashed projection segment -->
        <template v-if="hasFutureSplit">
          <div
            class="rail-track-bg rail-track-hist"
            :style="{ width: `${splitPercent}%` }"
          />
          <div
            class="rail-track-bg rail-track-proj"
            :style="{ left: `${splitPercent}%`, width: `${100 - splitPercent}%` }"
          />
          <!-- Historical progress fill (blue) -->
          <div
            class="rail-track-fill rail-fill-hist"
            :style="{ width: `${Math.min(progressPercent, splitPercent)}%` }"
          />
          <!-- Projection progress fill (warm amber) -->
          <div
            v-if="progressPercent > splitPercent"
            class="rail-track-fill rail-fill-proj"
            :style="{
              left: `${splitPercent}%`,
              width: `${progressPercent - splitPercent}%`,
            }"
          />
          <!-- Vertical 2019 | 2020 boundary marker -->
          <div
            class="split-divider"
            :style="{ left: `${splitPercent}%` }"
            :title="`历史模拟截至 ${historicalEndYear} 年，此后为未来预估`"
          >
            <span class="split-tag split-tag-left">历史</span>
            <span class="split-line" />
            <span class="split-tag split-tag-right">
              {{ scenarioLabel ? `${scenarioLabel} 预估` : '未来预估' }}
            </span>
          </div>
        </template>
        <template v-else>
          <div class="rail-track-bg" />
          <div class="rail-track-fill rail-fill-hist" :style="{ width: `${progressPercent}%` }" />
        </template>

        <!-- Clickable tick nodes (decadal milestones for 100-year span, every year for short span) -->
        <button
          v-for="item in tickNodes"
          :key="item.year"
          type="button"
          class="rail-node"
          :class="{
            'is-active': item.index === modelValue && !isLongSpan,
            'is-passed': item.index < modelValue,
            'is-projection': hasFutureSplit && item.year > (historicalEndYear ?? 2019),
            'is-major': isLongSpan,
          }"
          :style="{ left: `${nodePercent(item.index)}%` }"
          :title="`${item.year} 年`"
          :aria-label="`切换到 ${item.year} 年`"
          :aria-pressed="item.index === modelValue"
          @click.stop="selectIndex(item.index)"
        >
          <span class="node-dot" />
        </button>

        <!-- Smooth continuous thumb for 100-year exact annual scrubbing -->
        <div
          v-if="isLongSpan"
          class="active-thumb"
          :class="{ 'is-projection': isProjectionActive }"
          :style="{ left: `${progressPercent}%` }"
          aria-hidden="true"
        />

        <!-- Accessible range overlay for keyboard & assistive tech -->
        <input
          type="range"
          class="rail-range-a11y"
          :min="0"
          :max="Math.max(0, years.length - 1)"
          :step="1"
          :value="modelValue"
          aria-label="选择演化年份"
          @input="onRangeInput"
        />
      </div>

      <!-- Year labels directly below rail -->
      <div class="timeline-labels" aria-hidden="true">
        <button
          v-for="item in labelNodes"
          :key="`lbl-${item.year}`"
          type="button"
          class="year-label-btn"
          :class="{
            'is-active': item.index === modelValue,
            'is-projection': hasFutureSplit && item.year > (historicalEndYear ?? 2019),
            'is-compact-hidden': item.compactHidden,
          }"
          :style="{ left: `${nodePercent(item.index)}%` }"
          tabindex="-1"
          @click="selectIndex(item.index)"
        >
          {{ item.year }}
        </button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'

export type PlaybackSpeed = 0.5 | 1 | 2 | 4

interface TickItem {
  year: number
  index: number
  compactHidden?: boolean
}

const props = withDefaults(
  defineProps<{
    years: number[]
    modelValue: number
    isPlaying: boolean
    playbackSpeed: PlaybackSpeed
    isLoading?: boolean
    historicalEndYear?: number | null
    scenarioLabel?: string | null
    isDarkBasemap?: boolean
  }>(),
  {
    isLoading: false,
    historicalEndYear: null,
    scenarioLabel: null,
    isDarkBasemap: false,
  }
)

const emit = defineEmits<{
  'update:modelValue': [index: number]
  togglePlay: []
  stepPrev: []
  stepNext: []
  'update:playbackSpeed': [speed: PlaybackSpeed]
}>()

const railRef = ref<HTMLElement | null>(null)
let dragging = false

const activeYear = computed(() => props.years[props.modelValue] ?? props.years[0] ?? 2019)
const isLongSpan = computed(() => props.years.length > 35)

const splitIndex = computed<number>(() => {
  const endYr = props.historicalEndYear
  if (endYr === null || endYr === undefined || props.years.length < 2) return -1
  const idx = props.years.findIndex((y) => y === endYr)
  if (idx >= 0 && idx < props.years.length - 1) return idx
  // Fallback: last year <= historicalEndYear
  let lastHist = -1
  for (let i = 0; i < props.years.length; i++) {
    if (props.years[i] <= endYr) lastHist = i
  }
  return lastHist >= 0 && lastHist < props.years.length - 1 ? lastHist : -1
})

const hasFutureSplit = computed(() => splitIndex.value >= 0)

const splitPercent = computed(() => {
  if (!hasFutureSplit.value || props.years.length <= 1) return 100
  return ((splitIndex.value + 0.5) / (props.years.length - 1)) * 100
})

const isProjectionActive = computed(() => {
  if (!hasFutureSplit.value || props.historicalEndYear === null || props.historicalEndYear === undefined) {
    return false
  }
  return activeYear.value > props.historicalEndYear
})

const progressPercent = computed(() => {
  if (props.years.length <= 1) return 0
  return (props.modelValue / (props.years.length - 1)) * 100
})

const tickNodes = computed<TickItem[]>(() => {
  const yrs = props.years
  if (!yrs.length) return []
  if (!isLongSpan.value) {
    return yrs.map((year, index) => ({ year, index }))
  }
  // Decadal milestones + endpoints for century-scale timelines
  const items: TickItem[] = []
  for (let i = 0; i < yrs.length; i++) {
    const yr = yrs[i]
    const isEndpoint = i === 0 || i === yrs.length - 1
    const isDecade = yr % 10 === 0
    if (isEndpoint || isDecade) {
      items.push({ year: yr, index: i })
    }
  }
  return items
})

const labelNodes = computed<TickItem[]>(() => {
  const yrs = props.years
  if (!yrs.length) return []
  if (!isLongSpan.value) {
    return yrs.map((year, index) => ({
      year,
      index,
      compactHidden:
        (index % 2 === 1 || index === yrs.length - 2) && index !== yrs.length - 1,
    }))
  }
  return tickNodes.value.map((item, pos, arr) => ({
    ...item,
    compactHidden:
      pos > 0 &&
      pos < arr.length - 1 &&
      item.year % 20 !== 0,
  }))
})

function nodePercent(idx: number): number {
  if (props.years.length <= 1) return 0
  return (idx / (props.years.length - 1)) * 100
}

function selectIndex(idx: number): void {
  const clamped = Math.max(0, Math.min(props.years.length - 1, idx))
  if (clamped !== props.modelValue) {
    emit('update:modelValue', clamped)
  }
}

function onRangeInput(ev: Event): void {
  const val = Number((ev.target as HTMLInputElement).value)
  if (!Number.isNaN(val)) {
    selectIndex(val)
  }
}

function onSpeedChange(ev: Event): void {
  const raw = Number((ev.target as HTMLSelectElement).value)
  if (raw === 0.5 || raw === 1 || raw === 2 || raw === 4) {
    emit('update:playbackSpeed', raw)
  }
}

function indexFromClientX(clientX: number): number {
  const el = railRef.value
  if (!el || props.years.length <= 1) return 0
  const rect = el.getBoundingClientRect()
  if (rect.width <= 0) return 0
  const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width))
  return Math.round(ratio * (props.years.length - 1))
}

function onPointerMove(ev: PointerEvent): void {
  if (!dragging) return
  selectIndex(indexFromClientX(ev.clientX))
}

function onPointerUp(): void {
  if (!dragging) return
  dragging = false
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerUp)
}

function onRailPointerDown(ev: PointerEvent): void {
  if (ev.button !== 0) return
  dragging = true
  selectIndex(indexFromClientX(ev.clientX))
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerUp)
}

onBeforeUnmount(() => {
  onPointerUp()
})
</script>

<style scoped>
/* 100% background-free floating timeline bar with light/dark basemap legibility */
.timeline-dock {
  display: flex;
  align-items: center;
  gap: 14px;
  width: 100%;
  min-height: 52px;
  padding: 12px 10px 4px 6px;
  background: transparent;
  background-color: rgba(0, 0, 0, 0);
  border: none;
  border-radius: 0;
  box-shadow: none;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
  font-family: var(--font-base);
  user-select: none;
}

.timeline-controls {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.play-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 30px;
  border: 1px solid rgba(173, 214, 255, 0.55);
  border-radius: 0;
  background: linear-gradient(180deg, #2764ab 0%, #16447c 100%);
  color: #ffffff;
  cursor: pointer;
  box-shadow:
    0 2px 8px rgba(16, 42, 70, 0.3),
    inset 0 1px 0 rgba(255, 255, 255, 0.24);
  transition: transform 0.12s ease, filter 0.15s ease, box-shadow 0.15s ease;
}

.play-btn:hover {
  filter: brightness(1.1);
}

.play-btn:active {
  transform: scale(0.95);
}

.step-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: 1px solid rgba(140, 174, 208, 0.82);
  border-radius: 0;
  background: rgba(252, 254, 255, 0.92);
  color: #143f70;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(16, 42, 70, 0.18);
  transition: background-color 0.14s ease, border-color 0.14s ease, transform 0.12s ease;
}

.step-btn:hover:not(:disabled) {
  background: #ffffff;
  border-color: #2d7fd3;
  transform: translateY(-0.5px);
}

.step-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.speed-control {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: 4px;
  font-family: var(--font-base);
  font-size: 12px;
}

.speed-label {
  font-weight: 700;
  white-space: nowrap;
  color: #103258;
  text-shadow:
    0 0 4px rgba(255, 255, 255, 0.95),
    0 1px 2px rgba(255, 255, 255, 0.92);
}

.timeline-dock.is-dark-map .speed-label {
  color: #ffffff;
  text-shadow:
    0 1px 3px rgba(6, 18, 36, 0.96),
    0 0 8px rgba(6, 18, 36, 0.85);
}

.speed-select {
  height: 28px;
  padding: 0 22px 0 9px;
  font-family: var(--font-base);
  font-size: 12.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #113a68;
  background-color: rgba(252, 254, 255, 0.92);
  border: 1px solid rgba(140, 174, 208, 0.82);
  border-radius: 0;
  box-shadow: 0 2px 6px rgba(16, 42, 70, 0.18);
  cursor: pointer;
  outline: none;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23164376' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 7px center;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}

.speed-select:hover,
.speed-select:focus {
  background-color: #ffffff;
  border-color: #2d7fd3;
}

.timeline-rail-wrap {
  flex: 1;
  min-width: 0;
  padding: 2px 18px 0 16px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  background: transparent;
}

.timeline-rail {
  position: relative;
  height: 22px;
  display: flex;
  align-items: center;
  cursor: pointer;
  touch-action: none;
}

.active-year-bubble {
  position: absolute;
  bottom: 22px;
  transform: translateX(-50%);
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 0;
  border: 1px solid rgba(162, 212, 255, 0.6);
  background: linear-gradient(180deg, #1e5798 0%, #113866 100%);
  color: #ffffff;
  font-family: var(--font-base);
  font-size: 12.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.25;
  letter-spacing: 0.3px;
  white-space: nowrap;
  box-shadow: 0 3px 10px rgba(6, 18, 36, 0.36);
  pointer-events: none;
  transition: left 0.08s linear, background-color 0.15s ease;
  z-index: 5;
}

.active-year-bubble::after {
  content: '';
  position: absolute;
  top: 100%;
  left: 50%;
  transform: translateX(-50%);
  border-width: 5px 5px 0 5px;
  border-style: solid;
  border-color: #113866 transparent transparent transparent;
}

.active-year-bubble.is-projection {
  border-color: rgba(253, 186, 116, 0.72);
  background: linear-gradient(180deg, #c2591a 0%, #9a3412 100%);
}

.active-year-bubble.is-projection::after {
  border-color: #9a3412 transparent transparent transparent;
}

.bubble-phase {
  font-size: 10.5px;
  font-weight: 600;
  opacity: 0.92;
  padding-left: 4px;
  border-left: 1px solid rgba(255, 255, 255, 0.34);
}

.bubble-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #8fd3ff;
  animation: pulseDot 0.9s infinite ease-in-out;
}

@keyframes pulseDot {
  0%, 100% { opacity: 0.35; transform: scale(0.85); }
  50% { opacity: 1; transform: scale(1.15); }
}

.rail-track-bg {
  position: absolute;
  left: 0;
  right: 0;
  top: 50%;
  height: 4px;
  transform: translateY(-50%);
  background: rgba(100, 128, 160, 0.42);
  box-shadow: 0 0 2px rgba(255, 255, 255, 0.85);
}

.timeline-dock.is-dark-map .rail-track-bg {
  background: rgba(255, 255, 255, 0.56);
  box-shadow: 0 1px 4px rgba(6, 18, 36, 0.88);
}

.rail-track-hist {
  right: auto;
  background: rgba(52, 116, 186, 0.38);
}

.rail-track-proj {
  right: auto;
  background: repeating-linear-gradient(
    90deg,
    rgba(217, 119, 6, 0.52) 0px,
    rgba(217, 119, 6, 0.52) 5px,
    rgba(255, 255, 255, 0.5) 5px,
    rgba(255, 255, 255, 0.5) 9px
  );
}

.timeline-dock.is-dark-map .rail-track-proj {
  background: repeating-linear-gradient(
    90deg,
    rgba(251, 146, 60, 0.72) 0px,
    rgba(251, 146, 60, 0.72) 5px,
    rgba(255, 255, 255, 0.25) 5px,
    rgba(255, 255, 255, 0.25) 9px
  );
}

.rail-track-fill {
  position: absolute;
  left: 0;
  top: 50%;
  height: 4px;
  transform: translateY(-50%);
  transition: width 0.08s linear;
}

.rail-fill-hist {
  background: linear-gradient(90deg, #4fa4f3 0%, #1d64b6 100%);
  box-shadow: 0 0 6px rgba(45, 127, 211, 0.45);
}

.rail-fill-proj {
  background: linear-gradient(90deg, #e07b22 0%, #c2410c 100%);
  box-shadow: 0 0 6px rgba(217, 119, 6, 0.45);
}

/* Historical | Projection boundary divider */
.split-divider {
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
  display: flex;
  align-items: center;
  pointer-events: none;
  z-index: 3;
}

.split-line {
  width: 2px;
  height: 16px;
  background: #c2410c;
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.88);
}

.split-tag {
  position: absolute;
  bottom: 14px;
  font-family: var(--font-base);
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
  letter-spacing: 0.2px;
  text-shadow:
    0 0 4px rgba(255, 255, 255, 0.96),
    0 1px 2px rgba(255, 255, 255, 0.96);
}

.split-tag-left {
  right: 6px;
  color: #164e8c;
}

.split-tag-right {
  left: 6px;
  color: #b45309;
}

.timeline-dock.is-dark-map .split-tag-left {
  color: #bae6fd;
  text-shadow: 0 1px 3px rgba(6, 18, 36, 0.96);
}

.timeline-dock.is-dark-map .split-tag-right {
  color: #fdba74;
  text-shadow: 0 1px 3px rgba(6, 18, 36, 0.96);
}

.rail-node {
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
  width: 16px;
  height: 16px;
  padding: 0;
  border: 0;
  background: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 2;
}

.node-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ffffff;
  border: 1.8px solid #1e5592;
  box-shadow: 0 1px 3px rgba(16, 42, 70, 0.45);
  transition: transform 0.14s ease, border-color 0.14s ease;
}

.rail-node.is-projection .node-dot {
  border-color: #c2591a;
}

.rail-node.is-passed .node-dot {
  background: #e8f5ff;
}

.rail-node.is-projection.is-passed .node-dot {
  background: #ffedd5;
}

.rail-node:hover .node-dot {
  transform: scale(1.3);
}

.rail-node.is-active {
  z-index: 4;
}

.rail-node.is-active .node-dot {
  width: 14px;
  height: 14px;
  background: #ffffff;
  border: 3.5px solid #1b62b5;
  box-shadow:
    0 0 0 3px rgba(96, 185, 248, 0.42),
    0 2px 6px rgba(6, 18, 36, 0.45);
}

.active-thumb {
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: #ffffff;
  border: 3px solid #1b62b5;
  box-shadow:
    0 0 0 3px rgba(45, 127, 211, 0.34),
    0 2px 6px rgba(16, 42, 70, 0.42);
  pointer-events: none;
  z-index: 4;
  transition: left 0.08s linear, border-color 0.15s ease;
}

.active-thumb.is-projection {
  border-color: #c2410c;
  box-shadow:
    0 0 0 3px rgba(234, 88, 12, 0.32),
    0 2px 6px rgba(16, 42, 70, 0.42);
}

.rail-range-a11y {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  pointer-events: none;
}

.timeline-labels {
  position: relative;
  height: 15px;
}

.year-label-btn {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  padding: 0;
  border: 0;
  background: transparent;
  font-family: var(--font-base);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  color: #103258;
  text-shadow:
    0 0 4px rgba(255, 255, 255, 0.96),
    0 1px 2px rgba(255, 255, 255, 0.96);
  cursor: pointer;
  white-space: nowrap;
  transition: color 0.12s ease;
}

.year-label-btn.is-projection {
  color: #8a3412;
}

.year-label-btn:hover {
  color: #1d64b6;
}

.year-label-btn.is-active {
  font-size: 11.5px;
  color: #1656b8;
}

.year-label-btn.is-projection.is-active {
  color: #c2410c;
}

.timeline-dock.is-dark-map .year-label-btn {
  color: #ffffff;
  text-shadow:
    0 1px 3px rgba(6, 18, 36, 0.96),
    0 0 8px rgba(6, 18, 36, 0.85),
    0 0 2px rgba(6, 18, 36, 0.95);
}

.timeline-dock.is-dark-map .year-label-btn.is-projection {
  color: #ffedd5;
}

.timeline-dock.is-dark-map .year-label-btn.is-active {
  color: #fde047;
}

@media (max-width: 1160px) {
  .year-label-btn {
    font-size: 10px;
  }
  .year-label-btn.is-compact-hidden {
    opacity: 0;
    pointer-events: none;
  }
}
</style>
