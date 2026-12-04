"""业务路由汇总：专用协调路由先注册，通用资源路由按模块 key 分派。"""
from __future__ import annotations

from app.routers import dissemination, resource

# 顺序敏感：dissemination 的 /api/dissemination/... 多段路径必须先于
# resource 的 /api/{module}/{entry_id} 动态路由匹配。
ROUTERS = [dissemination, resource]
