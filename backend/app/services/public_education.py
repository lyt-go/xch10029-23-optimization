"""科普宣传领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

一致性约定：科普草稿通过「来源警次」与预警详情页共用同一个预警警次；
凡带「来源警次」的草稿，其覆盖区域必须落在该警次当前有效发布范围内。
PS-186 撤下河西后，含河西的新草稿/推进动作会被拒绝，而编辑前的原选择
（如 id=5 的两村草稿）作为历史选择原样保留、可回查。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.dissemination import (
    DisseminationError,
    qualification_error,
    normalize_regions,
)
from app.store import store


class PublicEducationService(BaseModuleService):
    MODULE = "public_education"
    ENTITY = "宣传活动"
    OPERATION_TERM = "策划方案"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "活动主题", "宣传形式", "受众群体", "参与人数", "覆盖区域", "负责人", "活动日期",
        "关联隐患点", "来源警次", "预警版本", "采用单号", "分发记录", "范围状态", "备注说明",
    ]
    REQUIRED_FIELDS = ["活动主题", "宣传形式", "受众群体"]
    STATUS_ORDER = ["策划中", "筹备中", "已开展", "已总结", "已取消"]
    ACTION_RULES = {"策划方案": "筹备中", "筹备物资": "已开展", "开展活动": "已总结", "总结归档": "已取消"}
    NEGATIVE_ACTIONS = []

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        source = str(values.get("来源警次") or "").strip()
        if source:
            error = qualification_error(source, normalize_regions(values.get("覆盖区域")))
            if error:
                raise DisseminationError(error)
        return super()._create_entry(values)

    def _run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        # 向「真实开展/分发」推进前，再次核对来源警次的当前传播资格，
        # 防止绕过采用单或在撤区后把含撤销区域的旧草稿推进为有效发布。
        if action in ("筹备物资", "开展活动"):
            entry = store.find(self.MODULE, entry_id)
            if entry is not None:
                source = str(entry.get("来源警次") or "").strip()
                if source:
                    error = qualification_error(
                        source, normalize_regions(entry.get("覆盖区域"))
                    )
                    if error:
                        return None, (
                            f"科普活动「{entry.get('活动主题')}」不能推进到{action}：{error}。"
                            "编辑前的原选择保留回查，本轮请按更正后范围另办河东专场"
                        )
        return super()._run_action(entry_id, action, remark)
