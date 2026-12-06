import { request } from './client'

/** 风险立项办理台使用的后端契约；所有写接口沿用 { ok, message } 约定。 */

export type RiskBasis = {
  risk_grade_id?: number
  事项编号?: string
  地块编号?: string
  污染物种类?: string
  适用区域?: string
  评级版本?: string
  风险等级?: string
  记录状态?: string
  评级人?: string
  评级日期?: string
  核准人?: string
  核准日期?: string
  凭据编号?: string
  [key: string]: unknown
}

export type RiskItem = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  关联地块: string
  污染物种类: string
  污染程度: string
  风险等级: string
  管控建议: string
  评级人: string
  评级日期: string
  备注说明: string
  事项编号?: string
  适用区域?: string
  评级版本?: string
  复核类型?: string
  核准人?: string
  核准日期?: string
  credential?: Credential | null
  case?: CaseSummary | null
}

export type Credential = {
  id: number
  凭据编号: string
  事项编号: string
  地块编号: string
  污染物种类: string
  适用区域: string
  来源评级记录id: number
  评级版本: string
  核准结论: string
  核准状态: string
  签发人: string
  签发日期: string
  凭据状态: string
  核销办理单号: string | null
  核销方案id: number | null
  核销时间: string | null
  备注说明?: string
  case?: CaseSummary | null
  plan?: { id: number; 方案编号: string; status: string } | null
}

export type CaseSummary = {
  id: number
  办理单号: string
  当前状态: string
  凭据编号: string
  关联方案id: number
  方案编号: string
  申请区域: string[]
  合办: boolean
}

export type CaseEvent = {
  时间: string
  操作人: string
  动作: string
  类型: string
  内容: string
}

export type ApprovalRound = {
  轮次: number
  类型: string
  区域?: string
  凭据编号?: string
  评级版本?: string
  区域版本?: Record<string, string>
  状态: string
  时间: string
  操作人?: string
  审批时间?: string
  审批人?: string
  审批意见?: string
  说明?: string
}

export type InitiationCase = CaseSummary & {
  受理时间: string
  最近更新时间: string
  事项编号: string
  污染物种类: string
  版本依据: Record<string, RiskBasis>
  合办版本依据: Record<string, RiskBasis>
  重复提交次数: number
  审批轮次: ApprovalRound[]
  事件: CaseEvent[]
  plan?: { id: number; 方案编号: string; status: string; 关联地块?: string; 适用区域?: string } | null
  window?: ApprovalWindow
}

export type WindowItem = {
  case_id: number
  case_no: string
  credential_code: string
  matter_no: string
  plot: string
  pollutant: string
  case_status: string
  plain_submit_scope: string[]
  applied_regions: string[]
  east_basis: RiskBasis | null
  west_review: RiskItem | null
  west_basis: RiskBasis | null
  east_ready: boolean
  east_effective: boolean
  combined: boolean
  combined_effective: boolean
  can_approve_east: boolean
  can_combine: boolean
  can_approve_combined: boolean
  available_actions: string[]
  verdict: string
}

export type ApprovalWindow = {
  generated_at: string
  items: WindowItem[]
  summary: Record<string, number>
}

export type TrackBundle = {
  ref: string
  found: boolean
  credential: Credential | null
  case: InitiationCase | null
  risk: RiskItem | null
  plan: Record<string, unknown> | null
  related_risks: RiskItem[]
  window: WindowItem | null
}

export type ApiEnvelope<T> = { ok: boolean; message: string } & T

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  const payload = await response.json().catch(() => null)
  if (!response.ok || payload === null) {
    throw new Error(payload?.message ?? `接口返回 ${response.status}`)
  }
  return payload as T
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const payload = await response.json().catch(() => null)
  if (!response.ok || payload === null) {
    throw new Error(payload?.message ?? `接口返回 ${response.status}`)
  }
  return payload as T
}

export function listRiskItems(params: Record<string, string> = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== ''))
  return getJson<{ ok: boolean; items: RiskItem[] }>(`/api/risk-initiation/items?${query}`)
}

export function listCredentials(params: Record<string, string> = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== ''))
  return getJson<{ ok: boolean; items: Credential[] }>(`/api/risk-initiation/credentials?${query}`)
}

export function issueCredential(riskGradeId: number, actor?: string) {
  return postJson<{ ok: boolean; message: string; credential: Credential }>(
    '/api/risk-initiation/credentials/issue',
    { risk_grade_id: riskGradeId, actor },
  )
}

export function submitCase(body: {
  credential_code: string
  actor?: string
  plan?: Record<string, string>
}) {
  return postJson<{
    ok: boolean
    message: string
    duplicated: boolean
    case: InitiationCase
    plan: Record<string, unknown> | null
    credential: Credential
  }>('/api/risk-initiation/cases/submit', body)
}

export function submitRecheck(body: Record<string, unknown>) {
  return postJson<{ ok: boolean; message: string; review: RiskItem }>(
    '/api/risk-initiation/reviews/recheck',
    body,
  )
}

export function listCases(params: Record<string, string> = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== ''))
  return getJson<{ ok: boolean; items: InitiationCase[] }>(`/api/risk-initiation/cases?${query}`)
}

export function trackRef(ref: string) {
  return getJson<{ ok: boolean; message: string; tracking: TrackBundle }>(
    `/api/risk-initiation/track?ref=${encodeURIComponent(ref)}`,
  )
}

export function approvalWindow() {
  return getJson<{ ok: boolean; message: string; window: ApprovalWindow }>(
    '/api/risk-initiation/approval-window',
  )
}

export function approveEast(caseNo: string, actor = '审批窗口') {
  return postJson<{ ok: boolean; message: string; case: InitiationCase; plan: unknown }>(
    `/api/risk-initiation/cases/${encodeURIComponent(caseNo)}/approve-east`,
    { actor },
  )
}

export function combineWest(caseNo: string, westRiskGradeId?: number, actor = '审批窗口') {
  return postJson<{ ok: boolean; message: string; case: InitiationCase; plan: unknown }>(
    `/api/risk-initiation/cases/${encodeURIComponent(caseNo)}/combine`,
    { actor, ...(westRiskGradeId ? { west_risk_grade_id: westRiskGradeId } : {}) },
  )
}

export function approveCombined(caseNo: string, actor = '审批窗口') {
  return postJson<{ ok: boolean; message: string; case: InitiationCase; plan: unknown }>(
    `/api/risk-initiation/cases/${encodeURIComponent(caseNo)}/approve-combined`,
    { actor },
  )
}
