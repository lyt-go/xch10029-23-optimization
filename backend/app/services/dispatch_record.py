"""印发发放台账领域服务：记录印发席当班最终发出的材料、地区和警次。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.dissemination import DisseminationError, coordinator


class DispatchRecordService(BaseModuleService):
    MODULE = "dispatch_record"
    ENTITY = "发放记录"
    OPERATION_TERM = "登记发放"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "发放编号", "印发单号", "来源警次", "预警版本", "材料名称", "发放区域",
        "数量", "发放日期", "批次", "印发班次", "印发席", "发出人",
        "交付对象", "交付时间", "分发依据", "用途", "备注说明",
    ]
    REQUIRED_FIELDS = ["发放编号", "来源警次", "材料名称", "发放区域"]
    STATUS_ORDER = ["待发出", "已发出", "已交付"]
    ACTION_RULES = {"确认发出": "已发出", "确认交付": "已交付"}
    NEGATIVE_ACTIONS = []

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        coordinator.validate_dispatch_values(values)
        return super()._create_entry(values)
