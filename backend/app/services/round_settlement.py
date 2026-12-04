"""本轮分发核定单：传播范围冲突后注明本轮为什么只能给一村分发。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RoundSettlementService(BaseModuleService):
    MODULE = "round_settlement"
    ENTITY = "本轮分发核定单"
    OPERATION_TERM = "核定本轮"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "核定单号", "关联警次", "本轮日期", "当班", "最终分发区域",
        "实际交付摘要", "待再办摘要", "历史回查摘要", "仅一村原因",
        "核定人", "核定时间", "备注说明",
    ]
    REQUIRED_FIELDS = ["核定单号", "关联警次"]
    STATUS_ORDER = ["待核定", "已核定"]
    ACTION_RULES = {"核定本轮": "已核定"}
    NEGATIVE_ACTIONS = []
