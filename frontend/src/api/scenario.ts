/**
 * pollution_p81 / T6 断面场景的前端编排：与 backend/scripts/scenario_walkthrough.py
 * 使用完全相同的业务载荷，便于在界面上一键演练「报有效未检出 → 整断面申请 →
 * 邻断面同号对照 → 深层超限补报 → 原单续办缩小浅层」全过程。
 * 所有接口按业务编号/原单内容幂等，可重复点击。
 */
import { releaseApi } from './release'

export const P81 = {
  caseCode: 'pollution_p81',
  appNo: 'APP-P81-T6-001',
  shallowReport: 'RPT-P81-T6-S-V1',
  deepV1Report: 'RPT-P81-T6-D-V1',
  deepV2Report: 'RPT-P81-T6-D-V2',
  t7ControlReport: 'RPT-P81-T7-D-V1',
  shallowReceipt: 'RCV-P81-S-V1',
}

const baseEvidence = {
  case_code: P81.caseCode,
  断面编号: 'T6',
  目标物: '镉(Cd)',
  实验室: '国家海洋环境监测中心沉积物实验室',
  分析人: '吴地质',
  分析日期: '2026-11-25',
  采样人: '周沉积',
  采样日期: '2026-11-20',
}

export interface ScenarioStep {
  key: string
  label: string
  ok: boolean
  detail?: string
}

export async function runPollutionP81Scenario(
  onStep?: (step: ScenarioStep) => void,
): Promise<{ detail: any; steps: ScenarioStep[] }> {
  const steps: ScenarioStep[] = []
  const emit = (key: string, label: string, result: any) => {
    const ok = result?.ok !== false
    steps.push({ key, label, ok, detail: result?.message })
    onStep?.({ key, label, ok, detail: result?.message })
  }

  // 1. T6 浅层有效未检出 V1
  emit('shallow-v1', '登记 T6 浅层有效未检出 V1', await releaseApi.registerEvidence({
    ...baseEvidence,
    采样站点: 'T6断面', 采样深度: '0-10cm', 粒度组成: '粉砂质泥',
    深度层: '浅层', 样品编号: 'P81-T6-S1',
    检出状态: '未检出', 检测限: '0.02 mg/kg', 检测限数值: '0.02', 检测限单位: 'mg/kg',
    测定值: '<0.02 mg/kg', 报告编号: P81.shallowReport, 报告版本: 'V1',
    采样位置: 'T6-S点位 35.62N,120.45E', 采样方式: '箱式采泥器0.1m²',
    分析结论: '浅层镉未检出，低于方法检出限0.02mg/kg，符合解除关注凭据要求',
  }, '周沉积'))

  // 2. T6 深层有效未检出 V1
  emit('deep-v1', '登记 T6 深层有效未检出 V1', await releaseApi.registerEvidence({
    ...baseEvidence,
    采样站点: 'T6断面', 采样深度: '30-50cm', 粒度组成: '黏质粉砂',
    深度层: '深层', 样品编号: 'P81-T6-D1',
    检出状态: '未检出', 检测限: '0.03 mg/kg', 检测限数值: '0.03', 检测限单位: 'mg/kg',
    测定值: '<0.03 mg/kg', 报告编号: P81.deepV1Report, 报告版本: 'V1',
    分析日期: '2026-11-26',
    采样位置: 'T6-D柱状点位 35.60N,120.47E', 采样方式: '柱状采样器',
    分析结论: '深层镉未检出，低于方法检出限0.03mg/kg，合规',
  }, '周沉积'))

  // 3. 邻断面 T7 同号未检出对照
  emit('t7-control', '登记邻断面 T7 同号未检出对照', await releaseApi.registerEvidence({
    ...baseEvidence,
    采样站点: 'T7邻断面', 采样深度: '30-50cm',
    断面编号: 'T7', 深度层: '深层', 样品编号: 'P81-T6-D1',
    检出状态: '未检出', 检测限: '0.03 mg/kg', 检测限数值: '0.03', 检测限单位: 'mg/kg',
    测定值: '<0.03 mg/kg', 报告编号: P81.t7ControlReport, 报告版本: 'V1',
    实验室: '某地方监测实验室', 分析人: '钱复测', 分析日期: '2026-11-27',
    采样位置: 'T7邻断面点位',
    备注说明: '邻断面同号未检出对照：编号相同但断面不同，不得拿来解除 pollution_p81',
  }, '周沉积'))

  // 4. 值班员针对两份 V1 凭据签发回执
  emit('receipts', '值班员签发浅/深样本回执',
    await releaseApi.issueReceipts(P81.caseCode, [P81.shallowReport, P81.deepV1Report], '何值岗'))

  // 5. 提交整个 T6 断面解除申请
  emit('lift-app', '提交 T6 整断面解除关注申请',
    await releaseApi.submitLiftApplication(P81.caseCode, {
      operator: '江环保',
      note: 'T6浅层、深层均为带有效检测限的合规未检出，申请解除整个断面关注',
    }))

  // 6. 实验室补报同一深层超限复测 V2
  emit('deep-v2', '补报 T6 深层超限复测 V2', await releaseApi.registerEvidence({
    ...baseEvidence,
    采样站点: 'T6断面', 采样深度: '30-50cm', 粒度组成: '黏质粉砂',
    深度层: '深层', 样品编号: 'P81-T6-D1-RT',
    检出状态: '超限', 检测限: '0.03 mg/kg', 检测限数值: '0.03', 检测限单位: 'mg/kg',
    测定值: '0.46 mg/kg（管控限0.30 mg/kg）', 报告编号: P81.deepV2Report, 报告版本: 'V2',
    分析人: '钱复测', 分析日期: '2026-12-02',
    采样位置: 'T6-D柱状点位 35.60N,120.47E', 采样人: '周沉积', 采样日期: '2026-11-28',
    采样方式: '柱状采样器复测',
    分析结论: '深层镉复测0.46mg/kg，超过排查管控限0.30mg/kg，判定超限；与V1未检出形成不同版本',
  }, '实验室补报'))

  // 7. 从原单续办，缩小到浅层
  emit('continue', '从原单续办：缩小范围至浅层',
    await releaseApi.continueApplication(P81.appNo, {
      case_code: P81.caseCode,
      decision: 'narrow',
      depths: ['浅层'],
      receipt_no: P81.shallowReceipt,
      operator: '江环保',
      note: '重新打开污染排查详情页，按解除关注用样本回执提交续办：浅层凭据仍有效先划出；深层接受超限复测，转真正负责人员复查',
    }))

  const detail = await releaseApi.caseDetail(P81.caseCode)
  return { detail, steps }
}
