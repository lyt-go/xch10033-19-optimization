"""风险立项办理领域服务：按地块+污染物+区域稳定定位复核事项，签发/核销立项凭据，
并管理「东区独立生效」与「沿用原编号东西区合办」两条办理路径。

核心办理制度（与任务场景一一对应）：
1. 同一地块的铅与砷是不同事项（事项编号不同），筛选按污染物令牌匹配，砷记录
   永远不会替代本次选中的铅记录。
2. 一份立项凭据绑定某一条已核准的评级版本（地块+污染物+适用区域+版本），
   同一轮评级凭据在同一写事务内只能核销一份当前方案；两个标签页用相同原凭据
   正常重复提交时幂等返回同一办理单，不产生第二份方案。
3. 已核准的东区立项可在审批窗口独立办理生效，原方案冻结保留东区 V1 评级依据，
   西区新复核不得覆盖该原批准。
4. 西区更正复核作为同一事项的新版本记录；合办时在同一办理单/同一原凭据下
   追加西区版本依据，东区 V1 与西区 V2 分区留痕、分别可辨。
5. 任意页面都可用原选择（凭据编号 / 办理单号 / 评级记录 id / 事项编号 / 方案号）
   追踪本次办理所处环节。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.store import store

CREDENTIAL_MODULE = "risk_credential"
CASE_MODULE = "initiation_case"
RISK_MODULE = "risk_grade"
PLAN_MODULE = "remedy_plan"

APPROVED_RISK_STATUSES = {"已核准", "高风险", "中风险", "低风险", "已评级"}
EAST_ZONE = "东区"
WEST_ZONE = "西区"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_text() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def pollutant_tokens(value: Any) -> list[str]:
    return [token for token in re.split(r"[、,，/／\s]+", str(value or "")) if token]


def pollutant_matches(row_value: Any, query: str | None) -> bool:
    """污染物筛选：优先按分隔后的污染物令牌精确匹配，避免铅/砷等事项互相串位。"""
    q = str(query or "").strip()
    if not q:
        return True
    tokens = pollutant_tokens(row_value)
    if q in tokens:
        return True
    # 兼容「铅锌」这类复合名称的包含检索；铅与砷之间不存在子串包含关系。
    return q in str(row_value or "")


def zone_matches(row_zone: Any, query: str | None) -> bool:
    q = str(query or "").strip()
    if not q:
        return True
    zone = str(row_zone or "")
    return q in zone or zone in q


def version_number(version: Any) -> int:
    match = re.search(r"V(\d+)", str(version or ""), flags=re.IGNORECASE)
    return int(match.group(1)) if match else 0


class RiskInitiationService:
    # ---------- 查询与定位 ----------

    def list_items(
        self,
        *,
        plot: str | None = None,
        pollutant: str | None = None,
        zone: str | None = None,
    ) -> list[dict[str, Any]]:
        """按地块/污染物/区域筛选风险复核记录，并附带凭据与办理单联动状态。"""
        items: list[dict[str, Any]] = []
        for risk in store.rows(RISK_MODULE):
            if plot and str(plot).strip().casefold() not in str(risk.get("关联地块", "")).casefold():
                continue
            if not pollutant_matches(risk.get("污染物种类"), pollutant):
                continue
            if not zone_matches(risk.get("适用区域"), zone):
                continue
            enriched = dict(risk)
            enriched["credential"] = self._credential_for_risk(risk)
            enriched["case"] = self._case_for_risk(risk)
            items.append(enriched)
        return sorted(items, key=lambda row: int(row.get("id", 0)))

    def list_credentials(
        self, *, plot: str | None = None, pollutant: str | None = None
    ) -> list[dict[str, Any]]:
        result = []
        for cred in store.rows(CREDENTIAL_MODULE):
            if plot and str(plot).strip().casefold() not in str(cred.get("地块编号", "")).casefold():
                continue
            if not pollutant_matches(cred.get("污染物种类"), pollutant):
                continue
            item = dict(cred)
            case = self._case_by_credential(cred.get("凭据编号"))
            item["case"] = self._case_summary(case) if case else None
            plan = self._plan_for_case(case) if case else None
            item["plan"] = self._plan_summary(plan) if plan else None
            result.append(item)
        return result

    def list_cases(
        self,
        *,
        credential_code: str | None = None,
        plot: str | None = None,
        pollutant: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        result = []
        for case in store.rows(CASE_MODULE):
            if credential_code and str(credential_code).strip() != str(case.get("凭据编号")):
                continue
            if plot and str(plot).strip().casefold() not in str(case.get("地块编号", "")).casefold():
                continue
            if pollutant and not pollutant_matches(case.get("污染物种类"), pollutant):
                continue
            if status and case.get("当前状态") != status:
                continue
            result.append(self._case_detail(case))
        return sorted(result, key=lambda row: int(row.get("id", 0)), reverse=True)

    def track(self, ref: str) -> dict[str, Any]:
        """统一追踪入口：原选择可以是凭据编号、办理单号、评级记录 id、事项编号或方案号。"""
        ref = str(ref or "").strip()
        bundle: dict[str, Any] = {"ref": ref, "found": False}
        if not ref:
            return bundle

        cred = self._find_credential(ref)
        case = self._find_case(ref)
        risk = self._find_risk(ref)
        plan = self._find_plan(ref)

        if risk is not None and cred is None:
            cred = self._credential_for_risk(risk)
        if cred is not None and case is None:
            case = self._case_by_credential(cred.get("凭据编号"))
        if case is None and plan is not None:
            # 从修复方案侧（方案号 / 方案上的凭据编号、办理单号）反查办理单，
            # 保证另一处页面拿着原方案选择也能查到办理位置。
            case = next(
                (
                    c for c in store.rows(CASE_MODULE)
                    if c.get("办理单号") == plan.get("立项办理单号")
                    or c.get("凭据编号") == plan.get("凭据编号")
                    or c.get("关联方案id") == plan.get("id")
                ),
                None,
            )
            if case is not None and cred is None:
                cred = self._find_credential(case.get("凭据编号") or "")
        if case is not None and plan is None:
            plan = self._plan_for_case(case)

        related_risks: list[dict[str, Any]] = []
        matter = (case or {}).get("事项编号") or (risk or {}).get("事项编号") or (cred or {}).get("事项编号")
        if matter:
            related_risks = [
                dict(row) for row in store.rows(RISK_MODULE) if row.get("事项编号") == matter
            ]

        bundle.update(
            found=any(obj is not None for obj in (cred, case, risk, plan)),
            credential=cred,
            case=self._case_detail(case) if case else None,
            risk=risk,
            plan=plan,
            related_risks=related_risks,
            window=self._window_for_case(case) if case else None,
        )
        return bundle

    def approval_window(self) -> dict[str, Any]:
        windows = [self._window_for_case(case) for case in store.rows(CASE_MODULE)]
        windows = [item for item in windows if item is not None]
        return {
            "generated_at": now_text(),
            "items": sorted(windows, key=lambda item: item["case_id"]),
            "summary": {
                "cases": len(windows),
                "east_ready": sum(1 for item in windows if item["can_approve_east"]),
                "west_corrected": sum(1 for item in windows if item.get("west_review")),
                "combine_ready": sum(1 for item in windows if item["can_combine"]),
                "east_effective": sum(1 for item in windows if item["east_effective"]),
                "combined_effective": sum(1 for item in windows if item["combined_effective"]),
            },
        }

    # ---------- 凭据签发 ----------

    def issue_credential_for_risk(
        self, risk_grade_id: int, actor: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        risk = store.find(RISK_MODULE, int(risk_grade_id))
        if risk is None:
            return None, f"分级结果 {risk_grade_id} 不存在或已归档"
        if not self._risk_approved(risk):
            return None, (
                f"{risk.get('关联地块')} {risk.get('污染物种类')}（{risk.get('适用区域', '未分区')}）"
                f"评级尚未核准（当前状态：{risk.get('status')}），不能签发立项凭据"
            )

        existing = self._credential_for_risk(risk)
        if existing is not None:
            return existing, (
                f"该核准评级版本的立项凭据已签发：{existing['凭据编号']}"
                f"（{existing['适用区域']} / {existing['评级版本']}），可直接用于提交立项"
            )

        code = self._build_credential_code(risk)
        with store.edit(CREDENTIAL_MODULE):
            creds = store.rows(CREDENTIAL_MODULE)
            if any(c.get("凭据编号") == code for c in creds):
                code = f"{code}-{_next_id(creds)}"
            cred = {
                "id": _next_id(creds),
                "凭据编号": code,
                "事项编号": risk.get("事项编号") or f"RISK-{risk.get('关联地块')}-{_next_id(creds)}",
                "地块编号": risk.get("关联地块", ""),
                "污染物种类": risk.get("污染物种类", ""),
                "适用区域": risk.get("适用区域") or "全地块",
                "来源评级记录id": risk["id"],
                "评级版本": risk.get("评级版本", ""),
                "核准结论": f"{risk.get('污染物种类')}（{risk.get('适用区域', '全地块')}）"
                           f"{risk.get('风险等级', risk.get('status'))}，核准立项",
                "核准状态": "已核准",
                "签发人": risk.get("核准人") or actor or "市生态环境局风险分级核准窗口",
                "签发日期": today_text(),
                "凭据状态": "有效",
                "核销办理单号": None,
                "核销方案id": None,
                "核销时间": None,
                "备注说明": "凭据绑定单一评级版本与适用区域；同一轮凭据只能核销一份当前方案",
            }
            creds.append(cred)
        return cred, f"已取得经过核准的立项凭据 {code}，可在修复方案中凭该凭据提交立项"

    # ---------- 负责人凭原凭据提交一次立项 ----------

    def submit_case(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        code = str(payload.get("credential_code") or "").strip()
        if not code:
            return None, "缺少风险立项凭据编号，无法受理立项"
        actor = str(payload.get("actor") or "项目负责人").strip() or "项目负责人"

        with store.multi_edit(CREDENTIAL_MODULE, CASE_MODULE, PLAN_MODULE) as tx:
            creds = tx[CREDENTIAL_MODULE]
            cases = tx[CASE_MODULE]
            plans = tx[PLAN_MODULE]

            cred = next((c for c in creds if c.get("凭据编号") == code), None)
            if cred is None:
                return None, f"立项凭据 {code} 不存在，请先在风险分级中选中事项并取得核准凭据"
            if cred.get("核准状态") != "已核准":
                return None, f"立项凭据 {code} 尚未核准，修复方案不能受理"

            existing = next((c for c in cases if c.get("凭据编号") == code), None)
            if existing is not None:
                # 两个标签页 / 重复点击：同一原凭据的正常提交幂等落到同一张办理单，
                # 绝不创建第二份方案、不第二次核销凭据。
                self._add_event(
                    existing, actor, "重复提交",
                    f"另一标签页以相同原凭据 {code} 正常提交；办理单 {existing['办理单号']} "
                    f"已受理（{existing['当前状态']}），本次幂等返回，未重复核销",
                    kind="duplicate",
                )
                existing["重复提交次数"] = int(existing.get("重复提交次数", 0)) + 1
                existing["最近更新时间"] = now_text()
                plan = next((p for p in plans if p.get("id") == existing.get("关联方案id")), None)
                return (
                    {"duplicated": True, "case": existing, "plan": plan, "credential": cred},
                    f"同一原凭据的立项已提交（办理单 {existing['办理单号']}，状态："
                    f"{existing['当前状态']}）；重复提交已被拦截，凭据仅核销一份方案",
                )

            if cred.get("凭据状态") == "已核销" and cred.get("核销办理单号"):
                linked = next((c for c in cases if c.get("办理单号") == cred.get("核销办理单号")), None)
                if linked is not None:
                    return (
                        {"duplicated": True, "case": linked,
                         "plan": next((p for p in plans if p.get("id") == linked.get("关联方案id")), None),
                         "credential": cred},
                        f"凭据 {code} 已被办理单 {linked['办理单号']} 核销，不能再用于新方案",
                    )

            risk = self._risk_by_id(cred.get("来源评级记录id"))
            zone = cred.get("适用区域") or EAST_ZONE
            basis = self._basis_from_risk(risk, code) if risk else self._basis_from_credential(cred)
            now = now_text()
            case_id = _next_id(cases)
            plan_id = _next_id(plans)
            case_no = f"LXBA-{str(cred.get('地块编号', 'PLOT'))}-{case_id:03d}"
            plan_no = f"REMEDY-{plan_id:03d}"

            plan_values = payload.get("plan") if isinstance(payload.get("plan"), dict) else {}
            pollutant = cred.get("污染物种类", "污染事项")
            plan = {
                "id": plan_id,
                "status": "审批中",
                "pending": True,
                "abnormal": False,
                "关联地块": cred.get("地块编号", ""),
                "修复目标": str(plan_values.get("修复目标") or self._default_target(cred)),
                "修复技术": str(plan_values.get("修复技术") or "分区原位稳定化+表层换土修复"),
                "修复周期": str(plan_values.get("修复周期") or "按东区专项审批工期核定"),
                "投资估算": str(plan_values.get("投资估算") or "待审批核定"),
                "编制人": str(plan_values.get("编制人") or actor),
                "编制日期": today_text(),
                "备注说明": (
                    f"凭风险立项凭据 {code} 受理；本次只申请原{zone}（{pollutant}，"
                    f"{cred.get('评级版本', '')}），原评级依据快照冻结保留，"
                    f"西区更正不得覆盖本东区原批准"
                ),
                "凭据编号": code,
                "立项办理单号": case_no,
                "事项编号": cred.get("事项编号", ""),
                "适用区域": zone,
                "评级版本": cred.get("评级版本", ""),
                "评级依据快照": {zone: basis},
                "合办区域": [],
                "合办版本依据": {},
                "受理时间": now,
            }
            plans.append(plan)

            case = {
                "id": case_id,
                "办理单号": case_no,
                "凭据编号": code,
                "事项编号": cred.get("事项编号", ""),
                "地块编号": cred.get("地块编号", ""),
                "污染物种类": pollutant,
                "申请区域": [zone],
                "当前状态": "已受理",
                "受理时间": now,
                "最近更新时间": now,
                "关联方案id": plan_id,
                "方案编号": plan_no,
                "版本依据": {zone: basis},
                "合办版本依据": {},
                "合办": False,
                "重复提交次数": 0,
                "审批轮次": [
                    {
                        "轮次": 1,
                        "类型": f"{zone}单独立项",
                        "区域": zone,
                        "凭据编号": code,
                        "评级版本": cred.get("评级版本", ""),
                        "状态": "已受理",
                        "时间": now,
                        "操作人": actor,
                        "说明": "负责人回到原复核事项，凭已核准原凭据提交一次立项；方案中只申请原"
                                + zone,
                    }
                ],
                "事件": [
                    {"时间": now, "操作人": actor, "动作": "提交立项", "类型": "submit",
                     "内容": f"凭原凭据 {code} 提交{zone}立项，生成方案 {plan_no}，已受理待审批"}
                ],
            }
            cases.append(case)

            cred["凭据状态"] = "已核销"
            cred["核销办理单号"] = case_no
            cred["核销方案id"] = plan_id
            cred["核销时间"] = now

        return (
            {"duplicated": False, "case": case, "plan": plan, "credential": cred},
            f"修复方案已受理凭据 {code}：{zone}立项办理单 {case_no} 已获受理（审批未结束），"
            f"关联方案 {plan_no}；同一凭据仅核销本份方案",
        )

    # ---------- 评级员提交西区更正复核（同一事项的新版本、不同适用范围） ----------

    def submit_recheck(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        actor = str(payload.get("actor") or payload.get("评级人") or "评级员").strip()
        base_id = payload.get("base_risk_grade_id") or payload.get("来源评级记录id")

        with store.multi_edit(RISK_MODULE, CASE_MODULE) as tx:
            risks = tx[RISK_MODULE]
            cases = tx[CASE_MODULE]

            base = None
            if base_id:
                base = next((r for r in risks if r.get("id") == int(base_id)), None)
            matter = str(payload.get("事项编号") or (base or {}).get("事项编号") or "").strip()
            plot = str(payload.get("地块编号") or (base or {}).get("关联地块") or "").strip()
            pollutant = str(
                payload.get("污染物种类") or (base or {}).get("污染物种类") or ""
            ).strip()
            zone = str(payload.get("适用区域") or payload.get("区域") or WEST_ZONE).strip()
            if not matter or not plot or not pollutant:
                return None, "复核结果缺少事项编号/地块/污染物，且无法从原复核记录继承"

            same_matter = [r for r in risks if r.get("事项编号") == matter]
            next_version = max((version_number(r.get("评级版本")) for r in same_matter), default=1) + 1
            version = str(payload.get("评级版本") or f"V{next_version}（复核更正）")
            risk_level = str(payload.get("风险等级") or "高风险").strip()
            now = now_text()
            review = {
                "id": _next_id(risks),
                "status": "复核待确认",
                "pending": True,
                "abnormal": risk_level == "高风险",
                "关联地块": plot,
                "污染物种类": pollutant,
                "污染程度": str(payload.get("污染程度") or "重度污染"),
                "风险等级": risk_level,
                "管控建议": str(
                    payload.get("管控建议")
                    or f"{zone}复核风险上调，须与原区域评级版本分区核对后纳入同次审批"
                ),
                "评级人": str(payload.get("评级人") or actor),
                "评级日期": today_text(),
                "备注说明": str(
                    payload.get("复核结论")
                    or payload.get("备注说明")
                    or f"评级员提交{zone}风险更正复核，{pollutant}风险等级提高为{risk_level}"
                ),
                "事项编号": matter,
                "适用区域": zone,
                "评级版本": version,
                "复核类型": "风险更正复核",
                "基于评级记录id": base["id"] if base else None,
                "复核轮次": next_version,
                "提交时间": now,
            }
            risks.append(review)

            for case in cases:
                if case.get("事项编号") == matter:
                    self._add_event(
                        case, actor, "西区复核更正",
                        f"评级员提交{zone}复核 {version}（分级记录 id={review['id']}，"
                        f"风险等级 {risk_level}）；该事项现有适用范围不同的复核记录",
                        kind="recheck",
                    )
                    case["最近更新时间"] = now

        return review, (
            f"复核结果已提交：{plot} {pollutant} {zone} {version}（记录 #{review['id']}）；"
            f"同一地块同一铅事项现存在东区原核准版与{zone}更正版两份适用范围不同的复核"
        )

    # ---------- 审批窗口动作 ----------

    def approve_east(self, case_no: str, actor: str | None = None) -> tuple[dict[str, Any] | None, str]:
        """办理凭据核准的原区域独立立项。

        主场景中原凭据绑定东区 V1，因此该动作即「审批窗口办理东区」；
        对其他区域（如全地块）凭据同样按其原适用区域办理，规则一致。
        """
        actor = actor or "审批窗口"
        with store.multi_edit(CASE_MODULE, PLAN_MODULE, CREDENTIAL_MODULE) as tx:
            cases = tx[CASE_MODULE]
            plans = tx[PLAN_MODULE]
            creds = tx[CREDENTIAL_MODULE]
            case = next((c for c in cases if c.get("办理单号") == case_no), None)
            if case is None:
                return None, f"立项办理单 {case_no} 不存在"

            if case.get("当前状态") == "两区已生效":
                return self._approval_payload(case, plans), "两区合办已生效，无需再单独办理原区域立项"
            if case.get("当前状态") in ("东区已生效", "原区域已生效") or str(case.get("当前状态", "")).endswith("已生效") and not case.get("合办"):
                return self._approval_payload(case, plans), (
                    f"办理单 {case_no} 的原区域立项已独立生效，原批准持续有效，重复审批未产生变更"
                )

            zone_label, original_basis = self._original_basis(case)
            if not original_basis:
                return None, "办理单缺少原评级版本依据，不能办理审批"

            now = now_text()
            case["当前状态"] = f"{zone_label}已生效" if zone_label != EAST_ZONE else "东区已生效"
            case["原区域生效时间"] = now
            case["东区生效时间"] = now if zone_label == EAST_ZONE else case.get("东区生效时间")
            case["最近更新时间"] = now
            for round_item in case.get("审批轮次", []):
                if round_item.get("轮次") == 1:
                    round_item["状态"] = "已核准生效"
                    round_item["审批时间"] = now
                    round_item["审批人"] = actor
                    round_item["审批意见"] = (
                        f"依据原凭据 {case.get('凭据编号')} 绑定的{zone_label} "
                        f"{original_basis.get('评级版本')} 核准版本办理，{zone_label}立项独立生效"
                    )
            self._add_event(
                case, actor, f"{zone_label}审批通过",
                f"审批窗口按原凭据{zone_label} {original_basis.get('评级版本')} 核准办理"
                f"{zone_label}，原区域立项独立生效；其他区域新复核不覆盖该原批准",
                kind="approve-east",
            )

            plan = next((p for p in plans if p.get("id") == case.get("关联方案id")), None)
            if plan is not None:
                plan["status"] = "已审批"
                plan["pending"] = False
                plan["原区域审批时间"] = now
                plan["东区审批时间"] = now if zone_label == EAST_ZONE else plan.get("东区审批时间")
                plan["生效范围"] = zone_label
                plan["审批凭据状态"] = f"{zone_label}已生效"

            cred = next((c for c in creds if c.get("凭据编号") == case.get("凭据编号")), None)
            if cred is not None:
                cred["核销结果"] = f"{zone_label}立项已独立生效"

        return self._approval_payload(case, plans), (
            f"审批窗口已办理{zone_label}：办理单 {case_no} 原立项依据 "
            f"{original_basis.get('评级版本')} 核准版本独立生效；已生效方案保留原评级依据快照，"
            "其他区域新复核未覆盖该原批准"
        )

    @staticmethod
    def _original_basis(case: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """返回原凭据锁定的（区域名, 版本依据）；主场景为东区 V1。"""
        bases = case.get("版本依据", {}) or {}
        east = bases.get(EAST_ZONE)
        if east is not None:
            return EAST_ZONE, east
        primary_zone = (case.get("申请区域") or [None])[0]
        if primary_zone and bases.get(primary_zone) is not None:
            return str(primary_zone), bases[primary_zone]
        for zone, basis in bases.items():
            return str(zone), basis
        return EAST_ZONE, {}

    def combine_west(
        self, case_no: str, body: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        body = body or {}
        actor = str(body.get("actor") or "审批窗口").strip()
        west_id = body.get("west_risk_grade_id")

        with store.multi_edit(CASE_MODULE, PLAN_MODULE, RISK_MODULE) as tx:
            cases = tx[CASE_MODULE]
            plans = tx[PLAN_MODULE]
            risks = tx[RISK_MODULE]
            case = next((c for c in cases if c.get("办理单号") == case_no), None)
            if case is None:
                return None, f"立项办理单 {case_no} 不存在"

            west = None
            if west_id:
                west = next((r for r in risks if r.get("id") == int(west_id)), None)
                if west is None:
                    return None, f"西区复核记录 {west_id} 不存在"
                if west.get("事项编号") != case.get("事项编号"):
                    return None, "指定的西区复核与原铅事项不是同一事项，不能合办"
            else:
                west_candidates = [
                    r for r in risks
                    if r.get("事项编号") == case.get("事项编号")
                    and WEST_ZONE in str(r.get("适用区域", ""))
                ]
                west = sorted(west_candidates, key=lambda r: int(r.get("id", 0)))[-1:] or None
                west = west[0] if west else None

            if west is None:
                return None, (
                    "尚未发现同一事项的西区复核更正记录；请评级员先提交提高西区风险的复核结果，"
                    "再用原凭据办理东西区合办"
                )

            existing_west = case.get("合办版本依据", {}).get(WEST_ZONE)
            if existing_west and int(existing_west.get("risk_grade_id", -1)) == int(west["id"]):
                return self._approval_payload(case, plans), (
                    f"办理单 {case_no} 已按西区 {west.get('评级版本')}（记录 #{west['id']}）合办，"
                    "重复合办请求未产生新版本"
                )
            if case.get("当前状态") == "两区已生效":
                return self._approval_payload(case, plans), "两区合办审批已生效，无需重复合办"

            east_basis = case.get("版本依据", {}).get(EAST_ZONE) or next(
                iter(case.get("版本依据", {}).values()), {}
            )
            west_basis = self._basis_from_risk(west, case.get("凭据编号"))
            now = now_text()

            case.setdefault("合办版本依据", {})[WEST_ZONE] = west_basis
            regions = list(case.get("申请区域", []))
            for zone in (EAST_ZONE, WEST_ZONE):
                if zone not in regions:
                    regions.append(zone)
            case["申请区域"] = regions
            case["合办"] = True
            case["当前状态"] = "合办审批中"
            case["最近更新时间"] = now
            case["合办发起时间"] = now

            round_no = len(case.get("审批轮次", [])) + 1
            case.setdefault("审批轮次", []).append({
                "轮次": round_no,
                "类型": "东西区合办后续审批",
                "区域": "东区+西区",
                "凭据编号": case.get("凭据编号"),
                "区域版本": {
                    EAST_ZONE: f"{east_basis.get('评级版本')}（评级记录 #{east_basis.get('risk_grade_id')}）",
                    WEST_ZONE: f"{west_basis.get('评级版本')}（评级记录 #{west['id']}）",
                },
                "状态": "待审批",
                "时间": now,
                "操作人": actor,
                "说明": "以原凭据把东西两区合在同次后续审批；东区沿用原核准版本，西区采用更正复核版本，分区留痕",
            })
            self._add_event(
                case, actor, "发起合办",
                f"沿用原凭据 {case.get('凭据编号')} 发起东西区合办：东区 {east_basis.get('评级版本')}"
                f" / 西区 {west.get('评级版本')}（#{west['id']}），待合办审批",
                kind="combine",
            )

            plan = next((p for p in plans if p.get("id") == case.get("关联方案id")), None)
            if plan is not None:
                appended = plan.setdefault("合办区域", [])
                if WEST_ZONE not in appended:
                    appended.append(WEST_ZONE)
                plan.setdefault("合办版本依据", {})[WEST_ZONE] = west_basis
                plan["合办审批单号"] = case.get("办理单号")
                plan["合办状态"] = "合办审批中"

        return self._approval_payload(case, plans), (
            f"已用原编号 {case.get('凭据编号')} 发起东西区合办（办理单 {case_no}）："
            f"东区采用 {east_basis.get('评级版本')}，西区采用 {west.get('评级版本')}（记录 #{west['id']}），"
            "两区复核版本已分别记录，等待合办审批"
        )

    def approve_combined(
        self, case_no: str, actor: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        actor = actor or "审批窗口"
        with store.multi_edit(CASE_MODULE, PLAN_MODULE) as tx:
            cases = tx[CASE_MODULE]
            plans = tx[PLAN_MODULE]
            case = next((c for c in cases if c.get("办理单号") == case_no), None)
            if case is None:
                return None, f"立项办理单 {case_no} 不存在"
            if not case.get("合办"):
                return None, "该办理单尚未发起东西区合办，不能核准合办审批"
            if case.get("当前状态") == "两区已生效":
                return self._approval_payload(case, plans), "东西区合办审批已生效，重复核准未产生变更"

            now = now_text()
            case["当前状态"] = "两区已生效"
            case["合办生效时间"] = now
            case["最近更新时间"] = now
            for round_item in case.get("审批轮次", []):
                if round_item.get("类型") == "东西区合办后续审批" and round_item.get("状态") == "待审批":
                    round_item["状态"] = "已核准生效"
                    round_item["审批时间"] = now
                    round_item["审批人"] = actor
                    round_item["审批意见"] = "两区各自采用的复核版本核对无误，合办后续审批通过"
            self._add_event(
                case, actor, "合办审批通过",
                "东西区合办后续审批核准：东区保留原 V1 批准依据，西区按 V2 更正版本并入同一办理单",
                kind="approve-combined",
            )

            plan = next((p for p in plans if p.get("id") == case.get("关联方案id")), None)
            if plan is not None:
                plan["status"] = "已审批"
                plan["pending"] = False
                plan["合办审批时间"] = now
                plan["生效范围"] = "东区+西区"

        return self._approval_payload(case, plans), (
            f"合办审批已通过：办理单 {case_no} 东西两区均生效，"
            "东区原评级依据与西区更正版本在同一原编号下分别可查"
        )

    # ---------- 内部辅助 ----------

    def _risk_approved(self, risk: dict[str, Any]) -> bool:
        if risk.get("核准状态") == "已核准":
            return True
        return risk.get("status") in APPROVED_RISK_STATUSES and not risk.get("pending")

    def _build_credential_code(self, risk: dict[str, Any]) -> str:
        plot = str(risk.get("关联地块", "PLOT")).strip()
        pollutant = pollutant_tokens(risk.get("污染物种类")) or ["污染"]
        zone = str(risk.get("适用区域") or "全地块").strip()
        return f"LX-{plot}-{pollutant[0]}-{zone}-{int(risk.get('id', 0)):03d}"

    def _basis_from_risk(self, risk: dict[str, Any] | None, credential_code: str | None = None) -> dict[str, Any]:
        if not risk:
            return {}
        return {
            "risk_grade_id": risk.get("id"),
            "事项编号": risk.get("事项编号", ""),
            "地块编号": risk.get("关联地块", ""),
            "污染物种类": risk.get("污染物种类", ""),
            "适用区域": risk.get("适用区域", ""),
            "评级版本": risk.get("评级版本", ""),
            "风险等级": risk.get("风险等级", ""),
            "记录状态": risk.get("status", ""),
            "评级人": risk.get("评级人", ""),
            "评级日期": risk.get("评级日期", ""),
            "核准人": risk.get("核准人", ""),
            "核准日期": risk.get("核准日期", ""),
            "凭据编号": credential_code or "",
        }

    def _basis_from_credential(self, cred: dict[str, Any]) -> dict[str, Any]:
        return {
            "risk_grade_id": cred.get("来源评级记录id"),
            "事项编号": cred.get("事项编号", ""),
            "地块编号": cred.get("地块编号", ""),
            "污染物种类": cred.get("污染物种类", ""),
            "适用区域": cred.get("适用区域", ""),
            "评级版本": cred.get("评级版本", ""),
            "风险等级": cred.get("核准结论", ""),
            "记录状态": cred.get("核准状态", ""),
            "凭据编号": cred.get("凭据编号", ""),
            "签发人": cred.get("签发人", ""),
            "签发日期": cred.get("签发日期", ""),
        }

    def _default_target(self, cred: dict[str, Any]) -> str:
        return (
            f"{cred.get('污染物种类', '污染物')}（{cred.get('适用区域', '原区域')}）"
            f"风险管控与修复，依据{cred.get('评级版本', '核准版本')}确定修复目标"
        )

    def _add_event(
        self, case: dict[str, Any], actor: str, action: str, content: str, *, kind: str = "note"
    ) -> None:
        case.setdefault("事件", []).append(
            {"时间": now_text(), "操作人": actor, "动作": action, "类型": kind, "内容": content}
        )

    def _risk_by_id(self, risk_id: Any) -> dict[str, Any] | None:
        try:
            return store.find(RISK_MODULE, int(risk_id)) if risk_id is not None else None
        except (TypeError, ValueError):
            return None

    def _find_credential(self, ref: str) -> dict[str, Any] | None:
        creds = store.rows(CREDENTIAL_MODULE)
        exact = next((c for c in creds if c.get("凭据编号") == ref), None)
        if exact:
            return exact
        if ref.isdigit():
            return next((c for c in creds if c.get("id") == int(ref)), None)
        return None

    def _find_case(self, ref: str) -> dict[str, Any] | None:
        cases = store.rows(CASE_MODULE)
        return next(
            (c for c in cases if c.get("办理单号") == ref or c.get("凭据编号") == ref or str(c.get("id")) == ref),
            None,
        )

    def _find_risk(self, ref: str) -> dict[str, Any] | None:
        risks = store.rows(RISK_MODULE)
        if ref.isdigit():
            found = next((r for r in risks if r.get("id") == int(ref)), None)
            if found:
                return found
        return next((r for r in risks if r.get("事项编号") == ref), None)

    def _find_plan(self, ref: str) -> dict[str, Any] | None:
        plans = store.rows(PLAN_MODULE)
        match = re.fullmatch(r"REMEDY-(\d+)", ref, flags=re.IGNORECASE)
        if match:
            return next((p for p in plans if p.get("id") == int(match.group(1))), None)
        if ref.isdigit():
            return next((p for p in plans if p.get("id") == int(ref)), None)
        return next((p for p in plans if str(p.get("备注说明", "")).find(ref) >= 0), None)

    def _credential_for_risk(self, risk: dict[str, Any]) -> dict[str, Any] | None:
        creds = store.rows(CREDENTIAL_MODULE)
        return next(
            (c for c in creds if c.get("来源评级记录id") == risk.get("id")),
            next(
                (
                    c for c in creds
                    if c.get("事项编号") == risk.get("事项编号")
                    and c.get("适用区域") == risk.get("适用区域")
                ),
                None,
            ),
        )

    def _case_by_credential(self, code: str | None) -> dict[str, Any] | None:
        if not code:
            return None
        return next((c for c in store.rows(CASE_MODULE) if c.get("凭据编号") == code), None)

    def _case_for_risk(self, risk: dict[str, Any]) -> dict[str, Any] | None:
        for case in store.rows(CASE_MODULE):
            if case.get("事项编号") == risk.get("事项编号"):
                return case
        cred = self._credential_for_risk(risk)
        return self._case_by_credential(cred.get("凭据编号") if cred else None)

    def _plan_for_case(self, case: dict[str, Any] | None) -> dict[str, Any] | None:
        if not case:
            return None
        return store.find(PLAN_MODULE, int(case.get("关联方案id"))) if case.get("关联方案id") else None

    def _case_summary(self, case: dict[str, Any] | None) -> dict[str, Any] | None:
        if not case:
            return None
        return {
            "id": case.get("id"),
            "办理单号": case.get("办理单号"),
            "当前状态": case.get("当前状态"),
            "凭据编号": case.get("凭据编号"),
            "关联方案id": case.get("关联方案id"),
            "方案编号": case.get("方案编号"),
            "申请区域": case.get("申请区域", []),
            "合办": bool(case.get("合办")),
        }

    def _plan_summary(self, plan: dict[str, Any] | None) -> dict[str, Any] | None:
        if not plan:
            return None
        return {
            "id": plan.get("id"),
            "方案编号": f"REMEDY-{int(plan.get('id', 0)):03d}",
            "status": plan.get("status"),
            "关联地块": plan.get("关联地块"),
            "适用区域": plan.get("适用区域"),
        }

    def _case_detail(self, case: dict[str, Any]) -> dict[str, Any]:
        detail = dict(case)
        plan = self._plan_for_case(case)
        detail["plan"] = self._plan_summary(plan) if plan else None
        detail["window"] = self._window_for_case(case)
        return detail

    def _approval_payload(self, case: dict[str, Any], plans: list[dict[str, Any]]) -> dict[str, Any]:
        plan = next((p for p in plans if p.get("id") == case.get("关联方案id")), None)
        return {"case": dict(case), "plan": plan, "credential": None}

    def _window_for_case(self, case: dict[str, Any] | None) -> dict[str, Any] | None:
        if not case:
            return None
        matter = case.get("事项编号")
        risks = [r for r in store.rows(RISK_MODULE) if r.get("事项编号") == matter]
        east_basis = case.get("版本依据", {}).get(EAST_ZONE) or next(
            (b for z, b in case.get("版本依据", {}).items() if EAST_ZONE in str(z)), None
        )
        west_review = None
        west_basis = case.get("合办版本依据", {}).get(WEST_ZONE)
        if west_basis:
            west_review = next(
                (r for r in risks if r.get("id") == west_basis.get("risk_grade_id")), None
            )
        if west_review is None:
            west_candidates = [r for r in risks if WEST_ZONE in str(r.get("适用区域", ""))]
            west_review = sorted(west_candidates, key=lambda r: int(r.get("id", 0)))[-1] if west_candidates else None

        status = case.get("当前状态", "")
        original_round_done = any(
            round_item.get("轮次") == 1 and round_item.get("状态") == "已核准生效"
            for round_item in case.get("审批轮次", [])
        )
        # east_effective 表示「凭据原区域已独立生效」；主场景原区域即东区。
        east_effective = (
            status in ("东区已生效", "两区已生效")
            or (str(status).endswith("已生效") and not case.get("合办"))
            or original_round_done
        )
        combined_effective = status == "两区已生效"
        east_ready = bool(east_basis) and (
            east_basis.get("记录状态") in APPROVED_RISK_STATUSES
            or east_basis.get("核准状态") == "已核准"
            or bool(east_basis.get("核准人"))
        )
        can_approve_east = east_ready and not east_effective and status != "两区已生效"
        can_combine = west_review is not None and not case.get("合办") and status != "两区已生效"
        can_approve_combined = bool(case.get("合办")) and status == "合办审批中"

        if combined_effective:
            verdict = (
                f"办理单 {case.get('办理单号')} 已完成东西区合办生效："
                f"东区沿用 {east_basis.get('评级版本') if east_basis else '原版本'}，"
                f"西区采用 {west_basis.get('评级版本') if west_basis else (west_review.get('评级版本') if west_review else '新版本')}。"
            )
        elif can_approve_combined:
            verdict = (
                "东西区合办申请已受理、等待合办审批；审批窗口可核准同次后续审批，"
                "两区版本依据已分别锁定。"
            )
        elif east_effective and west_review is not None and not case.get("合办"):
            verdict = (
                f"东区已凭原凭据 {case.get('凭据编号')} 的 {east_basis.get('评级版本') if east_basis else ''} 独立生效；"
                f"西区刚有 {west_review.get('评级版本')} 更正，需用原编号发起合办后续审批后才能并入，"
                "普通重复提交不会自动合并西区。"
            )
        elif can_approve_east and west_review is None:
            verdict = (
                f"审批窗口当前可直接办理{EAST_ZONE}独立立项：原凭据 {case.get('凭据编号')} 绑定的"
                f"东区 {east_basis.get('评级版本') if east_basis else ''} 已核准；"
                "正常提交不带合办选项时只办理东区。"
            )
        elif can_approve_east and west_review is not None:
            verdict = (
                f"东区原批准仍可先行独立办理（{east_basis.get('评级版本') if east_basis else ''}）；"
                f"同时西区已有 {west_review.get('评级版本')} 更正，可选择沿用原编号合办两区。"
                "两个标签页用相同原凭据普通提交只会幂等回到本办理单，不会自动合办或重复核销。"
            )
        else:
            verdict = f"办理单 {case.get('办理单号')} 当前状态：{status}，请按审批轮次处理。"

        return {
            "case_id": case.get("id"),
            "case_no": case.get("办理单号"),
            "credential_code": case.get("凭据编号"),
            "matter_no": matter,
            "plot": case.get("地块编号"),
            "pollutant": case.get("污染物种类"),
            "case_status": status,
            "plain_submit_scope": [EAST_ZONE],
            "applied_regions": case.get("申请区域", []),
            "east_basis": east_basis,
            "west_review": dict(west_review) if west_review else None,
            "west_basis": west_basis or None,
            "east_ready": east_ready,
            "east_effective": east_effective,
            "combined": bool(case.get("合办")),
            "combined_effective": combined_effective,
            "can_approve_east": can_approve_east,
            "can_combine": can_combine,
            "can_approve_combined": can_approve_combined,
            "available_actions": [
                action
                for action, allowed in (
                    ("approve-east", can_approve_east),
                    ("combine-west", can_combine),
                    ("approve-combined", can_approve_combined),
                )
                if allowed
            ],
            "verdict": verdict,
        }


initiation_service = RiskInitiationService()
