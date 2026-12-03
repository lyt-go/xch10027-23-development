"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

固定前缀的专用路由（release/analysis/stats）必须排在通用资源路由 resource 之前：
resource 的 ``GET /api/{module}/{entry_id}`` 中 entry_id 声明为 int，虽然校验失败
会返回 422，但路由匹配发生在参数校验之前，会抢先拦截 /api/analysis/dashboard 这类
两段式固定路径。
"""
from __future__ import annotations

from app.routers import release, analysis, stats, resource

ROUTERS = [release, analysis, stats, resource]
