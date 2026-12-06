"""风险分级领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

在通用分级流转之外，风险分级记录还携带稳定的「事项编号 / 适用区域 / 评级版本」，
支撑按地块+污染物+区域定位可立项事项，以及同一地块铅、砷事项分开、东西区复核
版本分开的办理要求。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class RiskGradeService(BaseModuleService):
    MODULE = "risk_grade"
    ENTITY = "分级结果"
    OPERATION_TERM = "风险评估"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "关联地块", "污染物种类", "污染程度", "风险等级", "管控建议",
        "评级人", "评级日期", "备注说明",
        # 立项链路的稳定定位字段（追加在通用字段之后，兼容旧列表与导出）
        "事项编号", "适用区域", "评级版本", "复核类型", "核准人", "核准日期",
    ]
    REQUIRED_FIELDS = ["关联地块", "污染物种类", "污染程度"]
    STATUS_ORDER = ["待评级", "已评级", "复核待确认", "低风险", "中风险", "高风险", "已核准"]
    ACTION_RULES = {
        "风险评估": "已评级",
        "等级划分": "低风险",
        "管控建议": "中风险",
        "复核确认": "高风险",
    }
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 「签发立项凭据」是跨模块办理动作：凭据与分级版本的一致性校验放在
        # 风险立项领域服务的同一写事务内完成，这里不再走基类的单模块事务，
        # 避免嵌套写事务争抢 SQLite 写锁。
        if action == "签发立项凭据":
            from app.services.risk_initiation import initiation_service

            return initiation_service.issue_credential_for_risk(entry_id)
        return super().run_action(entry_id, action)
