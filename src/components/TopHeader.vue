<template>
  <header class="top-header" role="banner">
    <div class="header-bg-layer" aria-hidden="true" />

    <div class="header-content">
      <div class="header-brand">
        <img
          src="/logos/ptpe-emblems.png"
          alt="兰州大学 · 泛第三极环境中心徽标"
          class="brand-emblems"
          width="118"
          height="56"
        />

        <span class="brand-divider" aria-hidden="true" />

        <div class="brand-titles">
          <h1 class="brand-title">{{ title }}</h1>
          <p class="brand-subtitle">{{ subtitle }}</p>
        </div>
      </div>

      <div class="header-tagline" aria-label="立足第三极 联动南北极">
        <img
          src="/logos/logo_text.png"
          alt="立足第三极 联动南北极"
          class="tagline-calligraphy"
          width="108"
          height="58"
        />
      </div>
    </div>
  </header>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string
    subtitle?: string
  }>(),
  {
    title: '泛第三极冰川历史演化可视化平台',
    subtitle: 'Glacier Historical Evolution Visualization Platform for the Pan-Third Pole',
  }
)
</script>

<style scoped>
.top-header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: var(--header-height, 82px);
  z-index: 40;
  overflow: hidden;
  font-family: var(--font-base);
  background-color: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-top: 3px solid #c9e1f3;
  border-bottom: 1px solid var(--glass-border, rgba(173, 199, 226, 0.85));
  box-shadow: 0 2px 12px rgba(15, 48, 86, 0.1);
}

.header-bg-layer {
  position: absolute;
  inset: 0;
  background-image: url('/logos/logo_bg.png');
  background-repeat: no-repeat;
  background-position: 62% center;
  background-size: cover;
  pointer-events: none;
  z-index: 0;
}

.header-content {
  position: relative;
  z-index: 1;
  height: 100%;
  padding: 0 28px 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
}

.header-brand {
  display: flex;
  align-items: center;
  min-width: 0;
}

.brand-emblems {
  height: 56px;
  width: auto;
  display: block;
  object-fit: contain;
  flex-shrink: 0;
  user-select: none;
  filter: drop-shadow(0 1px 1px rgba(16, 50, 88, 0.1));
}

.brand-divider {
  width: 1px;
  height: 44px;
  margin: 0 18px;
  background: linear-gradient(
    180deg,
    rgba(55, 133, 173, 0.12) 0%,
    rgba(55, 133, 173, 0.72) 50%,
    rgba(55, 133, 173, 0.12) 100%
  );
  flex-shrink: 0;
}

.brand-titles {
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
}

.brand-title {
  margin: 0;
  font-family: var(--font-base);
  font-size: 24px;
  font-weight: 700;
  line-height: 1.24;
  letter-spacing: 0.8px;
  color: #164770;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.brand-subtitle {
  margin: 3px 0 0;
  font-family: var(--font-base);
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: 0.2px;
  color: #34779f;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.header-tagline {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-shrink: 0;
  padding-left: 16px;
  user-select: none;
}

.tagline-calligraphy {
  height: 58px;
  width: auto;
  display: block;
  object-fit: contain;
  filter: drop-shadow(0 1px 0 rgba(255, 255, 255, 0.7));
}

@media (max-width: 1120px) {
  .brand-emblems {
    height: 46px;
  }
  .brand-title {
    font-size: 20px;
  }
  .brand-subtitle {
    font-size: 12px;
  }
  .tagline-calligraphy {
    height: 48px;
  }
}

@media (max-width: 900px) {
  .header-tagline {
    display: none;
  }
}
</style>
