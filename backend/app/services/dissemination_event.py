"""传播协调事件台账：记录范围更正、资格复核、抢占、返工、交付、核定全过程。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DisseminationEventService(BaseModuleService):
    MODULE = "dissemination_event"
    ENTITY = "传播协调事件"
    OPERATION_TERM = "记录事件"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "事件编号", "事件类型", "关联警次", "关联单据",
        "操作人", "发生时间", "事件详情",
    ]
    REQUIRED_FIELDS = ["事件编号", "事件类型"]
    STATUS_ORDER = ["已记录"]
    ACTION_RULES = {}
    NEGATIVE_ACTIONS = []
