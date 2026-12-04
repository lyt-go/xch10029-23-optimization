"""预警补报（范围更正）领域服务：PS-186 适用后撤销指定区域资格。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.dissemination import DisseminationError, coordinator


class WarningSupplementService(BaseModuleService):
    MODULE = "warning_supplement"
    ENTITY = "预警补报单"
    OPERATION_TERM = "登记补报"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "补报编号", "关联预警", "隐患点", "补报类型", "更正前范围",
        "取消区域", "保留区域", "补报内容", "补报人", "补报时间",
        "适用时间", "适用人", "备注说明",
    ]
    REQUIRED_FIELDS = ["补报编号", "关联预警", "补报类型"]
    STATUS_ORDER = ["待适用", "已适用"]
    ACTION_RULES = {"适用补报": "已适用"}
    NEGATIVE_ACTIONS = []

    def run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action != "适用补报":
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        try:
            _, message = coordinator.apply_supplement(
                str(entry.get("补报编号") or ""),
                operator=remark,
                entry_id=entry.get("id"),
            )
        except DisseminationError as exc:
            return None, str(exc)
        return self.get_entry(entry_id), message
