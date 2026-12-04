"""预警传播采用与印发协调领域服务。

围绕 EW-531（同一轮发布覆盖河西村、河东村）/ PS-186（补报取消河西）/
ED-141（印发端已受理的合版宣传页）这条场景链，集中实现：

1. 预警发布范围版本化：补报适用后生成新版本（v1 两村 → v2 仅河东），
   原范围、原版本、原时间进入版本留档与发放台账，保证已发旧版原样回查；
2. 传播资格复核：科普宣传必须依据「预警传播采用单」办理真实分发，
   撤下区域不得新增有效发布，同点其他警次的许可不得跨警次借用；
3. 印发席当班产能协调：领取 ED-141 → 撤河西 → 另一班河东小册 ED-142
   抢占当班唯一完成产能 → 从原受理提交派生 ED-141-R1 仅河东返工并排下一班；
4. 真实交付核对与本轮核定：记录当班最终发出的材料、地区、警次，
   并写明本轮为什么只能向河东村一个村分发。

路由层和各模块服务只做分派，业务判断全部集中在本协调器。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Callable

from app.store import store

# ── 场景常量（与种子数据中的业务编号一致） ──────────────────────────────
DEFAULT_WARNING = "EW-531"
DEFAULT_SUPPLEMENT = "PS-186"
ORIGINAL_ORDER = "ED-141"
BOOKLET_ORDER = "ED-142"
REWORK_CODE = "ED-141-R1"
HEXHI = "河西村"
HEDONG = "河东村"
CURRENT_SHIFT = "2026-12-04 白班（08:00-20:00）"
NEXT_SHIFT_AT = "2026-12-04 20:00"
NEXT_SHIFT_LABEL = "2026-12-04 夜班（20:00 起）"
SCENARIO_DATE = "2026-12-04"

REGION_ALIASES = {
    "河西": HEXHI, "河西村": HEXHI, "河西区": HEXHI, "河西片区": HEXHI,
    "河东": HEDONG, "河东村": HEDONG, "河东区": HEDONG, "河东片区": HEDONG,
}

# 采用单/发放记录认可的有效状态
ADOPTION_VALID_STATUSES = ("复核通过", "有效", "已通过")
DISPATCH_DONE_STATUSES = ("已发出", "已交付")


class DisseminationError(Exception):
    """业务规则不满足；消息可直接回给操作人。"""


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def normalize_regions(value: Any) -> list[str]:
    """把「河西村、河东村」/列表/逗号分隔等写法归一为去重后的标准村名列表。"""
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        raw_parts = [str(v) for v in value]
    else:
        raw_parts = re.split(r"[、,，;；/\s]+", str(value))
    result: list[str] = []
    for part in raw_parts:
        name = part.strip()
        if not name:
            continue
        name = REGION_ALIASES.get(name, name)
        if name not in result:
            result.append(name)
    return result


def find_code(module: str, code_field: str, code: Any) -> dict[str, Any] | None:
    """按业务编号字段（如 预警编号=EW-531）查找记录。"""
    if code is None:
        return None
    code = str(code).strip()
    if not code:
        return None
    return next(
        (row for row in store.rows(module) if str(row.get(code_field, "")).strip() == code),
        None,
    )


def warning_effective_regions(warning: dict[str, Any]) -> list[str]:
    """预警当前有效发布区域：优先取更正后的「有效区域」，退回影响范围。"""
    regions = normalize_regions(warning.get("有效区域"))
    if regions:
        return regions
    return normalize_regions(warning.get("影响范围"))


def warning_revoked_regions(warning_code: str) -> list[str]:
    """已适用补报单撤销的区域（按补报顺序去重）。"""
    revoked: list[str] = []
    for ps in store.rows("warning_supplement"):
        if str(ps.get("关联预警", "")).strip() != warning_code:
            continue
        if ps.get("status") != "已适用":
            continue
        for region in normalize_regions(ps.get("取消区域")):
            if region not in revoked:
                revoked.append(region)
    return revoked


def latest_applied_supplement(warning_code: str) -> dict[str, Any] | None:
    applied = [
        ps for ps in store.rows("warning_supplement")
        if str(ps.get("关联预警", "")).strip() == warning_code and ps.get("status") == "已适用"
    ]
    return applied[-1] if applied else None


def qualification_error(warning_code: str, regions: list[str]) -> str | None:
    """返回区域资格冲突消息；无冲突返回 None。

    规则：撤下区域（PS-186 取消的河西）不得新增有效宣传发布；
    请求区域必须落在该警次当前有效范围内。
    """
    warning = find_code("early_warning", "预警编号", warning_code)
    if warning is None:
        return f"预警警次 {warning_code} 不存在，无法复核传播资格"
    regions = normalize_regions(regions)
    if not regions:
        return "未指定宣传区域，无法复核传播资格"
    revoked = warning_revoked_regions(warning_code)
    effective = warning_effective_regions(warning)
    bad_revoked = [r for r in regions if r in revoked]
    if bad_revoked:
        ps = latest_applied_supplement(warning_code)
        ps_code = ps.get("补报编号") if ps else "预警补报"
        return (
            f"{warning_code} 经预警补报 {ps_code} 更正，已撤销「{'、'.join(bad_revoked)}」的传播资格；"
            f"撤下后不能新增对该区的有效宣传发布。{warning_code} 当前有效范围仅为"
            f"「{'、'.join(effective)}」（河东未受更正影响）"
        )
    out_of_scope = [r for r in regions if r not in effective]
    if out_of_scope:
        return (
            f"区域「{'、'.join(out_of_scope)}」不在 {warning_code} 当前有效发布范围"
            f"「{'、'.join(effective)}」内，传播资格复核不通过"
        )
    return None


def adoption_for_dispatch(warning_code: str, regions: list[str]) -> dict[str, Any] | None:
    """找到覆盖指定区域、属于同一警次且仍有效的传播采用单（优先新版本）。"""
    candidates = []
    for ad in store.rows("warning_adoption"):
        if str(ad.get("来源警次", "")).strip() != warning_code:
            continue
        if ad.get("status") not in ADOPTION_VALID_STATUSES:
            continue
        covered = normalize_regions(ad.get("采用区域"))
        if all(r in covered for r in normalize_regions(regions)):
            candidates.append(ad)
    if not candidates:
        return None
    # 版本号高的优先（v2 > v1），同版本取 id 大的（后复核的）
    def version_key(ad: dict[str, Any]) -> tuple[int, int]:
        m = re.search(r"v(\d+)", str(ad.get("预警版本", "")))
        return (int(m.group(1)) if m else 0, int(ad.get("id", 0)))

    return sorted(candidates, key=version_key, reverse=True)[0]


class DisseminationCoordinator:
    """场景用例编排：每个公开方法对应一个可经 HTTP/动作接口调用的业务步骤。"""

    @staticmethod
    def _resolve_row(
        module: str, code_field: str, code: Any, entry_id: int | None
    ) -> dict[str, Any]:
        """优先按通用动作传入的行 id 精确定位，否则按业务编号定位。"""
        if entry_id is not None:
            row = store.find(module, entry_id)
            if row is None:
                raise DisseminationError(f"{module} 记录 {entry_id} 不存在或已归档")
            return row
        row = find_code(module, code_field, code)
        if row is None:
            raise DisseminationError(f"{code_field} {code} 不存在")
        return row

    # ── 基础读写 ──────────────────────────────────────────────────────
    def _update(
        self,
        module: str,
        match: Callable[[dict[str, Any]], bool],
        mutate: Callable[[dict[str, Any]], None],
        not_found: str,
    ) -> dict[str, Any]:
        with store.edit(module):
            records = store.rows(module)
            row = next((r for r in records if match(r)), None)
            if row is None:
                raise DisseminationError(not_found)
            mutate(row)
            return row

    def _insert(self, module: str, row: dict[str, Any]) -> dict[str, Any]:
        with store.edit(module):
            records = store.rows(module)
            row["id"] = max((int(r.get("id", 0)) for r in records), default=0) + 1
            records.append(row)
            return row

    def log_event(
        self,
        kind: str,
        detail: str,
        *,
        warning: str = "",
        doc: str = "",
        operator: str = "",
        at: str | None = None,
    ) -> dict[str, Any]:
        events = store.rows("dissemination_event")
        event_id = max((int(e.get("id", 0)) for e in events), default=0) + 1
        row = {
            "id": event_id,
            "status": "已记录",
            "事件编号": f"EV-{event_id:03d}",
            "事件类型": kind,
            "关联警次": warning,
            "关联单据": doc,
            "操作人": operator or "印发席当班",
            "发生时间": at or now_str(),
            "事件详情": detail,
        }
        return self._insert("dissemination_event", row)

    # ── 通用登记校验（供各模块服务的 create 钩子调用） ─────────────────
    def validate_adoption_values(self, values: dict[str, Any]) -> None:
        code = str(values.get("采用单号") or "").strip()
        source = str(values.get("来源警次") or "").strip()
        regions = normalize_regions(values.get("采用区域"))
        if code and find_code("warning_adoption", "采用单号", code) is not None:
            raise DisseminationError(f"预警传播采用单 {code} 已存在，不能重复登记")
        err = qualification_error(source, regions)
        if err:
            raise DisseminationError(err)
        permit = str(values.get("许可警次") or values.get("借用警次") or "").strip()
        if permit and permit != source:
            raise DisseminationError(
                f"同点另一警次 {permit} 的传播许可不能借给 {source} 使用；"
                "预警传播采用单的来源警次必须与材料所属警次一致"
            )
        adoption_no = str(values.get("采用单号引用") or "").strip()
        if adoption_no:
            ad = find_code("warning_adoption", "采用单号", adoption_no)
            if ad is None:
                raise DisseminationError(f"预警传播采用单 {adoption_no} 不存在")
            if str(ad.get("来源警次", "")) != source:
                raise DisseminationError(
                    f"采用单 {adoption_no} 属于警次 {ad.get('来源警次')}，不能用于 {source}"
                )

    def validate_print_order_values(self, values: dict[str, Any]) -> None:
        code = str(values.get("印发单号") or "").strip()
        source = str(values.get("来源警次") or "").strip()
        regions = normalize_regions(values.get("受理区域"))
        if code and find_code("print_order", "印发单号", code) is not None:
            raise DisseminationError(f"印发受理单 {code} 已存在，不能重复受理")
        err = qualification_error(source, regions)
        if err:
            raise DisseminationError(err)

    def validate_dispatch_values(self, values: dict[str, Any]) -> None:
        code = str(values.get("发放编号") or "").strip()
        source = str(values.get("来源警次") or "").strip()
        regions = normalize_regions(values.get("发放区域"))
        if code and find_code("dispatch_record", "发放编号", code) is not None:
            raise DisseminationError(f"发放记录 {code} 已存在")
        err = qualification_error(source, regions)
        if err:
            raise DisseminationError(err)
        adoption_no = str(values.get("分发依据") or values.get("采用单号") or "").strip()
        if adoption_no:
            ad = find_code("warning_adoption", "采用单号", adoption_no)
            if ad is None:
                raise DisseminationError(f"分发依据采用单 {adoption_no} 不存在，科普宣传须凭有效采用单分发")
            if str(ad.get("来源警次", "")) != source:
                raise DisseminationError(
                    f"采用单 {adoption_no} 属于警次 {ad.get('来源警次')}，不能作为 {source} 的分发依据"
                )
            covered = normalize_regions(ad.get("采用区域"))
            if not all(r in covered for r in regions):
                raise DisseminationError(
                    f"采用单 {adoption_no} 采用区域「{'、'.join(covered)}」未覆盖分发区域"
                    f"「{'、'.join(regions)}」"
                )
        else:
            if adoption_for_dispatch(source, regions) is None:
                raise DisseminationError(
                    f"{source} 缺少覆盖「{'、'.join(regions)}」的有效预警传播采用单；"
                    "科普宣传必须依据预警传播采用单办理真实分发"
                )

    def validate_education_values(self, values: dict[str, Any]) -> None:
        """科普草稿与预警详情页共用来源警次：草稿范围必须与该警次当前资格一致。"""
        source = str(values.get("来源警次") or "").strip()
        if not source:
            return
        regions = normalize_regions(values.get("覆盖区域"))
        err = qualification_error(source, regions)
        if err:
            raise DisseminationError(err)

    # ── 步骤 1：印发席先领 ED-141 ────────────────────────────────────
    def claim_order(
        self,
        code: str = ORIGINAL_ORDER,
        *,
        operator: str | None = None,
        at: str | None = None,
        entry_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        order = self._resolve_row("print_order", "印发单号", code, entry_id)
        if order.get("status") == "已交付":
            raise DisseminationError(f"{code} 已交付村委，不能重复领取")
        at = at or now_str()
        if order.get("当班领取") or order.get("status") in ("印刷中", "已领取"):
            msg = (
                f"{code} 已由{order.get('当班领取人') or '印发席当班'}领取，"
                f"当前状态「{order.get('status')}」，按原受理提交继续印刷"
            )
            return order, msg

        order_id = order["id"]

        def mutate(row: dict[str, Any]) -> None:
            row["status"] = "印刷中"
            row["pending"] = False
            row["当班领取"] = True
            row["当班领取人"] = operator or row.get("受理人") or "印发席-小赵"
            row["领取时间"] = at
            row.setdefault("当班", CURRENT_SHIFT)
            row["当班槽位状态"] = "原件在印（完成产能待裁决）"

        updated = self._update(
            "print_order", lambda r: r.get("id") == order_id, mutate,
            f"印发受理单 {code} 不存在",
        )
        self.log_event(
            "ORDER_CLAIMED",
            f"印发席领取 {code}（{updated.get('材料名称')}，受理区域：{updated.get('受理区域')}），开始印刷原受理一摞宣传页",
            warning=str(updated.get("来源警次", "")), doc=code,
            operator=operator or updated.get("当班领取人"), at=at,
        )
        return updated, f"印发席已领取 {code}，原合版宣传页进入印刷（尚未交付村委）"

    # ── 步骤 2：适用 PS-186，撤河西 ───────────────────────────────────
    def apply_supplement(
        self,
        code: str = DEFAULT_SUPPLEMENT,
        *,
        operator: str | None = None,
        at: str | None = None,
        entry_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        ps = self._resolve_row("warning_supplement", "补报编号", code, entry_id)
        code = str(ps.get("补报编号") or code)
        warning_code = str(ps.get("关联预警", "")).strip()
        warning = find_code("early_warning", "预警编号", warning_code)
        if warning is None:
            raise DisseminationError(f"补报单 {code} 关联预警 {warning_code} 不存在")

        effective = warning_effective_regions(warning)
        if ps.get("status") == "已适用":
            msg = (
                f"{code} 已适用：{warning_code} 当前版本 {warning.get('预警版本')}，"
                f"有效范围「{'、'.join(effective)}」，已撤销「{warning.get('已撤销区域') or '无'}」"
            )
            return {"supplement": ps, "warning": warning, "idempotent": True}, msg

        at = at or now_str()
        revoked = normalize_regions(ps.get("取消区域"))
        retained = normalize_regions(ps.get("保留区域")) or [r for r in effective if r not in revoked]
        if not revoked:
            raise DisseminationError(f"补报单 {code} 未载明取消区域，不能执行撤区")

        ps_id = ps["id"]
        self._update(
            "warning_supplement",
            lambda r: r.get("id") == ps_id,
            lambda r: r.update({
                "status": "已适用", "pending": False,
                "适用时间": at, "适用人": operator or r.get("补报人") or "应急科",
            }),
            f"预警补报单 {code} 不存在",
        )

        new_version = self._bump_version(str(warning.get("预警版本") or "v1"))

        def update_warning(row: dict[str, Any]) -> None:
            archive = row.get("版本留档")
            if not isinstance(archive, list):
                archive = []
            archive.append({
                "版本": str(row.get("预警版本") or "v1"),
                "有效区域": warning_effective_regions(row),
                "发布时间": row.get("发布时间", ""),
                "留档时间": at,
                "说明": f"{warning_code} 同一轮发布原始范围（{code} 更正前），原样留档回查",
            })
            row["版本留档"] = archive
            row["预警版本"] = new_version
            row["有效区域"] = "、".join(retained)
            row["已撤销区域"] = "、".join(revoked)
            row["范围更正单"] = code
            row["范围更正时间"] = at
            row["abnormal"] = True

        updated_warning = self._update(
            "early_warning", lambda r: str(r.get("预警编号")) == warning_code, update_warning,
            f"预警 {warning_code} 不存在",
        )

        # 原采用单不静默改写：保留原采用区域，仅标记河西资格撤销并转历史留档。
        for ad in store.rows("warning_adoption"):
            if str(ad.get("来源警次", "")).strip() != warning_code:
                continue
            covered = normalize_regions(ad.get("采用区域"))
            hit = [r for r in covered if r in revoked]
            if hit and ad.get("status") in ADOPTION_VALID_STATUSES:
                ad_id = ad["id"]

                def update_adoption(row: dict[str, Any], hit: list[str] = hit) -> None:
                    row["status"] = "历史留档"
                    row["pending"] = False
                    row["资格状态"] = (
                        f"含已撤销区域「{'、'.join(hit)}」：{code} 撤区后原采用单不得据此新发，"
                        "原采用范围与版本原样留档"
                    )
                    row["复核结论"] = (
                        f"原复核结论保留；{code} 适用后「{'、'.join(hit)}」传播资格撤下，"
                        "未撤销区域需按新版本重新复核保存采用单"
                    )

                self._update(
                    "warning_adoption", lambda r, aid=ad_id: r.get("id") == aid,
                    update_adoption, f"采用单 {ad.get('采用单号')} 不存在",
                )

        # 原印发单 ED-141 的合版范围含河西：标记范围受限、转待返工，原件不得按原范围新发。
        for order in store.rows("print_order"):
            if str(order.get("来源警次", "")).strip() != warning_code:
                continue
            if order.get("status") in ("已交付", "已取消", "旧版留存"):
                continue
            regions = normalize_regions(order.get("受理区域"))
            hit = [r for r in regions if r in revoked]
            if hit and not order.get("scope_blocked"):
                oid = order["id"]

                def block_order(row: dict[str, Any], hit: list[str] = hit, code: str = code) -> None:
                    row["scope_blocked"] = True
                    row["status"] = "待返工"
                    row["范围状态"] = (
                        f"{code} 撤下「{'、'.join(hit)}」传播资格：原受理范围含撤销区域，"
                        "整摞原件不得按原范围新发，只能从原受理提交派生仅保留未撤销区域的返工"
                    )
                    row["当班槽位状态"] = "原合版范围失效，待河东-only 返工"

                self._update(
                    "print_order", lambda r, oid=oid: r.get("id") == oid,
                    block_order, f"印发单 {order.get('印发单号')} 不存在",
                )

        self.log_event(
            "SCOPE_WITHDRAWN",
            f"{code} 适用：{warning_code} 版本 {updated_warning.get('预警版本')}，"
            f"撤销「{'、'.join(revoked)}」传播资格，保留「{'、'.join(retained)}」；"
            "河西不得新增有效宣传发布，原范围/版本进入留档",
            warning=warning_code, doc=code, operator=operator or ps.get("适用人"), at=at,
        )
        msg = (
            f"{code} 已适用：{warning_code} 升至 {new_version}，河西村资格撤下，"
            f"河东村范围不变（有效范围：{'、'.join(retained)}）"
        )
        return {"supplement": ps, "warning": updated_warning, "idempotent": False}, msg

    @staticmethod
    def _bump_version(current: str) -> str:
        match = re.search(r"[vV](\d+)", str(current or ""))
        if match:
            return f"v{int(match.group(1)) + 1}"
        return "v2"

    # ── 传播资格复核并保存采用单（河东 v2） ────────────────────────────
    def review_adoption(
        self,
        *,
        code: str | None = None,
        values: dict[str, Any] | None = None,
        operator: str | None = None,
        at: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        """复核并保存预警传播采用单。

        - 传入已存在采用单号 code：对原单重新复核（返回最新结论）；
        - 传入 values：按提交内容登记新采用单，登记前强制资格与警次一致性校验；
        - 都不传：为 EW-531 更正后的河东范围确保一张 v2 有效采用单（幂等）。
        """
        at = at or now_str()
        if code:
            ad = find_code("warning_adoption", "采用单号", code)
            if ad is None:
                raise DisseminationError(f"预警传播采用单 {code} 不存在")
            regions = normalize_regions(ad.get("采用区域"))
            err = qualification_error(str(ad.get("来源警次")), regions)
            if err:
                # 原单含已撤区域：复核结论为不通过/留档，但不删除原单。
                if ad.get("status") not in ("历史留档", "复核不通过"):
                    self._update(
                        "warning_adoption", lambda r: r.get("id") == ad["id"],
                        lambda r: r.update({"status": "复核不通过", "复核时间": at}),
                        f"采用单 {code} 不存在",
                    )
                self.log_event(
                    "ADOPTION_REVIEW_FAILED", err,
                    warning=str(ad.get("来源警次", "")), doc=code, operator=operator, at=at,
                )
                raise DisseminationError(err)
            self._update(
                "warning_adoption", lambda r: r.get("id") == ad["id"],
                lambda r: r.update({"status": "复核通过", "复核时间": at, "资格状态": "有效"}),
                f"采用单 {code} 不存在",
            )
            self.log_event(
                "ADOPTION_REVIEWED", f"采用单 {code} 复核通过：{regions}",
                warning=str(ad.get("来源警次", "")), doc=code, operator=operator, at=at,
            )
            return find_code("warning_adoption", "采用单号", code), f"采用单 {code} 传播资格复核通过"

        if values:
            self.validate_adoption_values(values)
            row = {
                "status": "复核通过", "pending": False, "abnormal": False,
                "采用单号": str(values.get("采用单号")).strip(),
                "来源警次": str(values.get("来源警次")).strip(),
                "预警版本": str(values.get("预警版本") or ""),
                "采用材料": str(values.get("采用材料") or ""),
                "采用区域": "、".join(normalize_regions(values.get("采用区域"))),
                "关联补报单": str(values.get("关联补报单") or ""),
                "复核结论": str(values.get("复核结论") or "材料准备发布时复核传播资格有效，保存采用单"),
                "复核人": operator or str(values.get("复核人") or "传播资格复核岗"),
                "复核时间": at,
                "资格状态": "有效",
                "前序采用单": str(values.get("前序采用单") or ""),
                "备注说明": str(values.get("备注说明") or ""),
            }
            created = self._insert("warning_adoption", row)
            self.log_event(
                "ADOPTION_SAVED",
                f"保存预警传播采用单 {created['采用单号']}：{created['来源警次']} / "
                f"{created.get('预警版本') or '版本待核'} / {created['采用区域']}",
                warning=created["来源警次"], doc=created["采用单号"],
                operator=row["复核人"], at=at,
            )
            return created, f"预警传播采用单 {created['采用单号']} 已保存，传播资格复核通过"

        return self.ensure_hedong_adoption(operator=operator, at=at)

    def ensure_hedong_adoption(
        self, warning_code: str = DEFAULT_WARNING, *, operator: str | None = None, at: str | None = None
    ) -> tuple[dict[str, Any], str]:
        """撤河西后为未受影响的河东材料确保一张同警次新版本采用单（幂等）。"""
        at = at or now_str()
        existing = find_code("warning_adoption", "采用单号", "AD-531-2")
        if existing is not None:
            return existing, f"河东采用单 AD-531-2 已存在（{existing.get('状态') or existing.get('status')}）"
        warning = find_code("early_warning", "预警编号", warning_code)
        if warning is None:
            raise DisseminationError(f"预警警次 {warning_code} 不存在")
        regions = warning_effective_regions(warning)
        err = qualification_error(warning_code, regions)
        if err:
            raise DisseminationError(err)
        row = {
            "status": "复核通过", "pending": False, "abnormal": False,
            "采用单号": "AD-531-2",
            "来源警次": warning_code,
            "预警版本": str(warning.get("预警版本") or "v2"),
            "采用材料": "河东村避险宣传小册（独立版 ED-142）及 ED-141-R1 河东-only 返工宣传页",
            "采用区域": HEDONG,
            "关联补报单": DEFAULT_SUPPLEMENT,
            "复核结论": (
                f"{DEFAULT_SUPPLEMENT} 仅撤销河西，河东范围未变化；按 {warning_code} "
                f"{warning.get('预警版本')} 复核河东传播资格有效，保存本采用单作为真实分发依据"
            ),
            "复核人": operator or "传播资格复核岗",
            "复核时间": at,
            "资格状态": "有效（河东）",
            "前序采用单": "AD-531-01",
            "备注说明": "科普草稿与 EW-531 预警详情页共用来源警次 EW-531；不得借用 EW-528/AD-528-01 许可",
        }
        created = self._insert("warning_adoption", row)
        self.log_event(
            "ADOPTION_REVIEWED",
            f"撤河西后复核并保存河东采用单 AD-531-2（{warning_code} {row['预警版本']}，仅河东村）",
            warning=warning_code, doc="AD-531-2", operator=row["复核人"], at=at,
        )
        return created, f"已保存河东预警传播采用单 AD-531-2（{warning_code} {row['预警版本']}）"

    # ── 步骤 3：另一班河东小册抢占当班 ────────────────────────────────
    def preempt_order(
        self,
        code: str = BOOKLET_ORDER,
        *,
        operator: str | None = None,
        at: str | None = None,
        entry_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        order = self._resolve_row("print_order", "印发单号", code, entry_id)
        code = str(order.get("印发单号") or code)
        if order.get("当班槽位") == "占用" and order.get("status") in (
            "印刷完成", "已交付", "当班抢占"
        ):
            return order, (
                f"{code} 已抢占当班唯一完成产能并完成印刷"
                f"（当前状态「{order.get('status')}」，重复调用按幂等处理）"
            )
        if order.get("status") == "已交付":
            raise DisseminationError(f"{code} 已交付村委，抢占当班步骤已完成")
        at = at or now_str()

        holder = self._current_slot_holder(exclude_code=code)
        if holder is not None and str(holder.get("当班槽位")) == "占用":
            raise DisseminationError(
                f"印发席当班只够完成一份材料，唯一完成产能已被 {holder.get('印发单号')}"
                f"（{holder.get('材料名称')}）占用，{code} 不能重复抢占"
            )

        # 小册是撤河西后送达的河东独立材料：补全当前警次版本并做资格复核。
        warning_code = str(order.get("来源警次", "")).strip()
        regions = normalize_regions(order.get("受理区域"))
        err = qualification_error(warning_code, regions)
        if err:
            raise DisseminationError(err)
        warning = find_code("early_warning", "预警编号", warning_code)
        version = str(order.get("预警版本") or (warning.get("预警版本") if warning else "") or "")
        order_id = order["id"]

        def mutate(row: dict[str, Any]) -> None:
            row["status"] = "印刷完成"
            row["pending"] = False
            row["当班槽位"] = "占用"
            row["抢占时间"] = at
            row["抢占班次"] = row.get("当班") or CURRENT_SHIFT
            row["当班槽位状态"] = "已抢占当班唯一完成产能"
            if version and not row.get("预警版本"):
                row["预警版本"] = version
            row["产能说明"] = (
                "印发席当班产能仅够完成原件返工或另一班独立河东小册之一；"
                f"{code} 依规定序抢占当班，优先保障次日河东避险宣传"
            )

        updated = self._update(
            "print_order", lambda r: r.get("id") == order_id, mutate,
            f"印发受理单 {code} 不存在",
        )

        # ED-141 原件返工本轮失去槽位（若尚未派生返工单，也先记录竞速结果）。
        source = find_code("print_order", "印发单号", ORIGINAL_ORDER)
        if source is not None and not source.get("关联返工单"):
            self._update(
                "print_order", lambda r: r.get("id") == source["id"],
                lambda r: r.update({
                    "当班槽位状态": f"当班完成产能被 {code} 抢占；原合版只能转河东-only 返工并排下一班",
                }),
                f"印发单 {ORIGINAL_ORDER} 不存在",
            )

        self.log_event(
            "SHIFT_PREEMPTED",
            f"另一班送来的 {code}《{updated.get('材料名称')}》抢占 {CURRENT_SHIFT} 唯一完成产能并印刷完成；"
            "ED-141 原件返工本轮无法同时完成，只能改派河东-only 返工并排下一班",
            warning=warning_code, doc=code, operator=operator or updated.get("受理人"), at=at,
        )
        return updated, (
            f"{code} 已抢占当班并印刷完成：当班唯一完成产能分配给独立河东小册，"
            f"ED-141 原件返工顺延"
        )

    def _current_slot_holder(self, *, exclude_code: str = "") -> dict[str, Any] | None:
        for order in store.rows("print_order"):
            if str(order.get("印发单号")) == exclude_code:
                continue
            if order.get("当班槽位") == "占用" and order.get("status") in ("印刷完成", "已交付", "当班抢占"):
                return order
        return None

    # ── 步骤 4：从原受理提交只保留河东的返工 ───────────────────────────
    def create_rework(
        self,
        source_code: str = ORIGINAL_ORDER,
        *,
        rework_code: str | None = None,
        operator: str | None = None,
        at: str | None = None,
        entry_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        source = self._resolve_row("print_order", "印发单号", source_code, entry_id)
        source_code = str(source.get("印发单号") or source_code)
        code = rework_code or f"{source_code}-R1"
        existing = find_code("print_order", "印发单号", code)
        if existing is not None:
            return existing, f"返工单 {code} 已存在（状态「{existing.get('status')}」，{existing.get('可再办时间')} 可再办）"

        warning_code = str(source.get("来源警次", "")).strip()
        warning = find_code("early_warning", "预警编号", warning_code)
        if warning is None:
            raise DisseminationError(f"原单 {source_code} 关联警次 {warning_code} 不存在")

        original_regions = normalize_regions(source.get("受理区域"))
        current_regions = warning_effective_regions(warning)
        kept = [r for r in original_regions if r in current_regions]
        removed = [r for r in original_regions if r not in current_regions]
        if not kept:
            raise DisseminationError(
                f"原受理区域「{'、'.join(original_regions)}」在更正后均无有效资格，无法派生返工"
            )

        at = at or now_str()
        queue = [o for o in store.rows("print_order") if o.get("status") == "返工排程"]
        position = len(queue) + 1
        correction = str(warning.get("范围更正单") or DEFAULT_SUPPLEMENT)

        snapshot = {
            "材料名称": source.get("材料名称", ""),
            "材料类别": source.get("材料类别", ""),
            "数量": source.get("数量", ""),
            "送件方": source.get("送件方", ""),
            "受理区域": source.get("受理区域", ""),
            "预警版本": source.get("预警版本", ""),
            "受理时间": source.get("受理时间", ""),
        }
        rework = {
            "status": "返工排程", "pending": True, "abnormal": False,
            "印发单号": code,
            "单据类型": "宣传页返工单（从原受理提交仅保留河东）",
            "来源警次": warning_code,
            "预警版本": str(warning.get("预警版本") or "v2"),
            "材料名称": f"{source.get('材料名称')}·{'、'.join(kept)}返工版",
            "材料类别": source.get("材料类别") or "宣传页",
            "数量": source.get("数量") or "",
            "受理区域": "、".join(kept),
            "受理班次": CURRENT_SHIFT,
            "送件方": source.get("送件方") or "宣教科",
            "受理人": source.get("受理人") or "印发席-小赵",
            "受理时间": at,
            "当班领取": False, "当班领取人": "", "领取时间": "",
            "当班": CURRENT_SHIFT,
            "scope_blocked": False,
            "范围状态": f"仅保留更正后有效区域「{'、'.join(kept)}」，已剔除「{'、'.join(removed)}」",
            "当班槽位": "",
            "当班槽位状态": "当班产能被 ED-142 抢占，排入下一班",
            "原印发单": source_code,
            "返工依据": correction,
            "保留区域": "、".join(kept),
            "剔除区域": "、".join(removed),
            "原始选择快照": json.dumps(snapshot, ensure_ascii=False),
            "可再办时间": NEXT_SHIFT_AT,
            "可再办班次": NEXT_SHIFT_LABEL,
            "排队顺位": position,
            "关联返工单": "",
            "是否交付村委": "否", "交付对象": "", "交付时间": "",
            "用途": "河东村 2026-12-05 避险宣传补充材料",
            "备注说明": (
                "从原受理提交 ED-141 只保留河东的返工；原 ED-141 记录与编辑前选择不改写；"
                "当班唯一产能已由 ED-142 河东小册抢占，本返工于下一班 "
                f"{NEXT_SHIFT_AT} 第 {position} 顺位可再办；新发已排除撤销的河西"
            ),
        }
        created = self._insert("print_order", rework)

        def mark_source(row: dict[str, Any]) -> None:
            row["关联返工单"] = code
            if row.get("status") not in ("已交付", "旧版留存"):
                row["status"] = "返工转单"
            row["当班槽位状态"] = f"已派生 {code}（仅{'、'.join(kept)}）；当班槽位归 ED-142，返工排下一班"

        self._update(
            "print_order", lambda r: r.get("id") == source["id"], mark_source,
            f"原受理单 {source_code} 不存在",
        )
        self.log_event(
            "REWORK_CREATED",
            f"从原受理提交 {source_code} 派生返工单 {code}：保留「{'、'.join(kept)}」、"
            f"剔除「{'、'.join(removed)}」；当班产能被 ED-142 占用，{NEXT_SHIFT_AT}（{NEXT_SHIFT_LABEL}）"
            f"第 {position} 顺位可再办",
            warning=warning_code, doc=code, operator=operator or source.get("受理人"), at=at,
        )
        return created, (
            f"已从 {source_code} 原受理提交派生 {code}，仅保留河东；"
            f"因当班产能被 ED-142 抢占，{NEXT_SHIFT_AT} 下一班第 {position} 顺位可再办"
        )

    # ── 旧版留存（已印旧页留原件回查） ────────────────────────────────
    def retain_old_pages(
        self,
        code: str = ORIGINAL_ORDER,
        *,
        operator: str | None = None,
        at: str | None = None,
        entry_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        order = self._resolve_row("print_order", "印发单号", code, entry_id)
        code = str(order.get("印发单号") or code)
        at = at or now_str()
        if order.get("status") == "旧版留存":
            return order, f"{code} 已标记旧版留存回查（幂等）"
        order_id = order["id"]

        def mutate(row: dict[str, Any]) -> None:
            row["status"] = "旧版留存"
            row["pending"] = False
            row["留存处置"] = (
                "已印出的河西·河东合版旧页留原件回查：不按新范围新发、不交给村委；"
                "可按 EW-531 v1 原刊发范围、预警版本、时间回查"
            )
            row["留存时间"] = at

        updated = self._update(
            "print_order", lambda r: r.get("id") == order_id, mutate,
            f"印发受理单 {code} 不存在",
        )
        self.log_event(
            "OLD_PAGES_RETAINED",
            f"{code} 已印出的含河西旧页标记原件留存，不新发不交付，按原范围/版本/时间回查",
            warning=str(updated.get("来源警次", "")), doc=code, operator=operator or "印发席当班", at=at,
        )
        return updated, f"{code} 已印旧页留原件回查，未作为更正后新发材料交付"

    # ── 真实交付：核哪份材料真正交给村委，并登记发放台账 ───────────────
    def deliver_order(
        self,
        code: str = BOOKLET_ORDER,
        *,
        recipient: str | None = None,
        operator: str | None = None,
        at: str | None = None,
        entry_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        order = self._resolve_row("print_order", "印发单号", code, entry_id)
        code = str(order.get("印发单号") or code)

        existing_dispatch = next(
            (d for d in store.rows("dispatch_record") if str(d.get("印发单号")) == code), None
        )
        if order.get("status") == "已交付" or existing_dispatch is not None:
            return existing_dispatch or order, (
                f"{code} 已交付并登记发放记录 {existing_dispatch.get('发放编号') if existing_dispatch else ''}（幂等）"
            )
        if order.get("status") not in ("印刷完成", "当班抢占", "已完成"):
            raise DisseminationError(
                f"{code} 当前状态「{order.get('status')}」，尚未印刷完成，不能交付村委"
            )

        at = at or now_str()
        warning_code = str(order.get("来源警次", "")).strip()
        regions = normalize_regions(order.get("发放区域") or order.get("受理区域"))
        err = qualification_error(warning_code, regions)
        if err:
            raise DisseminationError(err)

        adoption = adoption_for_dispatch(warning_code, regions)
        if adoption is None:
            # 交付前强制完成资格复核并保存采用单（本场景即 AD-531-2 河东采用单）。
            adoption, _ = self.ensure_hedong_adoption(warning_code, operator=operator, at=at)

        warning = find_code("early_warning", "预警编号", warning_code)
        version = str(order.get("预警版本") or (warning.get("预警版本") if warning else "") or "")
        recipient_name = recipient or str(order.get("交付对象") or "").strip() or (
            HEDONG + "村委会" if HEDONG in regions else "对应村委会"
        )

        dispatch = self._insert("dispatch_record", {
            "status": "已交付", "pending": False, "abnormal": False,
            "发放编号": self._next_dispatch_code(warning_code),
            "印发单号": code,
            "来源警次": warning_code,
            "预警版本": version,
            "材料名称": order.get("材料名称", ""),
            "发放区域": "、".join(regions),
            "数量": order.get("数量", ""),
            "发放日期": SCENARIO_DATE,
            "批次": "更正后当班发出",
            "印发班次": order.get("抢占班次") or order.get("受理班次") or CURRENT_SHIFT,
            "印发席": order.get("当班领取人") or order.get("受理人") or "印发席-小赵",
            "发出人": operator or "印发席当班",
            "交付对象": recipient_name,
            "交付时间": at,
            "分发依据": adoption.get("采用单号", ""),
            "用途": order.get("用途") or f"{SCENARIO_DATE} 避险宣传",
            "备注说明": (
                "印发席当班最终发出并真正交给村委的材料；地区、警次、版本与采用单一致；"
                "不含已撤销的河西"
            ),
        })

        def mark_delivered(row: dict[str, Any]) -> None:
            row["status"] = "已交付"
            row["pending"] = False
            row["是否交付村委"] = "是"
            row["交付对象"] = recipient_name
            row["交付时间"] = at
            row["交付发放记录"] = dispatch["发放编号"]

        updated = self._update(
            "print_order", lambda r: r.get("id") == order["id"], mark_delivered,
            f"印发受理单 {code} 不存在",
        )
        self.log_event(
            "MATERIAL_DELIVERED",
            f"核对交付：{code}《{dispatch['材料名称']}》{dispatch.get('数量','')} 真正交给"
            f"{recipient_name}；发放台账 {dispatch['发放编号']}，警次 {warning_code} {version}，"
            f"地区「{dispatch['发放区域']}」，依据采用单 {dispatch['分发依据']}",
            warning=warning_code, doc=dispatch["发放编号"],
            operator=dispatch["发出人"], at=at,
        )
        return dispatch, (
            f"已核对：{code} 的{dispatch['材料名称']}是当班真正交给{recipient_name}的材料，"
            f"已登记 {dispatch['发放编号']}（{warning_code} {version} / {'、'.join(regions)}）"
        )

    def _next_dispatch_code(self, warning_code: str) -> str:
        suffix = warning_code.replace("EW-", "").replace("ew-", "")
        used = []
        for d in store.rows("dispatch_record"):
            m = re.search(r"-(\d+)$", str(d.get("发放编号", "")))
            if m:
                used.append(int(m.group(1)))
        seq = max(used, default=0) + 1
        return f"FX-{suffix}-{seq:02d}"

    # ── 队列与场景总览 ────────────────────────────────────────────────
    def print_queue(self) -> dict[str, Any]:
        queue_orders = [
            o for o in store.rows("print_order") if o.get("status") == "返工排程"
        ]
        queue_orders.sort(key=lambda o: int(o.get("排队顺位") or 0))
        holder = self._current_slot_holder()
        return {
            "当班": CURRENT_SHIFT,
            "当班完成产能": 1,
            "当前槽位占用": holder.get("印发单号") if holder else None,
            "当前槽位材料": holder.get("材料名称") if holder else None,
            "下一班开始": NEXT_SHIFT_AT,
            "下一班标签": NEXT_SHIFT_LABEL,
            "排队": [
                {
                    "印发单号": o.get("印发单号"),
                    "材料名称": o.get("材料名称"),
                    "区域": o.get("受理区域"),
                    "来源警次": o.get("来源警次"),
                    "可再办时间": o.get("可再办时间") or NEXT_SHIFT_AT,
                    "可再办班次": o.get("可再办班次") or NEXT_SHIFT_LABEL,
                    "排队顺位": o.get("排队顺位"),
                }
                for o in queue_orders
            ],
        }

    def scenario_overview(self, warning_code: str = DEFAULT_WARNING) -> dict[str, Any]:
        warning = find_code("early_warning", "预警编号", warning_code)
        if warning is None:
            raise DisseminationError(f"预警警次 {warning_code} 不存在")
        supplements = [p for p in store.rows("warning_supplement") if p.get("关联预警") == warning_code]
        adoptions = [a for a in store.rows("warning_adoption") if a.get("来源警次") == warning_code]
        orders = [o for o in store.rows("print_order") if o.get("来源警次") == warning_code]
        dispatches = [d for d in store.rows("dispatch_record") if d.get("来源警次") == warning_code]
        events = [e for e in store.rows("dissemination_event") if e.get("关联警次") == warning_code]
        settlement = next(
            (s for s in store.rows("round_settlement") if s.get("关联警次") == warning_code), None
        )
        return {
            "warning": warning,
            "当前有效区域": warning_effective_regions(warning),
            "已撤销区域": warning_revoked_regions(warning_code),
            "supplements": supplements,
            "adoptions": adoptions,
            "print_orders": orders,
            "dispatch_records": dispatches,
            "events": sorted(events, key=lambda e: int(e.get("id", 0))),
            "queue": self.print_queue(),
            "settlement": settlement,
        }

    def trace(self, warning_code: str = DEFAULT_WARNING) -> dict[str, Any]:
        """按原刊发范围、预警版本、时间回查全部链路（含已撤销地区的历史记录）。"""
        overview = self.scenario_overview(warning_code)
        warning = overview["warning"]
        versions = list(warning.get("版本留档") or [])
        versions.append({
            "版本": str(warning.get("预警版本") or "v1"),
            "有效区域": overview["当前有效区域"],
            "发布时间": warning.get("发布时间", ""),
            "留档时间": warning.get("范围更正时间", ""),
            "说明": "PS-186 更正后的当前版本",
        })
        # 发放台账按时间排序，旧版冻结字段原样返回。
        dispatches = sorted(
            overview["dispatch_records"],
            key=lambda d: str(d.get("交付时间") or d.get("发放日期") or ""),
        )
        return {
            "警次": warning_code,
            "预警详情": warning,
            "版本谱系": versions,
            "原告知地区": sorted({
                r for v in versions for r in normalize_regions(v.get("有效区域"))
            }),
            "当前有效地区": overview["当前有效区域"],
            "已撤销地区": overview["已撤销区域"],
            "补报单": overview["supplements"],
            "采用单": overview["adoptions"],
            "印发单": overview["print_orders"],
            "发放台账": dispatches,
            "事件链": overview["events"],
            "回查说明": (
                "已发资料严格按原刊发范围、预警版本和时间回查，撤回更正不改写历史记录；"
                "河西村虽已撤下本轮新发资格，其原告知与撤回前已发旧版仍可继续查询。"
            ),
        }

    # ── 本轮核定：为什么只能给一村分发 ─────────────────────────────────
    def settle(
        self, warning_code: str = DEFAULT_WARNING, *, operator: str | None = None, at: str | None = None
    ) -> dict[str, Any]:
        overview = self.scenario_overview(warning_code)
        warning = overview["warning"]
        at = at or now_str()

        current_regions = overview["当前有效区域"]
        revoked = overview["已撤销区域"]
        archive = warning.get("版本留档") or []
        original_regions = normalize_regions(
            archive[0].get("有效区域") if archive else warning.get("影响范围")
        )
        if not original_regions:
            original_regions = normalize_regions(warning.get("影响范围"))

        this_round = [d for d in overview["dispatch_records"] if d.get("批次") == "更正后当班发出"]
        historical = [d for d in overview["dispatch_records"] if d.get("批次") != "更正后当班发出"]
        queue = overview["queue"]["排队"]
        booklet = find_code("print_order", "印发单号", BOOKLET_ORDER)
        rework = find_code("print_order", "印发单号", REWORK_CODE)
        old_order = find_code("print_order", "印发单号", ORIGINAL_ORDER)
        other_permit = find_code("warning_adoption", "采用单号", "AD-528-01")

        delivered_summary = [
            {
                "发放记录": d.get("发放编号"),
                "材料": d.get("材料名称"),
                "印发单": d.get("印发单号"),
                "地区": normalize_regions(d.get("发放区域")),
                "警次": d.get("来源警次"),
                "预警版本": d.get("预警版本"),
                "交付对象": d.get("交付对象"),
                "交付时间": d.get("交付时间"),
                "采用单": d.get("分发依据"),
            }
            for d in this_round
        ]
        historical_summary = [
            {
                "发放记录": d.get("发放编号"),
                "材料": d.get("材料名称"),
                "原刊发范围": normalize_regions(d.get("发放区域")),
                "预警版本": d.get("预警版本"),
                "时间": d.get("交付时间") or d.get("发放日期"),
                "交付对象": d.get("交付对象"),
                "状态": d.get("status"),
            }
            for d in historical
        ]
        retained_summary = [
            {
                "印发单": o.get("印发单号"),
                "材料": o.get("材料名称"),
                "原受理范围": normalize_regions(o.get("受理区域")),
                "状态": o.get("status"),
                "处置": o.get("留存处置") or "已印旧页留原件回查",
            }
            for o in overview["print_orders"]
            if o.get("status") == "旧版留存" or (o.get("印发单号") == ORIGINAL_ORDER and o.get("scope_blocked"))
        ]

        reasons = [
            (
                f"范围更正：{DEFAULT_SUPPLEMENT} 预警补报已撤销 {warning_code} 对"
                f"「{'、'.join(revoked) or HEXHI}」的传播资格，{HEDONG}范围没有变化；"
                "资格撤下后不能新增对河西的有效宣传发布，故本轮新发只能覆盖河东。"
            ),
            (
                f"当班产能约束：印发席当班只够完成「ED-141 原件返工」与「另一班独立河东小册 ED-142」"
                "二者之一；按规定顺序，撤河西后由 ED-142 河东小册抢占当班唯一完成产能，"
                "并已印刷、真正交付河东村委会，保障 2026-12-05 河东避险宣传。"
            ),
            (
                f"原受理处置：ED-141 原一摞合版宣传页含已撤销的河西，不能整摞按原范围新发；"
                f"已从原受理提交派生 {REWORK_CODE}，只保留河东返工，因当班槽位被 ED-142 占用，"
                f"于 {NEXT_SHIFT_AT}（{NEXT_SHIFT_LABEL}）第 1 顺位可再办。"
            ),
            (
                "许可不得借用：同点 HP-25006 的另一警次 EW-528 虽有河西采用许可 "
                f"{other_permit.get('采用单号') if other_permit else 'AD-528-01'}，"
                "但该许可只属于 EW-528，不能借给 EW-531；本轮河东分发一律以 EW-531 "
                f"{warning.get('预警版本')} 的采用单 AD-531-2 为依据，科普草稿与预警详情页共用来源警次。"
            ),
            (
                "历史可查：撤回发生前已发出的 EW-531 v1 旧版 FX-531-01（ED-138，河西+河东）"
                "及 ED-141 已印合版旧页均按原刊发范围、预警版本和时间原样留档，"
                "原告知的河西、河东地区继续可查，编辑之前的选择未被静默改写。"
            ),
        ]

        detail = {
            "警次": warning_code,
            "核定日期": SCENARIO_DATE,
            "当班": CURRENT_SHIFT,
            "本轮最终分发区域": current_regions,
            "原告知地区（继续可查）": original_regions,
            "已撤销地区": revoked,
            "为什么只能给一村分发": reasons,
            "哪份材料真正交给村委": delivered_summary,
            "未交付/留存原件": retained_summary,
            "另一份何时可再办": queue,
            "撤回前已发旧版回查": historical_summary,
            "跨警次许可拦截": {
                "同点另一警次": "EW-528",
                "其采用单": "AD-528-01",
                "处置": "拒绝跨警次借用，EW-531 河东材料仅使用 AD-531-2",
            },
            "产能队列": overview["queue"],
            "核定时间": at,
            "核定人": operator or "传播协调席",
        }
        scalar = {
            "status": "已核定", "pending": False, "abnormal": False,
            "核定单号": f"SETTLE-{warning_code}",
            "关联警次": warning_code,
            "本轮日期": SCENARIO_DATE,
            "当班": CURRENT_SHIFT,
            "最终分发区域": "、".join(current_regions),
            "实际交付摘要": "；".join(
                f"{d['发放记录']} {d['材料']}→{d['交付对象']}（{'、'.join(d['地区'])}）"
                for d in delivered_summary
            ) or "本轮更正后当班尚无已交付材料",
            "待再办摘要": "；".join(
                f"{q['印发单号']} {q['材料名称']} 于 {q['可再办时间']} 第{q['排队顺位']}顺位"
                for q in queue
            ) or "无待再办",
            "历史回查摘要": "；".join(
                f"{h['发放记录']} 按 {h['预警版本']} 原范围{'、'.join(h['原刊发范围'])} / {h['时间']} 可查"
                for h in historical_summary
            ) or "无历史发放",
            "仅一村原因": " ".join(reasons),
            "核定人": detail["核定人"],
            "核定时间": at,
            "备注说明": "传播范围冲突本轮核定：只能向河东一村分发的依据与后续安排",
            "核定明细": detail,
        }

        existing = next(
            (s for s in store.rows("round_settlement") if s.get("关联警次") == warning_code), None
        )
        if existing is not None:
            sid = existing["id"]

            def upsert(row: dict[str, Any]) -> None:
                row.update(scalar)
                row["id"] = sid

            saved = self._update(
                "round_settlement", lambda r: r.get("id") == sid, upsert,
                f"核定单 SETTLE-{warning_code} 不存在",
            )
        else:
            saved = self._insert("round_settlement", scalar)

        self.log_event(
            "ROUND_SETTLED",
            f"本轮核定完成：仅向「{'、'.join(current_regions)}」分发；"
            f"实际交付 {len(delivered_summary)} 份材料，待再办 {len(queue)} 单，历史旧版 {len(historical_summary)} 条可查",
            warning=warning_code, doc=saved.get("核定单号", f"SETTLE-{warning_code}"),
            operator=detail["核定人"], at=at,
        )
        return saved

    # ── 一键执行规定流程（幂等） ──────────────────────────────────────
    def resolve_ew531(self, *, operator: str | None = None, at: str | None = None) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []

        def run(name: str, fn: Callable[[], tuple[Any, str]]) -> None:
            result, message = fn()
            steps.append({"step": name, "ok": True, "message": message, "result": result})

        run("1_印发席领取ED-141", lambda: self.claim_order(ORIGINAL_ORDER, operator=operator, at=at))
        run("2_适用PS-186撤河西", lambda: self.apply_supplement(DEFAULT_SUPPLEMENT, operator=operator, at=at))
        run("3_复核保存河东采用单AD-531-2", lambda: self.ensure_hedong_adoption(DEFAULT_WARNING, operator=operator, at=at))
        run("4_另一班河东小册ED-142抢占当班", lambda: self.preempt_order(BOOKLET_ORDER, operator=operator, at=at))
        run("5_从ED-141派生仅河东返工ED-141-R1", lambda: self.create_rework(ORIGINAL_ORDER, operator=operator, at=at))
        run("6_核对ED-142真正交付河东村委并登记台账", lambda: self.deliver_order(BOOKLET_ORDER, operator=operator, at=at))
        run("7_ED-141已印旧页留存回查", lambda: self.retain_old_pages(ORIGINAL_ORDER, operator=operator, at=at))
        settlement = self.settle(DEFAULT_WARNING, operator=operator, at=at)
        steps.append({"step": "8_本轮核定并注明仅一村原因", "ok": True,
                      "message": f"核定单 {settlement.get('核定单号')} 已保存", "result": settlement})
        return {"ok": True, "warning": DEFAULT_WARNING, "steps": steps, "settlement": settlement}


# 全局单例，供服务与路由共用。
coordinator = DisseminationCoordinator()
