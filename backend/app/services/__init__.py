"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.hazard_point import HazardPointService
from app.services.monitor_device import MonitorDeviceService
from app.services.displacement_data import DisplacementDataService
from app.services.rainfall_record import RainfallRecordService
from app.services.patrol_route import PatrolRouteService
from app.services.site_inspect import SiteInspectService
from app.services.emergency_plan import EmergencyPlanService
from app.services.evacuation_drill import EvacuationDrillService
from app.services.early_warning import EarlyWarningService
from app.services.relocate_record import RelocateRecordService
from app.services.geology_survey import GeologySurveyService
from app.services.expert_review import ExpertReviewService
from app.services.engineering_treat import EngineeringTreatService
from app.services.fund_allocate import FundAllocateService
from app.services.drone_survey import DroneSurveyService
from app.services.satellite_insar import SatelliteInsarService
from app.services.public_education import PublicEducationService
from app.services.duty_schedule import DutyScheduleService
from app.services.warning_supplement import WarningSupplementService
from app.services.warning_adoption import WarningAdoptionService
from app.services.print_order import PrintOrderService
from app.services.dispatch_record import DispatchRecordService
from app.services.dissemination_event import DisseminationEventService
from app.services.round_settlement import RoundSettlementService

SERVICES: dict[str, BaseModuleService] = {
    "hazard_point": HazardPointService(),
    "monitor_device": MonitorDeviceService(),
    "displacement_data": DisplacementDataService(),
    "rainfall_record": RainfallRecordService(),
    "patrol_route": PatrolRouteService(),
    "site_inspect": SiteInspectService(),
    "emergency_plan": EmergencyPlanService(),
    "evacuation_drill": EvacuationDrillService(),
    "early_warning": EarlyWarningService(),
    "relocate_record": RelocateRecordService(),
    "geology_survey": GeologySurveyService(),
    "expert_review": ExpertReviewService(),
    "engineering_treat": EngineeringTreatService(),
    "fund_allocate": FundAllocateService(),
    "drone_survey": DroneSurveyService(),
    "satellite_insar": SatelliteInsarService(),
    "public_education": PublicEducationService(),
    "duty_schedule": DutyScheduleService(),
    # 预警发布范围更新 × 科普宣传采用范围一致性场景
    "warning_supplement": WarningSupplementService(),
    "warning_adoption": WarningAdoptionService(),
    "print_order": PrintOrderService(),
    "dispatch_record": DispatchRecordService(),
    "dissemination_event": DisseminationEventService(),
    "round_settlement": RoundSettlementService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)


# 模块 key 别名：同一领域表与服务在不同调用约定下可能使用的命名。
# 别名指向同一个服务实例，其 MODULE 仍为规范表名，保证读写同一批记录。
MODULE_ALIASES: dict[str, str] = {
    "early_warning_supplement": "warning_supplement",
    "warning_report": "warning_supplement",
    "scope_correction": "warning_supplement",
    "warning_scope_update": "warning_supplement",
    "adoption_form": "warning_adoption",
    "dissemination_adoption": "warning_adoption",
    "warning_adoption_form": "warning_adoption",
    "printing_order": "print_order",
    "distribution_order": "print_order",
    "print_acceptance": "print_order",
    "dispatch_log": "dispatch_record",
    "distribution_record": "dispatch_record",
    "distribution_ledger": "dispatch_record",
    "coordination_event": "dissemination_event",
    "dissemination_log": "dissemination_event",
    "settlement": "round_settlement",
    "distribution_settlement": "round_settlement",
    "round_review": "round_settlement",
}
for _alias, _canonical in MODULE_ALIASES.items():
    SERVICES.setdefault(_alias, SERVICES[_canonical])
