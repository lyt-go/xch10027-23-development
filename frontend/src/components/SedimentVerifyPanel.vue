<template>
  <section class="sediment-verify-panel" data-testid="sediment-verify-panel">
    <header class="sv-head">
      <div>
        <h3 class="dash-title">沉积检出状态核验</h3>
        <p class="sv-desc">
          旧口径把「未采样、待实验、未检出」混为零值；这里按检测限有效性逐份核验，
          只有同一断面 / 深度 / 目标物且带有效检测限的未检出才可作解除凭据。
        </p>
      </div>
      <RouterLink class="btn primary" to="/release-review" data-testid="open-release-review-sediment">
        进入解除关注工作台
      </RouterLink>
    </header>

    <p v-if="error" class="error-text">核验总览读取失败：{{ error }}</p>
    <template v-else-if="overview">
      <div class="sv-counts">
        <article v-for="card in countCards" :key="card.key" class="sv-count" :class="card.cls">
          <span class="sv-count-label">{{ card.label }}</span>
          <strong>{{ overview.state_counts?.[card.key] ?? 0 }}</strong>
        </article>
      </div>
      <div class="sv-groups">
        <table class="data-table">
          <thead>
            <tr><th>断面</th><th>深度层</th><th>目标物</th><th>样品数</th><th>可采信未检出</th><th>状态分布</th></tr>
          </thead>
          <tbody>
            <tr v-for="g in overview.groups" :key="g.key" :data-testid="`sv-group-${g.key}`">
              <td>{{ g.断面 }}</td>
              <td>{{ g.深度层 }}</td>
              <td>{{ g.目标物 }}</td>
              <td>{{ g.total }}</td>
              <td><strong :class="g.admissible ? 'text-ok' : ''">{{ g.admissible }}</strong></td>
              <td>
                <span v-for="(n, state) in g.states" :key="state" class="state-badge sv-mini" :class="stateClass(String(state))">
                  {{ state }} {{ n }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
    <p v-else class="muted">正在读取核验总览…</p>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { releaseApi } from '@/api/release'

const overview = ref<any>(null)
const error = ref('')

const countCards = [
  { key: '未采样', label: '未采样（无记录）', cls: 'st-none' },
  { key: '待实验', label: '待实验（不计零）', cls: 'st-pending' },
  { key: '有效未检出', label: '有效未检出（带检测限）', cls: 'st-ok' },
  { key: '未检出', label: '未检出（检测限无效）', cls: 'st-nd-no-lod' },
  { key: '检出', label: '检出', cls: 'st-detected' },
  { key: '超限', label: '超限', cls: 'st-over' },
]

function stateClass(state: string): string {
  if (state === '有效未检出') return 'st-ok'
  if (state === '超限') return 'st-over'
  if (state === '检出') return 'st-detected'
  if (state === '待实验') return 'st-pending'
  if (state === '未采样') return 'st-none'
  return 'st-nd-no-lod'
}

onMounted(async () => {
  try {
    overview.value = await releaseApi.overview()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '读取失败'
  }
})
</script>

<style scoped>
.sediment-verify-panel { background: linear-gradient(135deg, #f0fdf4 0%, #f7fffa 100%); border: 1px solid #bbf7d0; border-radius: 10px; padding: 14px 16px; margin-bottom: 16px; }
.sv-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.dash-title { margin: 0 0 4px; font-size: 15px; color: #14532d; border-bottom: 2px solid #22c55e; padding-bottom: 6px; display: inline-block; }
.sv-desc { margin: 6px 0 0; font-size: 12px; color: var(--muted); max-width: 760px; }
.sv-counts { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin: 12px 0; }
.sv-count { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; display: flex; flex-direction: column; gap: 2px; border-left: 4px solid #94a3b8; }
.sv-count.st-ok { border-left-color: #16a34a; }
.sv-count.st-over { border-left-color: #dc2626; }
.sv-count.st-detected { border-left-color: #ea580c; }
.sv-count.st-pending { border-left-color: #94a3b8; }
.sv-count.st-none { border-left-color: #cbd5e1; }
.sv-count.st-nd-no-lod { border-left-color: #d97706; }
.sv-count-label { font-size: 12px; color: var(--muted); }
.sv-count strong { font-size: 22px; }
.sv-groups { overflow-x: auto; }
.sv-mini { margin: 1px 2px; }
.text-ok { color: #15803d; }
.muted { color: var(--muted); font-size: 13px; }
.error-text { color: #b42318; font-size: 13px; }
.state-badge { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.st-ok { background: #dcfce7; color: #15803d; }
.st-over { background: #fee2e2; color: #b91c1c; }
.st-detected { background: #ffedd5; color: #c2410c; }
.st-pending { background: #e2e8f0; color: #475569; }
.st-none { background: #f1f5f9; color: #94a3b8; }
.st-nd-no-lod { background: #fef3c7; color: #b45309; }
</style>
