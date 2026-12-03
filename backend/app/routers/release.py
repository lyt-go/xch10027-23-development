"""沉积检出状态核验与解除关注工作流 API。

固定前缀 /api/release，必须在通用资源路由 /api/{module}/{entry_id} 之前注册，
否则两段式路径（如 /api/release/cases）会被动态资源路由按 entry_id:int 拦截。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.release import DEFAULT_CASE_CODE, release_workflow

router = APIRouter(prefix="/api/release", tags=["沉积检出核验与解除关注"])


class EvidencePayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    operator: str | None = None


class ReceiptPayload(BaseModel):
    report_nos: list[str] | None = None
    operator: str | None = None


class LiftApplicationPayload(BaseModel):
    depths: list[str] | None = None
    receipt_nos: list[str] | None = None
    applicant: str | None = None
    operator: str | None = None
    note: str | None = None


class ContinuationPayload(BaseModel):
    application_no: str | None = None
    case_code: str | None = DEFAULT_CASE_CODE
    decision: str = "narrow"  # narrow=缩小到仍有依据的深度；hold=整案留在核查中
    depths: list[str] | None = None
    receipt_no: str | None = None
    operator: str | None = None
    note: str | None = None
    recheck_owner: str | None = None


class SignPayload(BaseModel):
    signer: str | None = None
    conclusion: str | None = None


@router.get("/cases")
def list_cases() -> dict[str, Any]:
    """解除关注排查单列表（含各深度当前核验结论）。"""
    return {"ok": True, "cases": release_workflow.list_cases()}


@router.get("/overview")
def verification_overview() -> dict[str, Any]:
    """沉积物模块的检出状态三态核验总览（未采样/待实验/有效未检出/检出/超限）。"""
    return release_workflow.overview()


@router.get("/staff")
def staff_roster() -> dict[str, Any]:
    """核验、回执、续办、复检、签定各环节的真实责任人名册。"""
    return {"ok": True, "staff": release_workflow.staff()}


@router.get("/verification")
def verification_matrix(case_code: str = DEFAULT_CASE_CODE) -> dict[str, Any]:
    """单个排查单的断面×深度×目标物核验矩阵与跨断面同号对照记录。"""
    detail = release_workflow.case_detail(case_code)
    if detail is None:
        return {"ok": False, "message": f"未找到排查单 {case_code}"}
    return {"ok": True, "case_code": case_code,
            "verification": detail["verification"], "summary": detail["summary"]}


@router.get("/cases/{case_code}")
def case_detail(case_code: str) -> dict[str, Any]:
    """排查单详情：核验矩阵、证据版本链、回执、原申请、续办与复查指派。"""
    detail = release_workflow.case_detail(case_code)
    if detail is None:
        return {"ok": False, "message": f"未找到排查单 {case_code}"}
    return detail


@router.post("/evidence")
def register_evidence(payload: EvidencePayload) -> dict[str, Any]:
    """登记一份沉积检出/未检出报告；同 scope 补报自动形成新版本并保留旧版本。"""
    return release_workflow.register_evidence(payload.values, payload.operator)


@router.post("/cases/{case_code}/receipts")
def issue_receipts(case_code: str, payload: ReceiptPayload) -> dict[str, Any]:
    """值班员从污染源排查取得「解除关注用样本回执」。"""
    return release_workflow.issue_receipts(case_code, payload.report_nos, payload.operator)


@router.post("/cases/{case_code}/lift-applications")
def submit_lift_application(case_code: str, payload: LiftApplicationPayload) -> dict[str, Any]:
    """凭样本回执提交覆盖整个断面的解除关注申请（状态：已发出待签定）。"""
    return release_workflow.submit_lift_application(
        case_code, depths=payload.depths, receipt_nos=payload.receipt_nos,
        applicant=payload.applicant, operator=payload.operator, note=payload.note)


@router.post("/applications/{application_no}/continue")
def submit_continuation(application_no: str, payload: ContinuationPayload) -> dict[str, Any]:
    """从原解除申请单续办：narrow 缩小解除范围（浅层可先行划出）或 hold 整案留核查。"""
    return release_workflow.submit_continuation(
        application_no=application_no, case_code=payload.case_code,
        decision=payload.decision, depths=payload.depths, receipt_no=payload.receipt_no,
        operator=payload.operator, note=payload.note, recheck_owner=payload.recheck_owner)


@router.post("/applications/{application_no}/sign")
def sign_application(application_no: str, payload: SignPayload) -> dict[str, Any]:
    """解除签定（可选收尾）：签定后缩小范围内的划出工单正式退出关注。"""
    return release_workflow.sign_application(application_no, payload.signer, payload.conclusion)
