"""预警发布领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

范围更新（预警补报 PS-186 撤区）的业务判断集中在
``app.services.dissemination.coordinator``，本服务只负责把工作台/通用动作
分派到协调器，并把范围版本字段纳入列表与导出。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.dissemination import DisseminationError, coordinator
from app.store import store


class EarlyWarningService(BaseModuleService):
    MODULE = "early_warning"
    ENTITY = "预警信息"
    OPERATION_TERM = "分析研判"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "预警编号", "隐患点", "预警等级", "影响范围", "发布范围", "发布人", "发布时间",
        "预警版本", "有效区域", "已撤销区域", "范围更正单", "范围更正时间", "备注说明",
    ]
    REQUIRED_FIELDS = ["预警编号", "隐患点", "预警等级"]
    STATUS_ORDER = ["待研判", "已研判", "已发布", "已解除"]
    ACTION_RULES = {"分析研判": "已研判", "确认发布": "已发布", "解除预警": "已解除", "升级预警": "待研判"}
    NEGATIVE_ACTIONS = []

    def run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        # 新增的范围更新动作：找到该警次下最新一张「待适用」预警补报并执行撤区。
        if action == "更新发布范围":
            entry = self.get_entry(entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            warning_code = str(entry.get("预警编号") or "").strip()
            pending_ps = next(
                (
                    ps for ps in store.rows("warning_supplement")
                    if str(ps.get("关联预警", "")).strip() == warning_code
                    and ps.get("status") == "待适用"
                ),
                None,
            )
            if pending_ps is None:
                return entry, (
                    f"{warning_code} 没有待适用的预警补报；"
                    f"当前版本 {entry.get('预警版本') or 'v1'}，"
                    f"有效范围「{entry.get('有效区域') or entry.get('影响范围')}」"
                )
            try:
                _, message = coordinator.apply_supplement(
                    str(pending_ps.get("补报编号")),
                    operator=remark,
                    entry_id=pending_ps.get("id"),
                )
            except DisseminationError as exc:
                return None, str(exc)
            return self.get_entry(entry_id), message
        return super().run_action(entry_id, action, remark)
