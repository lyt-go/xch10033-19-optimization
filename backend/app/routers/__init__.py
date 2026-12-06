"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

风险立项办理路由含 /api/risk-initiation/cases 等两段固定路径，必须排在
通用资源路由（/api/{module}/{entry_id}，entry_id 为 int）之前注册。
"""
from __future__ import annotations

from app.routers import initiation, resource

ROUTERS = [initiation, resource]
