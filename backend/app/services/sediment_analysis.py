"""沉积物分析领域服务：链接浮游生物、底栖生物和栖息地制图。

沉积检测状态核验（app.services.release.ReleaseWorkflowService）会读取本模块的
结构化检出字段（断面/深度层/目标物/检出状态/检测限/报告版本等），并兼容旧的
中文自由文本（重金属指标、采样深度）解析。
"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.services.release import ReleaseWorkflowService
from app.store import store

# 新增的沉积检出核验结构化字段：通用登记接口也允许写入，导出 CSV 时一并带出。
DETECTION_FIELDS = [
    "关联排查单号", "断面编号", "深度层", "目标物", "样品编号", "同号编号",
    "检出状态", "核验状态", "证据采信", "检测限", "检测限数值", "检测限单位",
    "测定值", "报告编号", "报告版本", "版本组", "版本状态", "被替代于报告编号",
    "实验室", "采样位置", "采样人", "采样日期", "采样方式", "采样出处",
    "分析结论", "核验说明",
]


class SedimentAnalysisService(BaseModuleService):
    MODULE = "sediment_analysis"
    ENTITY = "沉积物样品"
    OPERATION_TERM = "开始分析"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "采样站点", "采样深度", "粒度组成", "有机碳含量", "重金属指标",
        "分析人", "分析日期", "备注说明",
        *DETECTION_FIELDS,
    ]
    REQUIRED_FIELDS = ["采样站点", "采样深度", "粒度组成"]
    STATUS_ORDER = ["待分析", "分析中", "已提交", "已复核"]
    ACTION_RULES = {"开始分析": "分析中", "提交结果": "已提交", "复核通过": "已复核"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        verifier = ReleaseWorkflowService()
        for item in items:
            site = item.get("采样站点", "")
            plankton = CrossModule.plankton_by_station(store, site)
            benthos = CrossModule.benthos_by_station(store, site)
            habitat = CrossModule.habitat_maps(store, site)
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_habitat"] = len(habitat)
            # 列表上直接给出三态核验结论：未采样/待实验/有效未检出/检出/超限。
            verdict = verifier.classify(item)
            item["_verify_state"] = verdict["state"]
            item["_verify_admissible"] = verdict["admissible"]
            item["_verify_reason"] = verdict["reason"]
        return items, total

    def _create_entry(self, values):
        entry, missing = super()._create_entry(values)
        if entry is not None:
            # 通用登记若带了检出信息，立刻落核验结论，避免“未检出”被当成零值。
            verdict = ReleaseWorkflowService().classify(entry)
            entry["核验状态"] = verdict["state"]
            entry["证据采信"] = bool(verdict["admissible"])
            entry["核验说明"] = verdict["reason"]
        return entry, missing
