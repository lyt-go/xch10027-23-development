/** 沉积检出状态核验与解除关注工作流接口封装。 */
import { request } from './client'

async function post<T = any>(path: string, body: unknown): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

async function get<T = any>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) throw new Error(`接口返回 ${response.status}`)
  return (await response.json()) as T
}

export interface ReleaseCaseSummary {
  case_code: string
  pollution_id: number
  排查区域: string
  断面编号: string
  目标物: string
  status: string
  排查人员: string
  解除关注状态: string
  当前解除申请: string
  applications: number
  receipts: number
  continuations: number
  recheck_assignments: number
  releasable_depths: string[]
  blocked_depths: string[]
}

export const releaseApi = {
  listCases: () => get<{ ok: boolean; cases: ReleaseCaseSummary[] }>('/api/release/cases'),
  overview: () => get<any>('/api/release/overview'),
  staff: () => get<{ ok: boolean; staff: any[] }>('/api/release/staff'),
  verification: (caseCode: string) =>
    get<any>(`/api/release/verification?case_code=${encodeURIComponent(caseCode)}`),
  caseDetail: (caseCode: string) => get<any>(`/api/release/cases/${encodeURIComponent(caseCode)}`),
  registerEvidence: (values: Record<string, any>, operator?: string) =>
    post<any>('/api/release/evidence', { values, operator }),
  issueReceipts: (caseCode: string, reportNos?: string[], operator?: string) =>
    post<any>(`/api/release/cases/${encodeURIComponent(caseCode)}/receipts`,
      { report_nos: reportNos ?? null, operator }),
  submitLiftApplication: (
    caseCode: string,
    payload: { depths?: string[]; receipt_nos?: string[]; applicant?: string; operator?: string; note?: string } = {},
  ) => post<any>(`/api/release/cases/${encodeURIComponent(caseCode)}/lift-applications`, payload),
  continueApplication: (
    appNo: string,
    payload: {
      case_code?: string
      decision: 'narrow' | 'hold'
      depths?: string[]
      receipt_no?: string
      operator?: string
      note?: string
      recheck_owner?: string
    },
  ) => post<any>(`/api/release/applications/${encodeURIComponent(appNo)}/continue`, payload),
  signApplication: (appNo: string, signer?: string, conclusion?: string) =>
    post<any>(`/api/release/applications/${encodeURIComponent(appNo)}/sign`, { signer, conclusion }),
}
