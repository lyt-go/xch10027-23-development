<template>
  <section class="page release-page" data-testid="release-review">
    <header class="page-head">
      <div>
        <h2>沉积检出状态核验 · 解除关注工作台</h2>
        <p class="page-desc">
          区分未采样、待实验与带有效检测限的未检出；凭据严格落在同一断面 / 深度 / 目标物。
          值班员凭样本回执办理污染源解除关注，排查员从原单续办缩小范围或整案留核查。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="run-scenario" type="button" :disabled="scenarioRunning" @click="runScenario">
          {{ scenarioRunning ? '演练执行中…' : '一键演练 pollution_p81 全流程' }}
        </button>
        <button class="btn" data-testid="reload-detail" type="button" @click="loadDetail">刷新核验</button>
      </div>
    </header>

    <!-- 排查单选择 -->
    <div class="case-bar">
      <span class="case-bar-label">排查单：</span>
      <button
        v-for="item in cases"
        :key="item.case_code"
        type="button"
        class="case-chip"
        :class="{ active: item.case_code === caseCode }"
        :data-testid="`case-chip-${item.case_code}`"
        @click="selectCase(item.case_code)"
      >
        <strong>{{ item.case_code }}</strong>
        <span>{{ item.断面编号 }} · {{ item.目标物 }}</span>
        <span class="case-chip-state">
          <em v-if="item.releasable_depths.length" class="ok">可解除：{{ item.releasable_depths.join('、') }}</em>
          <em v-if="item.blocked_depths.length" class="bad">待核查：{{ item.blocked_depths.join('、') }}</em>
        </span>
      </button>
      <input v-model="caseCodeInput" class="case-code-input" placeholder="输入业务编号，如 pollution_p81" @keyup.enter="selectCase(caseCodeInput)" />
      <button class="btn ghost" type="button" @click="selectCase(caseCodeInput)">打开</button>
    </div>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>
    <p v-if="loading" class="muted">正在读取核验数据…</p>

    <!-- 演练步骤 -->
    <div v-if="scenarioSteps.length" class="scenario-panel" data-testid="scenario-steps">
      <h3 class="dash-title">场景演练执行记录</h3>
      <ol class="scenario-steps">
        <li v-for="step in scenarioSteps" :key="step.key" :class="step.ok ? 'step-ok' : 'step-fail'">
          <span class="step-icon">{{ step.ok ? '✓' : '✕' }}</span>
          <span class="step-label">{{ step.label }}</span>
          <span class="step-detail">{{ step.detail }}</span>
        </li>
      </ol>
    </div>

    <template v-if="detail">
      <!-- 三个业务结论 -->
      <div v-if="answers" class="answer-grid" data-testid="answer-cards">
        <article class="answer-card answer-shallow">
          <span class="answer-kicker">结论① 浅层能否先退出关注</span>
          <strong class="answer-title">{{ answers.shallow_carveout?.can_exit_first ? '可以先行划出浅层' : '暂不能划出' }}</strong>
          <template v-if="answers.shallow_carveout">
            <span>划出工单：<code>{{ answers.shallow_carveout.carve_out_no }}</code></span>
            <span>依据报告：<code>{{ answers.shallow_carveout.basis_report_no }}</code>（{{ answers.shallow_carveout.basis_version }}，检测限 {{ answers.shallow_carveout.lod }}）</span>
            <span>回执：<code>{{ answers.shallow_carveout.receipt_no }}</code></span>
            <span class="answer-note">{{ answers.shallow_carveout.conclusion }}</span>
            <span class="badge badge-ok">{{ answers.shallow_carveout.status }}</span>
          </template>
        </article>
        <article class="answer-card answer-app">
          <span class="answer-kicker">结论② 原解除申请是否仍受理</span>
          <strong class="answer-title">仍受理 · {{ answers.original_application?.status }}</strong>
          <template v-if="answers.original_application">
            <span>原单：<code>{{ answers.original_application.application_no }}</code> ／ 受理状态：<code>{{ answers.original_application.accept_status }}</code></span>
            <span>续办单：<code>{{ answers.original_application.continuation_no }}</code>（挂接原单，不另立新单）</span>
            <span class="answer-note">{{ answers.original_application.message }}</span>
            <span class="badge badge-info">原单续办</span>
          </template>
        </article>
        <article class="answer-card answer-deep">
          <span class="answer-kicker">结论③ 深层由谁复查</span>
          <strong class="answer-title">{{ answers.deep_recheck?.owner?.name || '未指派' }} · {{ answers.deep_recheck?.owner?.role }}</strong>
          <template v-if="answers.deep_recheck">
            <span>复查工单：<code>{{ answers.deep_recheck.assignment_no }}</code>（{{ answers.deep_recheck.status }}）</span>
            <span>责任单位：{{ answers.deep_recheck.owner.unit }}</span>
            <span>工号 {{ answers.deep_recheck.owner.staff_id }} ／ 联系电话 {{ answers.deep_recheck.owner.contact }}</span>
            <span>据证版本：{{ answers.deep_recheck.evidence_versions.length }} 个（V1 未检出保留 · V2 超限现行）</span>
            <span class="answer-note">{{ answers.deep_recheck.reason }}</span>
            <span class="badge badge-warn">已指派待复查</span>
          </template>
          <template v-else-if="answers.case_hold">
            <span class="answer-note">{{ answers.case_hold.message }}</span>
          </template>
        </article>
      </div>

      <!-- 排查单摘要 -->
      <div class="case-summary">
        <div><span>排查业务编号</span><code>{{ detail.case['业务编号'] || caseCode }}</code></div>
        <div><span>排查区域</span>{{ detail.case['排查区域'] }}</div>
        <div><span>断面 / 目标物</span>{{ detail.verification.section }} ／ {{ detail.verification.analyte }}</div>
        <div><span>排查人员</span>{{ detail.case['排查人员'] }}（值班员 {{ detail.case['值班员'] || '何值岗' }}）</div>
        <div class="summary-wide"><span>当前解除状态</span><strong>{{ detail.case['解除关注状态'] || '尚未发起解除流程' }}</strong></div>
      </div>

      <!-- 核验矩阵 -->
      <h3 class="section-title">沉积检出状态核验矩阵（同一断面 · 深度 · 目标物）</h3>
      <div class="matrix-grid" data-testid="verify-matrix">
        <article v-for="cell in detail.verification.cells" :key="cell.深度层" class="matrix-cell" :class="stateClass(cell.state)">
          <header class="matrix-head">
            <strong>{{ cell.断面 }} · {{ cell.深度层 }}</strong>
            <span class="state-badge" :class="stateClass(cell.state)">{{ cell.state }}</span>
          </header>
          <div class="matrix-meta">目标物：{{ cell.目标物 }} ｜ 版本数：{{ cell.version_count }}</div>
          <p class="matrix-reason">{{ cell.reason }}</p>
          <div v-if="cell.current" class="matrix-current">
            <span>现行报告：<code>{{ cell.current_report_no }}</code>（{{ cell.current_version }}，{{ cell.current.版本状态 }}）</span>
            <span>检测限：{{ cell.current.检测限 || '—' }} ｜ 测定：{{ cell.current.测定值 || '—' }}</span>
          </div>
          <table class="version-table">
            <thead>
              <tr><th>报告/版本</th><th>核验</th><th>检测限</th><th>分析人/日期</th><th>结论与采样出处</th></tr>
            </thead>
            <tbody>
              <tr v-for="v in cell.versions" :key="v.报告编号" :class="{ superseded: v.版本状态 === '被新版本替代' }">
                <td>
                  <code>{{ v.报告编号 }}</code><br />
                  <small>{{ v.报告版本 }} · {{ v.版本状态 || '现行' }}</small>
                </td>
                <td><span class="state-badge small" :class="stateClass(v.核验状态)">{{ v.核验状态 }}</span></td>
                <td>{{ v.检测限 || '—' }}</td>
                <td>{{ v.分析人 || '—' }}<br /><small>{{ v.分析日期 || '' }} · {{ v.实验室 }}</small></td>
                <td>
                  <details>
                    <summary>查看结论 / 采样出处</summary>
                    <p class="version-conclusion">{{ v.分析结论 }}</p>
                    <ul class="provenance">
                      <li>样品编号：{{ v.采样出处.样品编号 || '—' }}</li>
                      <li>采样位置：{{ v.采样出处.采样位置 || '—' }}</li>
                      <li>采样人：{{ v.采样出处.采样人 || '—' }} ／ 日期：{{ v.采样出处.采样日期 || '—' }}</li>
                      <li>采样方式：{{ v.采样出处.采样方式 || '—' }}</li>
                    </ul>
                  </details>
                </td>
              </tr>
            </tbody>
          </table>
        </article>
      </div>

      <!-- 跨断面同号对照 -->
      <div v-if="detail.verification.excluded_controls?.length" class="control-panel" data-testid="excluded-controls">
        <h3 class="dash-title">跨断面 / 同号对照记录（一律不得采信）</h3>
        <article v-for="c in detail.verification.excluded_controls" :key="`${c.报告编号}-${c.断面}`" class="control-card">
          <div class="control-head">
            <strong>{{ c.断面 }} · {{ c.深度层 }} · {{ c.目标物 }}</strong>
            <span class="state-badge" :class="stateClass(c.核验状态)">{{ c.核验状态 }}</span>
            <span class="exclude-tag">已排除</span>
          </div>
          <p>样品编号：<code>{{ c.样品编号 || '—' }}</code> ｜ 报告：<code>{{ c.报告编号 }}</code>（{{ c.报告版本 }}）｜ 检测限：{{ c.检测限 || '—' }}</p>
          <p class="control-reason">排除原因：{{ c.reason }}</p>
        </article>
      </div>

      <!-- 工作流单据 -->
      <h3 class="section-title">解除关注单据与原单续办</h3>
      <div class="docs-grid">
        <section class="doc-column">
          <h4>原解除申请</h4>
          <article v-for="app in detail.workflow.applications" :key="app.doc_no" class="doc-card" data-testid="application-card">
            <div class="doc-head">
              <code>{{ app.doc_no }}</code>
              <span class="state-badge badge-info">{{ app.状态 }} / {{ app.受理状态 }}</span>
            </div>
            <p>{{ app.标题 }}</p>
            <p class="doc-line">范围：{{ app.申请范围.断面 }} 断面 {{ app.覆盖深度.join(' + ') }} ｜ 目标物 {{ app.申请范围.目标物 }}</p>
            <p class="doc-line">申请人：{{ app.申请人 }}（{{ app.申请时间 }}）｜ 签定人：{{ app.签定人 || '待指定' }}</p>
            <p class="doc-line">依据回执：
              <span v-for="r in app.依据回执" :key="r.doc_no" class="mini-tag">{{ r.doc_no }}（{{ r.深度层 }}·{{ r.签收值班员 }}）</span>
            </p>
            <p class="doc-line">续办：{{ app.续办状态 }}<span v-if="app.缩小后覆盖深度"> ｜ 缩小后覆盖：{{ app.缩小后覆盖深度.join('、') }}</span></p>
            <details>
              <summary>流转记录（{{ app.history?.length || 0 }}）</summary>
              <ul class="history-list">
                <li v-for="(h, i) in app.history" :key="i"><small>{{ h.at }}</small> — {{ h.action }}：{{ h.detail }}</li>
              </ul>
            </details>
          </article>
          <p v-if="!detail.workflow.applications.length" class="muted">尚未提交解除申请。</p>

          <h4>样本回执（值班员签发）</h4>
          <article v-for="r in detail.workflow.receipts" :key="r.doc_no" class="doc-card receipt-card">
            <div class="doc-head"><code>{{ r.doc_no }}</code><span class="badge badge-ok">{{ r.回执状态 }}</span></div>
            <p class="doc-line">{{ r.断面 }} · {{ r.深度层 }} · {{ r.目标物 }} ｜ 报告 <code>{{ r.报告编号 }}</code>（{{ r.报告版本 }}）</p>
            <p class="doc-line">核验：{{ r.核验状态 }} ｜ 检测限 {{ r.检测限 }} ｜ 结论：{{ r.检测结论 }}</p>
            <p class="doc-line">签收：{{ r.签收值班员 }}（{{ r.签收人工号 }}，{{ r.签收人角色 }}）｜ {{ r.issued_at }}</p>
          </article>
          <p v-if="!detail.workflow.receipts.length" class="muted">暂无回执。</p>
        </section>

        <section class="doc-column">
          <h4>续办请求（原单续办）</h4>
          <article v-for="c in detail.workflow.continuations" :key="c.doc_no" class="doc-card">
            <div class="doc-head">
              <code>{{ c.doc_no }}</code>
              <span class="badge" :class="c.decision === 'narrow' ? 'badge-ok' : 'badge-warn'">{{ c.请求类型 }}</span>
            </div>
            <p class="doc-line">挂接原单：<code>{{ c.application_no }}</code> ｜ 提交人：{{ c.提交人 }} ｜ {{ c.提交时间 }}</p>
            <p class="doc-line">保留/划出深度：{{ c.保留解除深度.join('、') || '无' }} ｜ 留核查：{{ c.留核查深度.join('、') || '无' }}</p>
            <p class="doc-line">所凭回执：<code>{{ c.所凭回执 || '—' }}</code></p>
            <p class="doc-note">{{ c.说明 }}</p>
          </article>
          <p v-if="!detail.workflow.continuations.length" class="muted">排查员尚未提交续办请求。</p>

          <h4>浅层划出工单</h4>
          <article v-for="carve in detail.workflow.carve_outs" :key="carve.doc_no" class="doc-card carve-card">
            <div class="doc-head"><code>{{ carve.doc_no }}</code><span class="badge badge-ok">{{ carve.状态 }}</span></div>
            <p class="doc-line">{{ carve.断面 }} · {{ carve.深度层 }} ｜ 依据 {{ carve.basis_report_no }}（{{ carve.basis_version }}，{{ carve.lod }}）</p>
            <p class="doc-note">{{ carve.结论 }}</p>
          </article>
          <p v-if="!detail.workflow.carve_outs.length" class="muted">暂无划出工单。</p>

          <h4>深层复查指派（真实负责人）</h4>
          <article v-for="a in detail.workflow.recheck_assignments" :key="a.doc_no" class="doc-card recheck-card" data-testid="recheck-assignment">
            <div class="doc-head"><code>{{ a.doc_no }}</code><span class="badge badge-warn">{{ a.状态 }}</span></div>
            <p class="doc-line">{{ a.断面 }} · {{ a.深度层 }} · {{ a.目标物 }}</p>
            <p class="doc-line owner-line">复查负责人：<strong>{{ a.复查负责人 }}</strong>（{{ a.负责人角色 }}）</p>
            <p class="doc-line">{{ a.所属单位 }} ｜ 工号 {{ a.负责人工号 }} ｜ {{ a.联系方式 }}</p>
            <p class="doc-note">{{ a.触发原因 }}</p>
            <p class="doc-line">{{ a.复查要求 }}</p>
            <details>
              <summary>回查据证版本（{{ a.据证版本.length }}）</summary>
              <ul class="version-trace">
                <li v-for="v in a.据证版本" :key="v.报告编号">
                  <code>{{ v.报告编号 }}</code>（{{ v.报告版本 }} · {{ v.版本状态 }}）— {{ v.核验状态 }}，检测限 {{ v.检测限 }}；{{ v.分析人 }} {{ v.分析日期 }}
                </li>
              </ul>
            </details>
          </article>
          <p v-if="!detail.workflow.recheck_assignments.length" class="muted">暂无复查指派。</p>
        </section>
      </div>

      <!-- 操作区 -->
      <h3 class="section-title">业务操作</h3>
      <div class="action-grid">
        <form class="action-card" data-testid="evidence-form" @submit.prevent="submitEvidence">
          <h4>登记沉积核验报告（新版本）</h4>
          <div class="form-grid">
            <label><span>报告编号 *</span><input v-model="evidenceForm.报告编号" data-testid="ev-report-no" placeholder="RPT-P81-T6-X-V1" required /></label>
            <label><span>样品编号</span><input v-model="evidenceForm.样品编号" /></label>
            <label><span>断面编号</span><input v-model="evidenceForm.断面编号" placeholder="T6" /></label>
            <label><span>深度层</span>
              <select v-model="evidenceForm.深度层"><option value="">未分层</option><option>浅层</option><option>深层</option></select>
            </label>
            <label><span>目标物</span><input v-model="evidenceForm.目标物" placeholder="镉(Cd)" /></label>
            <label><span>检出状态</span>
              <select v-model="evidenceForm.检出状态">
                <option value="">未录入</option><option>未检出</option><option>检出</option><option>超限</option><option>待实验</option>
              </select>
            </label>
            <label><span>检测限（含单位）</span><input v-model="evidenceForm.检测限" placeholder="0.02 mg/kg" /></label>
            <label><span>检测限数值</span><input v-model="evidenceForm.检测限数值" placeholder="0.02" /></label>
            <label><span>测定值</span><input v-model="evidenceForm.测定值" placeholder="<0.02 mg/kg 或 0.46 mg/kg" /></label>
            <label><span>报告版本</span><input v-model="evidenceForm.报告版本" placeholder="V1" /></label>
            <label><span>实验室</span><input v-model="evidenceForm.实验室" /></label>
            <label><span>分析人</span><input v-model="evidenceForm.分析人" /></label>
            <label><span>采样人</span><input v-model="evidenceForm.采样人" /></label>
            <label><span>采样日期</span><input v-model="evidenceForm.采样日期" type="date" /></label>
            <label class="span-2"><span>采样位置 / 方式</span><input v-model="evidenceForm.采样位置" placeholder="点位坐标" /><input v-model="evidenceForm.采样方式" placeholder="采样方式" /></label>
            <label class="span-2"><span>检测结论</span><textarea v-model="evidenceForm.分析结论" rows="2"></textarea></label>
          </div>
          <div class="page-actions">
            <button class="btn primary" type="submit" :disabled="evidenceSubmitting">{{ evidenceSubmitting ? '提交中…' : '登记并核验' }}</button>
            <span v-if="evidenceMessage" class="form-message" :class="{ bad: !evidenceOk }">{{ evidenceMessage }}</span>
          </div>
        </form>

        <form class="action-card" data-testid="continuation-form" @submit.prevent="submitContinuation">
          <h4>按样本回执提交原单续办</h4>
          <label class="block-field"><span>原解除申请单</span>
            <select v-model="contForm.applicationNo" data-testid="cont-app-no">
              <option v-for="app in detail.workflow.applications" :key="app.doc_no" :value="app.doc_no">{{ app.doc_no }}（{{ app.状态 }}）</option>
            </select>
          </label>
          <fieldset class="decision-field">
            <legend>续办决定</legend>
            <label><input type="radio" value="narrow" v-model="contForm.decision" /> 缩小到仍有依据的深度（浅层先行退出）</label>
            <label><input type="radio" value="hold" v-model="contForm.decision" /> 整案留在核查中</label>
          </fieldset>
          <div class="depth-checks">
            <label v-for="cell in detail.verification.cells" :key="cell.深度层" class="depth-check" :class="{ disabled: !cell.admissible }">
              <input type="checkbox" :value="cell.深度层" v-model="contForm.depths" :disabled="contForm.decision === 'narrow' && !cell.admissible" />
              {{ cell.深度层 }}
              <span class="state-badge small" :class="stateClass(cell.state)">{{ cell.state }}</span>
            </label>
          </div>
          <label class="block-field"><span>所凭样本回执</span>
            <select v-model="contForm.receiptNo">
              <option value="">不指定（按深度自动匹配）</option>
              <option v-for="r in detail.workflow.receipts" :key="r.doc_no" :value="r.doc_no">{{ r.doc_no }}（{{ r.深度层 }}·{{ r.报告编号 }}）</option>
            </select>
          </label>
          <label class="block-field"><span>提交排查员</span><input v-model="contForm.operator" placeholder="江环保" /></label>
          <label class="block-field"><span>续办说明</span><textarea v-model="contForm.note" rows="3" placeholder="重新打开污染排查详情页，按解除关注用样本回执提交续办请求…"></textarea></label>
          <div class="page-actions">
            <button class="btn primary" type="submit" :disabled="contSubmitting || !contForm.applicationNo" data-testid="submit-continuation">
              {{ contSubmitting ? '提交中…' : '提交续办请求' }}
            </button>
            <button class="btn" type="button" @click="issueCurrentReceipts">签发当前有效回执</button>
            <button class="btn" type="button" @click="submitWholeApplication">提交整断面解除申请</button>
          </div>
          <span v-if="contMessage" class="form-message" :class="{ bad: !contOk }" data-testid="cont-message">{{ contMessage }}</span>
        </form>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { releaseApi, type ReleaseCaseSummary } from '@/api/release'
import { runPollutionP81Scenario, type ScenarioStep } from '@/api/scenario'

const route = useRoute()
const caseCode = ref<string>((route.query.case as string) || 'pollution_p81')
const caseCodeInput = ref(caseCode.value)
const cases = ref<ReleaseCaseSummary[]>([])
const detail = ref<any>(null)
const loading = ref(false)
const errorMessage = ref('')

const scenarioRunning = ref(false)
const scenarioSteps = ref<ScenarioStep[]>([])

const evidenceSubmitting = ref(false)
const evidenceMessage = ref('')
const evidenceOk = ref(true)
const evidenceForm = reactive<Record<string, string>>({
  报告编号: '', 样品编号: '', 断面编号: 'T6', 深度层: '浅层', 目标物: '镉(Cd)',
  检出状态: '未检出', 检测限: '', 检测限数值: '', 测定值: '', 报告版本: 'V1',
  实验室: '', 分析人: '', 采样人: '', 采样日期: '', 采样位置: '', 采样方式: '', 分析结论: '',
})

const contSubmitting = ref(false)
const contMessage = ref('')
const contOk = ref(true)
const contForm = reactive({
  applicationNo: 'APP-P81-T6-001',
  decision: 'narrow' as 'narrow' | 'hold',
  depths: ['浅层'] as string[],
  receiptNo: 'RCV-P81-S-V1',
  operator: '江环保',
  note: '',
})

const answers = computed(() => detail.value?.answers ?? null)

function stateClass(state: string): string {
  if (state === '有效未检出') return 'st-ok'
  if (state === '超限') return 'st-over'
  if (state === '检出') return 'st-detected'
  if (state === '待实验') return 'st-pending'
  if (state === '未采样') return 'st-none'
  return 'st-nd-no-lod'
}

async function loadCases() {
  try {
    const res = await releaseApi.listCases()
    cases.value = res.cases ?? []
    if (!cases.value.some((c) => c.case_code === caseCode.value) && cases.value.length) {
      caseCode.value = cases.value[0].case_code
      caseCodeInput.value = caseCode.value
    }
  } catch {
    /* 列表可选 */
  }
}

async function loadDetail() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await releaseApi.caseDetail(caseCode.value)
    if (!data.ok) throw new Error(data.message || '排查单不存在')
    detail.value = data
    const apps = data.workflow?.applications ?? []
    if (apps.length && !apps.some((a: any) => a.doc_no === contForm.applicationNo)) {
      contForm.applicationNo = apps[apps.length - 1].doc_no
    }
    const shallowReceipt = (data.workflow?.receipts ?? []).find((r: any) => r.深度层 === '浅层')
    if (shallowReceipt && !contForm.receiptNo) contForm.receiptNo = shallowReceipt.doc_no
  } catch (error) {
    detail.value = null
    errorMessage.value = error instanceof Error ? error.message : '核验数据读取失败'
  } finally {
    loading.value = false
  }
}

function selectCase(code: string) {
  const normalized = (code || '').trim()
  if (!normalized) return
  caseCode.value = normalized
  caseCodeInput.value = normalized
  void loadDetail()
}

async function runScenario() {
  scenarioRunning.value = true
  scenarioSteps.value = []
  errorMessage.value = ''
  try {
    const { detail: d, steps } = await runPollutionP81Scenario((step) => {
      scenarioSteps.value = [...scenarioSteps.value, step]
    })
    scenarioSteps.value = steps
    detail.value = d
    caseCode.value = d.case_code || 'pollution_p81'
    caseCodeInput.value = caseCode.value
    await loadCases()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '场景演练失败'
  } finally {
    scenarioRunning.value = false
  }
}

async function submitEvidence() {
  evidenceSubmitting.value = true
  evidenceMessage.value = ''
  try {
    const values: Record<string, string> = { ...evidenceForm }
    const res = await releaseApi.registerEvidence(values, evidenceForm.分析人 || '值班员')
    evidenceOk.value = res.ok !== false
    evidenceMessage.value = res.message || (res.ok ? '登记成功' : '登记失败')
    if (res.ok) await loadDetail()
  } catch (error) {
    evidenceOk.value = false
    evidenceMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    evidenceSubmitting.value = false
  }
}

async function submitContinuation() {
  contSubmitting.value = true
  contMessage.value = ''
  try {
    const res = await releaseApi.continueApplication(contForm.applicationNo, {
      case_code: caseCode.value,
      decision: contForm.decision,
      depths: contForm.decision === 'narrow' ? contForm.depths : [],
      receipt_no: contForm.receiptNo || undefined,
      operator: contForm.operator || undefined,
      note: contForm.note || undefined,
    })
    contOk.value = res.ok !== false
    contMessage.value = res.message || (res.ok ? '续办已受理' : '续办失败')
    if (res.ok) await loadDetail()
  } catch (error) {
    contOk.value = false
    contMessage.value = error instanceof Error ? error.message : '续办提交失败'
  } finally {
    contSubmitting.value = false
  }
}

async function issueCurrentReceipts() {
  contMessage.value = ''
  const res = await releaseApi.issueReceipts(caseCode.value, undefined, contForm.operator || '何值岗')
  contOk.value = res.ok !== false
  contMessage.value = res.message
  if (res.ok) await loadDetail()
}

async function submitWholeApplication() {
  contMessage.value = ''
  const res = await releaseApi.submitLiftApplication(caseCode.value, { operator: contForm.operator || '江环保' })
  contOk.value = res.ok !== false
  contMessage.value = res.message
  if (res.ok) await loadDetail()
}

onMounted(async () => {
  await loadCases()
  await loadDetail()
})
</script>

<style scoped>
.case-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 14px; }
.case-bar-label { font-size: 13px; color: var(--muted); }
.case-chip { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; border: 1px solid var(--border); background: #f8fafc; border-radius: 8px; padding: 6px 10px; cursor: pointer; font-size: 12px; }
.case-chip.active { border-color: var(--brand); background: #e8f4fd; box-shadow: 0 0 0 1px var(--brand) inset; }
.case-chip strong { font-size: 13px; color: #1a5276; }
.case-chip span { color: var(--muted); }
.case-chip-state { display: flex; gap: 6px; }
.case-chip-state em { font-style: normal; font-size: 11px; }
.case-chip-state .ok { color: #15803d; }
.case-chip-state .bad { color: #b42318; }
.case-code-input { border: 1px solid var(--border); border-radius: 6px; padding: 6px 10px; font-size: 13px; min-width: 200px; }
.muted { color: var(--muted); font-size: 13px; }
.scenario-panel { background: #f0f9ff; border: 1px solid #bdd7ee; border-radius: 8px; padding: 12px 16px; margin-bottom: 14px; }
.scenario-steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 6px; }
.scenario-steps li { display: flex; gap: 8px; align-items: baseline; font-size: 12px; background: #fff; border-radius: 6px; padding: 6px 8px; border-left: 3px solid #22c55e; }
.scenario-steps li.step-fail { border-left-color: #ef4444; }
.step-icon { font-weight: 700; }
.step-ok .step-icon { color: #16a34a; }
.step-fail .step-icon { color: #dc2626; }
.step-label { font-weight: 600; white-space: nowrap; }
.step-detail { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.answer-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; margin-bottom: 16px; }
.answer-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; }
.answer-card code { background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 12px; }
.answer-shallow { border-top: 4px solid #16a34a; }
.answer-app { border-top: 4px solid #1f6feb; }
.answer-deep { border-top: 4px solid #ea580c; }
.answer-kicker { font-size: 12px; color: var(--muted); }
.answer-title { font-size: 17px; color: #101828; }
.answer-note { color: #475569; font-size: 12px; line-height: 1.5; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; width: fit-content; }
.badge-ok { background: #dcfce7; color: #15803d; }
.badge-info { background: #dbeafe; color: #1d4ed8; }
.badge-warn { background: #ffedd5; color: #c2410c; }
.case-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px 16px; background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px 16px; margin-bottom: 18px; font-size: 13px; }
.case-summary div { display: flex; flex-direction: column; gap: 2px; }
.case-summary span { font-size: 12px; color: var(--muted); }
.case-summary .summary-wide { grid-column: 1 / -1; }
.section-title { font-size: 15px; color: #1a5276; border-left: 4px solid #3498db; padding-left: 8px; margin: 20px 0 10px; }
.matrix-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 12px; }
.matrix-cell { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 12px; }
.matrix-cell.st-ok { border-top: 4px solid #16a34a; }
.matrix-cell.st-over { border-top: 4px solid #dc2626; }
.matrix-cell.st-detected { border-top: 4px solid #ea580c; }
.matrix-cell.st-pending { border-top: 4px solid #94a3b8; }
.matrix-cell.st-none { border-top: 4px solid #cbd5e1; }
.matrix-cell.st-nd-no-lod { border-top: 4px solid #d97706; }
.matrix-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.matrix-meta { font-size: 12px; color: var(--muted); }
.matrix-reason { font-size: 12px; color: #475569; margin: 6px 0; }
.matrix-current { display: flex; flex-direction: column; gap: 2px; font-size: 12px; background: #f8fafc; border-radius: 6px; padding: 6px 8px; margin-bottom: 8px; }
.state-badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.state-badge.small { font-size: 10px; padding: 1px 6px; }
.st-ok { background: #dcfce7; color: #15803d; }
.st-over { background: #fee2e2; color: #b91c1c; }
.st-detected { background: #ffedd5; color: #c2410c; }
.st-pending { background: #e2e8f0; color: #475569; }
.st-none { background: #f1f5f9; color: #94a3b8; }
.st-nd-no-lod { background: #fef3c7; color: #b45309; }
.version-table { width: 100%; border-collapse: collapse; margin-top: 6px; }
.version-table th, .version-table td { border: 1px solid #e5e7eb; padding: 6px 8px; font-size: 11px; text-align: left; vertical-align: top; }
.version-table th { background: #f8fafc; color: #475569; }
.version-table tr.superseded td { background: #fafafa; color: #6b7280; }
.version-table code, .doc-card code, .control-card code { font-size: 11px; background: #f1f5f9; padding: 0 4px; border-radius: 3px; }
.version-conclusion { margin: 4px 0; line-height: 1.5; }
.provenance { margin: 4px 0; padding-left: 16px; line-height: 1.6; }
.control-panel { background: #fef2f2; border: 1px solid #fecaca; border-radius: 10px; padding: 12px 16px; margin-top: 14px; }
.control-card { background: #fff; border: 1px solid #fecaca; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px; font-size: 12px; }
.control-head { display: flex; gap: 8px; align-items: center; margin-bottom: 4px; }
.exclude-tag { margin-left: auto; background: #b91c1c; color: #fff; font-size: 11px; padding: 2px 8px; border-radius: 999px; }
.control-reason { color: #b91c1c; font-weight: 600; margin: 4px 0 0; }
.docs-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 14px; }
.doc-column h4 { font-size: 14px; color: #334155; margin: 14px 0 8px; border-bottom: 1px dashed #cbd5e1; padding-bottom: 4px; }
.doc-card { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; font-size: 12px; line-height: 1.6; }
.doc-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 4px; }
.doc-line { margin: 2px 0; }
.doc-note { color: #475569; background: #f8fafc; border-radius: 6px; padding: 6px 8px; margin: 6px 0; }
.mini-tag { display: inline-block; background: #e8f4fd; color: #1d4ed8; border-radius: 4px; padding: 0 6px; margin: 1px 2px; font-size: 11px; }
.history-list, .version-trace { margin: 4px 0; padding-left: 18px; }
.history-list li, .version-trace li { margin: 2px 0; }
.owner-line strong { color: #c2410c; font-size: 14px; }
.action-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; }
.action-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
.action-card h4 { margin: 0 0 10px; font-size: 14px; color: #1a5276; }
.form-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 10px; }
.form-grid label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; color: var(--muted); }
.form-grid input, .form-grid select, .form-grid textarea, .block-field input, .block-field textarea, .block-field select { border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; font-size: 13px; font-family: inherit; }
.form-grid .span-2 { grid-column: 1 / -1; }
.form-grid .span-2 input { margin-bottom: 6px; }
.block-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); margin-bottom: 10px; }
.decision-field { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; margin: 0 0 10px; font-size: 13px; display: flex; flex-direction: column; gap: 6px; }
.decision-field legend { font-size: 12px; color: var(--muted); padding: 0 4px; }
.depth-checks { display: flex; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.depth-check { display: flex; align-items: center; gap: 6px; font-size: 13px; border: 1px solid var(--border); border-radius: 999px; padding: 4px 12px; cursor: pointer; }
.depth-check.disabled { opacity: 0.55; cursor: not-allowed; }
.form-message { font-size: 12px; color: #15803d; align-self: center; }
.form-message.bad { color: #b42318; }
</style>
