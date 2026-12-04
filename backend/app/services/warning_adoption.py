"""预警传播采用单领域服务：科普宣传真实分发的资格依据。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.dissemination import DisseminationError, coordinator


class WarningAdoptionService(BaseModuleService):
    MODULE = "warning_adoption"
    ENTITY = "预警传播采用单"
    OPERATION_TERM = "复核传播资格"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "采用单号", "来源警次", "预警版本", "采用材料", "采用区域",
        "关联补报单", "复核结论", "复核人", "复核时间", "资格状态",
        "前序采用单", "备注说明",
    ]
    REQUIRED_FIELDS = ["采用单号", "来源警次", "采用区域"]
    STATUS_ORDER = ["待复核", "复核通过", "复核不通过", "历史留档"]
    ACTION_RULES = {"复核传播资格": "复核通过"}
    NEGATIVE_ACTIONS = []

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        # 资格/警次一致性不满足时直接抛领域异常，由路由转为 ok=false 的干净消息。
        coordinator.validate_adoption_values(values)
        return super()._create_entry(values)

    def run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action != "复核传播资格":
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        try:
            updated, message = coordinator.review_adoption(
                code=str(entry.get("采用单号") or ""), operator=remark
            )
        except DisseminationError as exc:
            return None, str(exc)
        return updated, message
