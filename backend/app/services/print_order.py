"""印发受理单领域服务（ED-141 / ED-142 / ED-141-R1）。

通用动作与协调器用例一一对应：
- 领取受理单：印发席先领 ED-141；
- 抢占当班：另一班河东小册 ED-142 抢占当班唯一完成产能；
- 河东返工：从原受理提交 ED-141 派生仅保留河东的返工单；
- 交付村委：核对真正交给村委的材料并登记发放台账；
- 留存旧版：已印合版旧页留原件回查。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.dissemination import DisseminationError, coordinator


class PrintOrderService(BaseModuleService):
    MODULE = "print_order"
    ENTITY = "印发受理单"
    OPERATION_TERM = "受理印发"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "印发单号", "单据类型", "来源警次", "预警版本", "材料名称", "材料类别",
        "受理区域", "数量", "受理班次", "送件方", "受理人", "受理时间",
        "当班领取人", "领取时间", "当班", "范围状态", "当班槽位", "当班槽位状态",
        "关联返工单", "保留区域", "剔除区域", "可再办时间", "可再办班次", "排队顺位",
        "是否交付村委", "交付对象", "交付时间", "交付发放记录", "留存处置",
        "用途", "备注说明",
    ]
    REQUIRED_FIELDS = ["印发单号", "来源警次", "材料名称"]
    STATUS_ORDER = [
        "已受理", "已送件", "已领取", "印刷中", "待返工", "当班抢占",
        "印刷完成", "返工排程", "返工转单", "已交付", "旧版留存", "已取消",
    ]
    ACTION_RULES = {
        "领取受理单": "印刷中",
        "抢占当班": "印刷完成",
        "河东返工": "返工排程",
        "交付村委": "已交付",
        "留存旧版": "旧版留存",
    }
    NEGATIVE_ACTIONS = []

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        coordinator.validate_print_order_values(values)
        return super()._create_entry(values)

    def run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        code = str(entry.get("印发单号") or "")
        entry_id = entry.get("id")
        try:
            if action == "领取受理单":
                updated, message = coordinator.claim_order(
                    code, operator=remark, entry_id=entry_id
                )
            elif action == "抢占当班":
                updated, message = coordinator.preempt_order(
                    code, operator=remark, entry_id=entry_id
                )
            elif action == "河东返工":
                updated, message = coordinator.create_rework(
                    code, operator=remark, entry_id=entry_id
                )
            elif action == "交付村委":
                updated, message = coordinator.deliver_order(
                    code, recipient=remark or None, entry_id=entry_id
                )
            elif action == "留存旧版":
                updated, message = coordinator.retain_old_pages(
                    code, operator=remark, entry_id=entry_id
                )
            else:
                return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        except DisseminationError as exc:
            return None, str(exc)
        return updated, message
