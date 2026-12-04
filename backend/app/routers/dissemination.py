"""预警传播采用 × 印发协调专用接口。

通用资源路由（/api/{module}）负责各新模块的清单/登记/动作；
本路由提供按业务编号驱动的规定流程接口与回查/核定视图，所有业务规则
仍由 ``app.services.dissemination.coordinator`` 承载。

注意：本路由在 ``routers/__init__.py`` 中先于 resource 注册，
因此 /api/dissemination/... 的多段路径不会被 /api/{module}/{entry_id} 抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.schemas import ActionResult
from app.services.dissemination import (
    DEFAULT_WARNING,
    DisseminationError,
    coordinator,
)

router = APIRouter(prefix="/api/dissemination", tags=["预警传播采用协调"])


class CoordinatePayload(BaseModel):
    operator: str | None = None
    operated_at: str | None = None
    recipient: str | None = None
    code: str | None = None
    values: dict[str, Any] = Field(default_factory=dict)


def fail(exc: DisseminationError) -> ActionResult:
    # 与通用动作接口一致：业务规则失败返回 200 + ok=false，消息可直接展示/断言。
    return ActionResult(ok=False, message=str(exc))


@router.get("/scenario")
def scenario(warning: str = DEFAULT_WARNING) -> dict[str, Any]:
    """EW-531 场景完整状态：预警版本、补报、采用单、印发单、台账、事件、队列、核定。"""
    return coordinator.scenario_overview(warning)


@router.get("/trace/{warning_code}")
def trace(warning_code: str) -> dict[str, Any]:
    """按原刊发范围、预警版本、时间回查（含已撤销地区的历史记录）。"""
    return coordinator.trace(warning_code)


@router.get("/print-queue")
def print_queue() -> dict[str, Any]:
    """印发席当班产能与下一班可再办队列。"""
    return coordinator.print_queue()


@router.get("/settlement/{warning_code}")
def get_settlement(warning_code: str) -> dict[str, Any]:
    overview = coordinator.scenario_overview(warning_code)
    if overview["settlement"] is None:
        return {"ok": False, "message": f"{warning_code} 尚未生成本轮核定单", "settlement": None}
    return {"ok": True, "settlement": overview["settlement"]}


@router.post("/print-orders/{code}/claim", response_model=ActionResult)
def claim_order(code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    try:
        entry, message = coordinator.claim_order(
            code, operator=payload.operator, at=payload.operated_at
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/supplements/{code}/apply", response_model=ActionResult)
def apply_supplement(code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    try:
        result, message = coordinator.apply_supplement(
            code, operator=payload.operator, at=payload.operated_at
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=result.get("warning"))


@router.post("/adoptions/review", response_model=ActionResult)
def review_adoption(payload: CoordinatePayload) -> ActionResult:
    """复核并保存预警传播采用单。

    - body.code 传已有采用单号：重新复核；
    - body.values 传新采用单字段：登记前强制资格/警次一致性校验；
    - 两者都不传：确保 EW-531 河东 v2 采用单 AD-531-2。
    """
    try:
        entry, message = coordinator.review_adoption(
            code=payload.code,
            values=payload.values or None,
            operator=payload.operator,
            at=payload.operated_at,
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/print-orders/{code}/preempt", response_model=ActionResult)
def preempt_order(code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    try:
        entry, message = coordinator.preempt_order(
            code, operator=payload.operator, at=payload.operated_at
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/print-orders/{code}/rework", response_model=ActionResult)
def rework_order(code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    rework_code = (payload.values or {}).get("rework_code") or payload.code
    try:
        entry, message = coordinator.create_rework(
            code,
            rework_code=rework_code if isinstance(rework_code, str) else None,
            operator=payload.operator,
            at=payload.operated_at,
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/print-orders/{code}/deliver", response_model=ActionResult)
def deliver_order(code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    try:
        entry, message = coordinator.deliver_order(
            code,
            recipient=payload.recipient,
            operator=payload.operator,
            at=payload.operated_at,
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/print-orders/{code}/retain-old", response_model=ActionResult)
def retain_old(code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    try:
        entry, message = coordinator.retain_old_pages(
            code, operator=payload.operator, at=payload.operated_at
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(ok=True, message=message, entry=entry)


@router.post("/settle/{warning_code}", response_model=ActionResult)
def settle(warning_code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    payload = payload or CoordinatePayload()
    try:
        entry = coordinator.settle(
            warning_code, operator=payload.operator, at=payload.operated_at
        )
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(
        ok=True,
        message=f"本轮核定单 {entry.get('核定单号')} 已保存：注明仅能向"
        f"「{entry.get('最终分发区域')}」分发的原因与后续安排",
        entry=entry,
    )


@router.post("/resolve/{warning_code}", response_model=ActionResult)
def resolve(warning_code: str, payload: CoordinatePayload | None = None) -> ActionResult:
    """按规定顺序一键执行：领 ED-141 → 撤河西 → 河东采用单 → 小册抢占 →
    ED-141 河东返工 → 交付村委台账 → 旧页留存 → 本轮核定。全程幂等。"""
    payload = payload or CoordinatePayload()
    if warning_code != DEFAULT_WARNING:
        # 目前规定流程针对 EW-531 场景；其他警次给出明确错误而非静默走错链。
        return ActionResult(ok=False, message=f"规定流程仅内置 {DEFAULT_WARNING} 场景，收到 {warning_code}")
    try:
        result = coordinator.resolve_ew531(operator=payload.operator, at=payload.operated_at)
    except DisseminationError as exc:
        return fail(exc)
    return ActionResult(
        ok=True,
        message="EW-531 规定流程已按序执行完毕：本轮仅河东小册交付河东村委，"
                "ED-141-R1 河东返工排下一班，河西旧版原样可查",
        entry=result,
    )
