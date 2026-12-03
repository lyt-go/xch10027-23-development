<template>
  <section class="release-banner" data-testid="release-case-banner">
    <header class="rb-head">
      <div>
        <h3 class="dash-title">沉积检出状态核验 · 解除关注回执</h3>
        <p class="rb-desc">
          沉积检测区分未采样 / 待实验 / 带有效检测限的未检出；解除凭据按断面、深度、目标物严格落位。
        </p>
      </div>
      <RouterLink class="btn primary" :to="`/release-review?case=${caseCode}`" data-testid="open-release-review">
        打开污染排查核验详情
      </RouterLink>
    </header>

    <p v-if="error" class="error-text">核验摘要暂时无法读取：{{ error }}</p>
    <div v-else-if="!detail" class="muted">正在读取 {{ caseCode }} 核验摘要…</div>

    <template v-else>
      <div class="rb-meta">
        <span><code>{{ detail.case['业务编号'] }}</code></span>
        <span>{{ detail.verification.section }} 断面 · {{ detail.verification.analyte }}</span>
        <span>{{ detail.case['排查区域'] }}</span>
        <span class="rb-status">{{ detail.case['解除关注状态'] || '尚未发起解除流程' }}</span>
      </div>

      <div class="rb-cells">
        <article v-for="cell in detail.verification.cells" :key="cell.深度层" class="rb-cell" :class="stateClass(cell.state)">
          <strong>{{ cell.深度层 }}</strong>
          <span class="state-badge" :class="stateClass(cell.state)">{{ cell.state }}</span>
          <small>{{ cell.current_report_no || '无报告' }}<template v-if="cell.current_version"> · {{ cell.current_version }}</template></small>
          <small v-if="cell.admissible">检测限 {{ cell.current?.检测限 }}</small>
        </article>
      </div>

      <div v-if="detail.verification.excluded_controls?.length" class="rb-controls">
        <span class="rb-control-warn">
          已排除 {{ detail.verification.excluded_controls.length }} 笔跨断面/同号记录：
          <template v-for="c in detail.verification.excluded_controls" :key="`${c.报告编号}-${c.断面}`">
            {{ c.断面 }}·{{ c.样品编号 }}（{{ c.核验状态 }}）；
          </template>
          不能用于解除 {{ caseCode }}
        </span>
      </div>

      <div v-if="detail.answers" class="rb-answers">
        <RouterLink v-if="detail.answers.shallow_carveout" class="rb-answer ok" :to="`/release-review?case=${caseCode}`">
          ① 浅层可先行划出（{{ detail.answers.shallow_carveout.carve_out_no }}）
        </RouterLink>
        <RouterLink v-if="detail.answers.original_application" class="rb-answer info" :to="`/release-review?case=${caseCode}`">
          ② 原单 {{ detail.answers.original_application.application_no }} 仍受理（{{ detail.answers.original_application.status }}）
        </RouterLink>
        <RouterLink v-if="detail.answers.deep_recheck" class="rb-answer warn" :to="`/release-review?case=${caseCode}`">
          ③ 深层复查：{{ detail.answers.deep_recheck.owner.name }}（{{ detail.answers.deep_recheck.owner.role }}）
        </RouterLink>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { releaseApi } from '@/api/release'

const props = withDefaults(defineProps<{ caseCode?: string }>(), { caseCode: 'pollution_p81' })
const detail = ref<any>(null)
const error = ref('')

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
    const data = await releaseApi.caseDetail(props.caseCode)
    if (data.ok) detail.value = data
    else error.value = data.message
  } catch (e) {
    error.value = e instanceof Error ? e.message : '读取失败'
  }
})
</script>

<style scoped>
.release-banner { background: linear-gradient(135deg, #eef6ff 0%, #f7fbff 100%); border: 1px solid #bdd7ee; border-radius: 10px; padding: 14px 16px; margin-bottom: 16px; }
.rb-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.dash-title { margin: 0 0 4px; font-size: 15px; color: #1a5276; border-bottom: 2px solid #3498db; padding-bottom: 6px; display: inline-block; }
.rb-desc { margin: 6px 0 0; font-size: 12px; color: var(--muted); max-width: 720px; }
.rb-meta { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 12px; color: #334155; margin: 10px 0; }
.rb-meta code { background: #e0ecff; padding: 1px 6px; border-radius: 4px; }
.rb-status { margin-left: auto; font-weight: 600; color: #1a5276; }
.rb-cells { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 8px; }
.rb-cell { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; display: flex; flex-direction: column; gap: 3px; font-size: 12px; border-left: 4px solid #94a3b8; }
.rb-cell.st-ok { border-left-color: #16a34a; }
.rb-cell.st-over { border-left-color: #dc2626; }
.rb-cell.st-detected { border-left-color: #ea580c; }
.rb-cell.st-pending { border-left-color: #94a3b8; }
.rb-cell.st-none { border-left-color: #cbd5e1; }
.rb-cell.st-nd-no-lod { border-left-color: #d97706; }
.rb-cell strong { font-size: 13px; }
.rb-cell small { color: var(--muted); word-break: break-all; }
.state-badge { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; width: fit-content; }
.st-ok { background: #dcfce7; color: #15803d; }
.st-over { background: #fee2e2; color: #b91c1c; }
.st-detected { background: #ffedd5; color: #c2410c; }
.st-pending { background: #e2e8f0; color: #475569; }
.st-none { background: #f1f5f9; color: #94a3b8; }
.st-nd-no-lod { background: #fef3c7; color: #b45309; }
.rb-controls { margin-top: 8px; font-size: 12px; }
.rb-control-warn { color: #b91c1c; background: #fef2f2; border: 1px solid #fecaca; border-radius: 6px; padding: 6px 10px; display: inline-block; }
.rb-answers { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.rb-answer { font-size: 12px; border-radius: 999px; padding: 5px 12px; text-decoration: none; border: 1px solid transparent; }
.rb-answer.ok { background: #dcfce7; color: #15803d; border-color: #86efac; }
.rb-answer.info { background: #dbeafe; color: #1d4ed8; border-color: #93c5fd; }
.rb-answer.warn { background: #ffedd5; color: #c2410c; border-color: #fdba74; }
.muted { color: var(--muted); font-size: 13px; }
.error-text { color: #b42318; font-size: 13px; }
</style>
