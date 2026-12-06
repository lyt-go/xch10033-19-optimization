"""风险立项办理接口：稳定筛选、凭据签发/受理、西区复核、审批窗口与跨页追踪。

路由前缀 /api/risk-initiation，必须在通用 /api/{module} 资源路由之前注册，
避免 /cases、/track 等两段路径被通用路由的 {entry_id:int} 抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.services.risk_initiation import initiation_service

router = APIRouter(prefix="/api/risk-initiation", tags=["风险立项办理"])


class IssueCredentialBody(BaseModel):
    risk_grade_id: int
    actor: str | None = None


class SubmitCaseBody(BaseModel):
    credential_code: str
    actor: str | None = None
    # 正常办理（两个标签页）不传 scope；服务端始终以凭据核准的原区域为准。
    scope: list[str] | None = None
    plan: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class RecheckBody(BaseModel):
    事项编号: str | None = None
    地块编号: str | None = None
    污染物种类: str | None = None
    适用区域: str = "西区"
    污染程度: str | None = None
    风险等级: str = "高风险"
    评级人: str | None = None
    复核结论: str | None = None
    base_risk_grade_id: int | None = None
    actor: str | None = None


class CombineBody(BaseModel):
    west_risk_grade_id: int | None = None
    actor: str | None = None
    remark: str | None = None


def _ok(message: str, **data: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **data}


def _fail(message: str, **data: Any) -> dict[str, Any]:
    return {"ok": False, "message": message, **data}


@router.get("/items", summary="按地块/污染物/区域定位风险复核事项")
def list_items(
    plot: str | None = Query(default=None, description="地块编号，如 PLOT-001"),
    pollutant: str | None = Query(default=None, description="污染物，如 铅（与砷分开匹配）"),
    zone: str | None = Query(default=None, description="适用区域，如 东区/西区"),
):
    return {
        "ok": True,
        "items": initiation_service.list_items(plot=plot, pollutant=pollutant, zone=zone),
    }


@router.get("/credentials", summary="查询立项凭据及其核销状态")
def list_credentials(
    plot: str | None = Query(default=None),
    pollutant: str | None = Query(default=None),
):
    return {"ok": True, "items": initiation_service.list_credentials(plot=plot, pollutant=pollutant)}


@router.post("/credentials/issue", summary="对已核准评级事项签发立项凭据")
def issue_credential(body: IssueCredentialBody):
    credential, message = initiation_service.issue_credential_for_risk(
        body.risk_grade_id, body.actor
    )
    if credential is None:
        return _fail(message)
    return _ok(message, credential=credential)


@router.post("/cases/submit", summary="凭原凭据提交一次立项（重复提交幂等）")
def submit_case(body: SubmitCaseBody):
    payload = body.model_dump(exclude_none=True)
    data, message = initiation_service.submit_case(payload)
    if data is None:
        return _fail(message)
    return _ok(
        message,
        duplicated=bool(data.get("duplicated")),
        case=data.get("case"),
        plan=data.get("plan"),
        credential=data.get("credential"),
    )


@router.post("/reviews/recheck", summary="评级员提交西区风险更正复核（新版本/新适用范围）")
def submit_recheck(body: RecheckBody):
    review, message = initiation_service.submit_recheck(body.model_dump(exclude_none=True))
    if review is None:
        return _fail(message)
    return _ok(message, review=review)


@router.get("/cases", summary="查询立项办理单列表")
def list_cases(
    credential_code: str | None = Query(default=None),
    plot: str | None = Query(default=None),
    pollutant: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    return {
        "ok": True,
        "items": initiation_service.list_cases(
            credential_code=credential_code, plot=plot, pollutant=pollutant, status=status
        ),
    }


@router.get("/track", summary="从原选择追踪本次办理所处环节")
def track(ref: str = Query(..., description="凭据编号/办理单号/评级记录id/事项编号/方案号")):
    return _ok("追踪结果", tracking=initiation_service.track(ref))


@router.get("/approval-window", summary="审批窗口：东区可办性与东西区合办判断")
def approval_window():
    return _ok("审批窗口状态", window=initiation_service.approval_window())


@router.post("/cases/{case_no}/approve-east", summary="审批窗口办理东区独立立项")
def approve_east(case_no: str, body: CombineBody | None = None):
    actor = body.actor if body else None
    data, message = initiation_service.approve_east(case_no, actor)
    if data is None:
        return _fail(message)
    return _ok(message, case=data.get("case"), plan=data.get("plan"))


@router.post("/cases/{case_no}/combine", summary="沿用原编号合办东西两区（分区锁定复核版本）")
def combine_case(case_no: str, body: CombineBody | None = None):
    data, message = initiation_service.combine_west(case_no, body.model_dump() if body else {})
    if data is None:
        return _fail(message)
    return _ok(message, case=data.get("case"), plan=data.get("plan"))


@router.post("/cases/{case_no}/approve-combined", summary="核准东西区合办后续审批")
def approve_combined(case_no: str, body: CombineBody | None = None):
    actor = body.actor if body else None
    data, message = initiation_service.approve_combined(case_no, actor)
    if data is None:
        return _fail(message)
    return _ok(message, case=data.get("case"), plan=data.get("plan"))
