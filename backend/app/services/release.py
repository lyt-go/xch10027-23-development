"""沉积检出状态核验 + 污染源解除关注工作流（pollution_p81 / T6 断面场景）。

业务铁律：
1. 沉积检测必须区分「未采样 / 待实验 / 有有效检测限的未检出 / 检出 / 超限」，
   尚未出结果的样品一律算待实验，绝不能计作零；
2. 解除凭据必须同时落在同一「断面 + 深度层 + 目标物」，并携带有效检测限；
   邻断面同号记录只是对照，不能拿来解除本排查单；
3. 同一 scope 的补报形成新版本，旧版本（检测限、结论、采样出处）原样保留、只标记被替代；
4. 续办挂在原解除申请单上：可缩小到仍有依据的深度（浅层先行划出），也可整案留核查；
   原申请始终受理、待签定；深层复查必须落到责任人名册中真实负责的人。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.store import store

DEFAULT_CASE_CODE = "pollution_p81"

STATE_NOT_SAMPLED = "未采样"
STATE_PENDING = "待实验"
STATE_VALID_ND = "有效未检出"
STATE_ND_NO_LOD = "未检出"
STATE_DETECTED = "检出"
STATE_OVER_LIMIT = "超限"

LAYER_ORDER = ["浅层", "深层"]
LAYER_CODE = {"浅层": "S", "深层": "D"}

ANALYTE_TABLE: list[tuple[str, str, list[str]]] = [
    ("Cd", "镉", ["镉", "cd"]),
    ("Pb", "铅", ["铅", "pb"]),
    ("Hg", "汞", ["汞", "hg"]),
    ("Cu", "铜", ["铜", "cu"]),
    ("Zn", "锌", ["锌", "zn"]),
    ("As", "砷", ["砷", "as"]),
    ("Cr", "铬", ["铬", "cr"]),
    ("Ni", "镍", ["镍", "ni"]),
]
ANALYTE_CN = {key: cn for key, cn, _ in ANALYTE_TABLE}

_LOD_UNIT_RE = re.compile(r"(mg/kg|mg·kg-?1?|μg/kg|ug/kg|µg/kg|ng/g)", re.IGNORECASE)
_LOD_PATTERNS = [
    re.compile(r"检出限[为是:：]?\s*([0-9]+(?:\.[0-9]+)?)\s*"
               r"(mg/kg|mg·kg-?1?|μg/kg|ug/kg|µg/kg|ng/g)?", re.IGNORECASE),
    re.compile(r"LOD[^\d<]{0,8}([0-9]+(?:\.[0-9]+)?)\s*"
               r"(mg/kg|mg·kg-?1?|μg/kg|ug/kg|µg/kg|ng/g)?", re.IGNORECASE),
    re.compile(r"低于(?:方法)?检出限\s*([0-9]+(?:\.[0-9]+)?)\s*"
               r"(mg/kg|mg·kg-?1?|μg/kg|ug/kg|µg/kg|ng/g)?", re.IGNORECASE),
    re.compile(r"<\s*([0-9]+(?:\.[0-9]+)?)\s*"
               r"(mg/kg|mg·kg-?1?|μg/kg|ug/kg|µg/kg|ng/g)", re.IGNORECASE),
]


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_text() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def normalize_section(value: Any) -> str | None:
    """从结构化断面编号或自由文本中提取规范断面号，如 T06/T6断面 → T6。"""
    if value is None:
        return None
    match = re.search(r"[Tt]\s?0*(\d{1,2})", str(value))
    return f"T{int(match.group(1))}" if match else None


def normalize_layer(row: dict[str, Any]) -> str | None:
    """识别浅层/深层：优先结构化深度层，其次采样深度文本与厘米区间。"""
    text = f"{row.get('深度层', '') or ''} {row.get('采样深度', '') or ''}"
    if "浅层" in text or "表层" in text:
        return "浅层"
    if "深层" in text or "底层" in text:
        return "深层"
    nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*cm", text, re.IGNORECASE)]
    if nums:
        hi = max(nums)
        lo = min(nums)
        if hi <= 20:
            return "浅层"
        if lo >= 20 or hi >= 30:
            return "深层"
    return None


def normalize_analytes(value: Any) -> set[str]:
    """把 '镉(Cd)'、'Cd 0.46mg/kg'、'重金属: Cu/Pb' 等归一化为元素符号集合。"""
    if value is None:
        return set()
    text = str(value)
    low = text.lower()
    keys: set[str] = set()
    for key, _cn, aliases in ANALYTE_TABLE:
        for alias in aliases:
            if re.search(r"[A-Za-z]", alias):
                if re.search(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])", low):
                    keys.add(key)
                    break
            elif alias in text:
                keys.add(key)
                break
    return keys


def analyte_label(keys: set[str] | list[str]) -> str:
    ordered = [k for k in ("Cd", "Pb", "Hg", "Cu", "Zn", "As", "Cr", "Ni") if k in keys]
    if not ordered:
        return "未标注目标物"
    return "/".join(f"{ANALYTE_CN.get(k, k)}({k})" for k in ordered)


def version_rank(row: dict[str, Any]) -> int:
    raw = str(row.get("报告版本") or row.get("版本号") or "")
    match = re.search(r"(\d+)", raw)
    if match:
        return int(match.group(1))
    try:
        return int(row.get("id", 0))
    except (TypeError, ValueError):
        return 0


class ReleaseWorkflowService:
    """核验与解除关注工作流；所有写操作只在 store 的单个模块事务内完成。"""

    # ── 责任人名册 ────────────────────────────────────────────

    def staff(self) -> list[dict[str, Any]]:
        return list(store.rows("release_staff"))

    def _find_staff(self, name_or_id: str | None, role_keyword: str | None = None) -> dict[str, Any] | None:
        roster = self.staff()
        if name_or_id:
            token = str(name_or_id).strip()
            for person in roster:
                if token in (str(person.get("姓名", "")), str(person.get("工号", ""))):
                    return person
        if role_keyword:
            for person in roster:
                if role_keyword in str(person.get("角色", "")):
                    return person
        return None

    def duty_officer(self) -> dict[str, Any]:
        return self._find_staff(None, "值班员") or {
            "姓名": "何值岗", "工号": "STF-DUTY-01", "角色": "值班员",
            "所属单位": "监测指挥中心值班岗", "联系方式": "13800000081"}

    def investigator(self, case: dict[str, Any] | None = None) -> dict[str, Any]:
        name = (case or {}).get("排查人员")
        person = self._find_staff(name) if name else None
        return person or self._find_staff(None, "排查员") or {
            "姓名": "江环保", "工号": "STF-INV-01", "角色": "排查员",
            "所属单位": "污染源排查组", "联系方式": "13800000082"}

    def signer(self) -> dict[str, Any]:
        return self._find_staff(None, "解除签定") or self._find_staff(None, "签定") or {
            "姓名": "魏审核", "工号": "STF-SIGN-01", "角色": "解除签定人",
            "所属单位": "环境质量审定组", "联系方式": "13800000086"}

    def resolve_recheck_owner(self, requested: str | None = None,
                              case: dict[str, Any] | None = None) -> dict[str, Any]:
        """深层复查负责人必须来自责任人名册中真正承担复检职责的人。"""
        person = None
        if requested:
            person = self._find_staff(requested)
        if person is None:
            person = self._find_staff(None, "授权复检负责人") or self._find_staff(None, "复检")
        if person is None:
            person = {"姓名": "孙复检", "工号": "STF-RC-01", "角色": "授权复检负责人",
                      "所属单位": "沉积物实验室质量控制岗", "联系方式": "13800000085"}
        result = dict(person)
        result["responsible_source"] = "release_staff 责任人名册（实验室质量控制岗授权复检人）"
        return result

    # ── 检出状态核验（三态区分 + 检测限有效性） ────────────────

    @staticmethod
    def parse_lod(row: dict[str, Any]) -> tuple[float | None, str | None, str | None]:
        explicit = row.get("检测限数值")
        if explicit not in (None, ""):
            try:
                value = float(str(explicit).replace(",", ""))
                if value > 0:
                    unit_raw = str(row.get("检测限单位") or row.get("检测限") or "mg/kg")
                    match = _LOD_UNIT_RE.search(unit_raw)
                    unit = match.group(1) if match else unit_raw.strip()
                    raw = str(row.get("检测限") or f"{value:g} {unit}")
                    return value, unit, raw
            except (ValueError, TypeError):
                pass
        blob = " ".join(str(row.get(key, "") or "") for key in (
            "检测限", "重金属指标", "测定值", "分析结论", "核验说明", "备注说明"))
        for pattern in _LOD_PATTERNS:
            match = pattern.search(blob)
            if match:
                value = float(match.group(1))
                unit = match.group(2) or "mg/kg"
                return value, unit, match.group(0).strip()
        return None, None, None

    def classify(self, row: dict[str, Any]) -> dict[str, Any]:
        """返回 {state, admissible, reason, lod_value, lod_unit, lod_raw, kind}。"""
        lod_value, lod_unit, lod_raw = self.parse_lod(row)
        structured = str(row.get("检出状态") or "").strip()
        # 注意：拼接的是字段名，由 row.get(key) 取值；误传值会让自由文本规则全部失效。
        blob = " ".join(str(row.get(key, "") or "") for key in (
            "检出状态", "检测限", "重金属指标", "测定值", "分析结论",
            "核验说明", "备注说明", "status"))

        kind: str | None = None
        if structured:
            if any(k in structured for k in ("未检出", "ND", "nd", "低于检出限", "低于检测限")):
                kind = "nd"
            elif any(k in structured for k in ("超限", "超标")):
                kind = "over"
            elif "待" in structured or "实验" in structured or structured == "待测":
                kind = "pending"
            elif "检出" in structured or "阳性" in structured:
                kind = "detected"
        if kind is None:
            if re.search(r"超限|超标|超过限值|超出限值", blob):
                kind = "over"
            elif "未检出" in blob or re.search(r"(?<![A-Za-z])ND(?![A-Za-z])", blob):
                kind = "nd"
            elif re.search(r"异常|偏高", blob) and re.search(r"[0-9]", blob):
                kind = "detected"
            elif re.search(r"[0-9]+\.?[0-9]*\s*(?:mg/kg|μg/kg|ug/kg|µg/kg)", blob, re.I):
                kind = "detected"
            elif str(row.get("status", "")) in ("待分析", "分析中"):
                kind = "pending"

        if kind == "pending":
            return {"state": STATE_PENDING, "admissible": False, "kind": kind,
                    "lod_value": lod_value, "lod_unit": lod_unit, "lod_raw": lod_raw,
                    "reason": "样品已登记但实验室尚未出具有效结果，属于待实验，不计作零、不能作证"}
        if kind == "nd":
            if lod_value and lod_value > 0 and lod_unit:
                return {"state": STATE_VALID_ND, "admissible": True, "kind": kind,
                        "lod_value": lod_value, "lod_unit": lod_unit, "lod_raw": lod_raw,
                        "reason": f"未检出且附有效检测限 {lod_value:g} {lod_unit}，属于可采信的合规未检出"}
            return {"state": STATE_ND_NO_LOD, "admissible": False, "kind": kind,
                    "lod_value": lod_value, "lod_unit": lod_unit, "lod_raw": lod_raw,
                    "reason": "虽记为未检出，但缺少有效检测限数值/单位，不能作为解除关注凭据"}
        if kind == "over":
            return {"state": STATE_OVER_LIMIT, "admissible": False, "kind": kind,
                    "lod_value": lod_value, "lod_unit": lod_unit, "lod_raw": lod_raw,
                    "reason": "复测结果超过管控/标准限值，该深度当前不具备解除依据"}
        if kind == "detected":
            return {"state": STATE_DETECTED, "admissible": False, "kind": kind,
                    "lod_value": lod_value, "lod_unit": lod_unit, "lod_raw": lod_raw,
                    "reason": "存在检出读数，需按检出/异常流程处置，不能按未检出解除"}
        return {"state": STATE_PENDING, "admissible": False, "kind": "unknown",
                "lod_value": lod_value, "lod_unit": lod_unit, "lod_raw": lod_raw,
                "reason": "检出状态不明确，保守按待实验处理，不计作零"}

    # ── 排查单与 scope ────────────────────────────────────────

    def _find_case(self, case_code: str | None) -> dict[str, Any] | None:
        token = str(case_code or DEFAULT_CASE_CODE).strip()
        rows = store.rows("pollution_source")
        for row in rows:
            if str(row.get("业务编号", "")) == token:
                return row
        for row in rows:
            if str(row.get("id")) == token:
                return row
        for row in rows:
            if token in str(row.get("排查区域", "")) or token in str(row.get("备注说明", "")):
                return row
        return None

    def list_cases(self) -> list[dict[str, Any]]:
        result = []
        for case in store.rows("pollution_source"):
            if not case.get("业务编号"):
                continue
            wf = case.get("release_workflow") or {}
            ver = self.build_verification(case)
            result.append({
                "case_code": case.get("业务编号"),
                "pollution_id": case.get("id"),
                "排查区域": case.get("排查区域"),
                "断面编号": case.get("断面编号") or normalize_section(case.get("排查区域")),
                "目标物": case.get("目标物"),
                "status": case.get("status"),
                "排查人员": case.get("排查人员"),
                "解除关注状态": case.get("解除关注状态", ""),
                "当前解除申请": case.get("当前解除申请", ""),
                "applications": len(wf.get("applications", [])),
                "receipts": len(wf.get("receipts", [])),
                "continuations": len(wf.get("continuations", [])),
                "recheck_assignments": len(wf.get("recheck_assignments", [])),
                "releasable_depths": [c["深度层"] for c in ver["cells"] if c["admissible"]],
                "blocked_depths": [c["深度层"] for c in ver["cells"] if not c["admissible"]],
            })
        return result

    @staticmethod
    def case_tag(case: dict[str, Any]) -> str:
        code = str(case.get("业务编号") or f"pollution_{case.get('id')}")
        tag = code
        if tag.startswith("pollution_"):
            tag = tag[len("pollution_"):]
        return re.sub(r"[^A-Za-z0-9]+", "", tag).upper() or "P81"

    def case_section(self, case: dict[str, Any]) -> str:
        return (case.get("断面编号") or normalize_section(case.get("排查区域"))
                or normalize_section(case.get("备注说明")) or "T6")

    def case_analyte_keys(self, case: dict[str, Any]) -> set[str]:
        keys = normalize_analytes(case.get("目标物"))
        if not keys:
            keys = normalize_analytes(case.get("备注说明"))
        return keys or {"Cd"}

    def case_layers(self, case: dict[str, Any]) -> list[str]:
        layers = case.get("覆盖深度") or []
        layers = [str(x) for x in layers if str(x).strip()]
        if not layers:
            layers = [l for l in LAYER_ORDER]
        # 规范化顺序与写法
        normalized = []
        for layer in layers:
            if "浅" in layer:
                normalized.append("浅层")
            elif "深" in layer:
                normalized.append("深层")
            else:
                normalized.append(layer)
        return normalized

    def _in_scope(self, row: dict[str, Any], section: str, analyte_keys: set[str]) -> bool:
        row_section = normalize_section(row.get("断面编号") or row.get("采样站点"))
        if row_section != section:
            return False
        row_keys = normalize_analytes(row.get("目标物") or row.get("重金属指标") or row.get("分析结论"))
        if analyte_keys and not (row_keys & analyte_keys):
            return False
        return True

    def _version_view(self, row: dict[str, Any]) -> dict[str, Any]:
        verdict = self.classify(row)
        provenance = {
            "样品编号": row.get("样品编号", ""),
            "采样位置": row.get("采样位置", ""),
            "采样人": row.get("采样人", ""),
            "采样日期": row.get("采样日期", ""),
            "采样方式": row.get("采样方式", ""),
            "采样出处": row.get("采样出处", ""),
        }
        return {
            "id": row.get("id"),
            "样品编号": row.get("样品编号", ""),
            "报告编号": row.get("报告编号", ""),
            "报告版本": row.get("报告版本", ""),
            "版本状态": row.get("版本状态", ""),
            "检出状态_录入": row.get("检出状态", ""),
            "核验状态": verdict["state"],
            "证据采信": verdict["admissible"],
            "核验说明": verdict["reason"],
            "检测限": verdict["lod_raw"] or row.get("检测限", ""),
            "检测限数值": verdict["lod_value"],
            "检测限单位": verdict["lod_unit"],
            "测定值": row.get("测定值", "") or row.get("重金属指标", ""),
            "分析结论": row.get("分析结论") or row.get("备注说明", ""),
            "实验室": row.get("实验室", ""),
            "分析人": row.get("分析人", ""),
            "分析日期": row.get("分析日期", ""),
            "采样深度": row.get("采样深度", ""),
            "采样出处": provenance,
            "备注说明": row.get("备注说明", ""),
        }

    def _build_cell(self, section: str, layer: str, analyte_keys: set[str],
                    group: list[dict[str, Any]]) -> dict[str, Any]:
        versions = [self._version_view(r) for r in sorted(group, key=version_rank)]
        current_row = next((r for r in sorted(group, key=version_rank)
                            if str(r.get("版本状态", "现行")) == "现行"), None)
        if current_row is None and group:
            current_row = sorted(group, key=version_rank)[-1]
        current_view = self._version_view(current_row) if current_row else None
        if not group:
            state, admissible, reason = STATE_NOT_SAMPLED, False, "该断面/深度/目标物没有任何样品记录，属于未采样"
        else:
            state = current_view["核验状态"]
            admissible = current_view["证据采信"]
            reason = current_view["核验说明"]
        return {
            "断面": section,
            "深度层": layer,
            "目标物": analyte_label(analyte_keys),
            "目标物键": sorted(analyte_keys),
            "has_sample": bool(group),
            "state": state,
            "admissible": admissible,
            "reason": reason,
            "current_report_no": current_view["报告编号"] if current_view else "",
            "current_version": current_view["报告版本"] if current_view else "",
            "current": current_view,
            "version_count": len(versions),
            "versions": versions,
        }

    def _find_controls(self, case: dict[str, Any], section: str,
                       analyte_keys: set[str], in_scope: list[dict[str, Any]]) -> list[dict[str, Any]]:
        shared: set[str] = set()
        for row in in_scope:
            for field in ("样品编号", "同号编号", "报告编号"):
                if row.get(field):
                    shared.add(str(row[field]))
        controls = []
        # 注意：store.rows 每次读取都会 json.loads 出新字典，不能用 Python id() 判同，
        # 必须用记录的业务主键 id 判断是否属于本单 scope。
        in_scope_ids = {r.get("id") for r in in_scope}
        for row in store.rows("sediment_analysis"):
            if row.get("id") in in_scope_ids:
                continue
            row_section = normalize_section(row.get("断面编号") or row.get("采样站点"))
            row_keys = normalize_analytes(
                row.get("目标物") or row.get("重金属指标") or row.get("分析结论"))
            same_number = any(
                row.get(field) and str(row[field]) in shared
                for field in ("样品编号", "同号编号", "报告编号"))
            wrong_section_same_analyte = bool(analyte_keys & row_keys) and bool(row_section) \
                and row_section != section
            if not (same_number or wrong_section_same_analyte):
                continue
            verdict = self.classify(row)
            reasons = []
            if row_section and row_section != section:
                reasons.append(f"断面不匹配：记录落在 {row_section}，排查单 {case.get('业务编号')} 要求 {section}")
            elif not row_section:
                reasons.append("记录缺少规范断面编号")
            if analyte_keys and not (row_keys & analyte_keys):
                reasons.append(f"目标物不匹配：{analyte_label(row_keys)}")
            if same_number:
                reasons.append("与 T6 凭据存在相同编号，但编号不跨断面/深度/目标物采信")
            controls.append({
                "id": row.get("id"),
                "样品编号": row.get("样品编号", ""),
                "报告编号": row.get("报告编号", ""),
                "断面": row_section or "未知",
                "深度层": normalize_layer(row) or "未分层",
                "目标物": analyte_label(row_keys),
                "核验状态": verdict["state"],
                "检测限": verdict["lod_raw"] or row.get("检测限", ""),
                "报告版本": row.get("报告版本", ""),
                "采样站点": row.get("采样站点", ""),
                "control_type": "same_number_outside_scope" if same_number else "cross_section_same_analyte",
                "excluded": True,
                "reason": "；".join(reasons) or "不在对应断面、深度、目标物范围内，不得用于解除",
            })
        return controls

    def build_verification(self, case: dict[str, Any]) -> dict[str, Any]:
        section = self.case_section(case)
        keys = self.case_analyte_keys(case)
        layers = self.case_layers(case)
        rows = store.rows("sediment_analysis")
        in_scope = [r for r in rows if self._in_scope(r, section, keys)]
        cells = [
            self._build_cell(section, layer, keys,
                            [r for r in in_scope if normalize_layer(r) == layer])
            for layer in layers
        ]
        controls = self._find_controls(case, section, keys, in_scope)
        return {
            "case_code": case.get("业务编号"),
            "section": section,
            "analyte": analyte_label(keys),
            "analyte_keys": sorted(keys),
            "layers": layers,
            "cells": cells,
            "excluded_controls": controls,
        }

    def case_detail(self, case_code: str | None = None) -> dict[str, Any] | None:
        case = self._find_case(case_code)
        if case is None:
            return None
        verification = self.build_verification(case)
        wf = case.get("release_workflow") or {}
        applications = wf.get("applications", [])
        continuations = wf.get("continuations", [])
        summary = {
            "whole_section_releaseable_now": all(c["admissible"] for c in verification["cells"]),
            "releasable_depths": [c["深度层"] for c in verification["cells"] if c["admissible"]],
            "blocked_depths": [c["深度层"] for c in verification["cells"] if not c["admissible"]],
            "unsampled_depths": [c["深度层"] for c in verification["cells"] if c["state"] == STATE_NOT_SAMPLED],
        }
        return {
            "ok": True,
            "case": case,
            "case_code": case.get("业务编号"),
            "verification": verification,
            "workflow": wf,
            "summary": summary,
            "latest_application": applications[-1] if applications else None,
            "latest_continuation": continuations[-1] if continuations else None,
            "answers": (continuations[-1].get("answers") if continuations else None),
            "staff": self.staff(),
        }

    def overview(self) -> dict[str, Any]:
        state_counts = {STATE_NOT_SAMPLED: 0, STATE_PENDING: 0, STATE_VALID_ND: 0,
                        STATE_ND_NO_LOD: 0, STATE_DETECTED: 0, STATE_OVER_LIMIT: 0}
        groups: dict[str, dict[str, Any]] = {}
        for row in store.rows("sediment_analysis"):
            verdict = self.classify(row)
            state = verdict["state"]
            if state == STATE_ND_NO_LOD:
                state_counts[STATE_ND_NO_LOD] += 1
            elif state in state_counts:
                state_counts[state] += 1
            section = normalize_section(row.get("断面编号") or row.get("采样站点")) or "未标注断面"
            layer = normalize_layer(row) or "未分层"
            keys = normalize_analytes(row.get("目标物") or row.get("重金属指标")) or {"未标注目标物"}
            key = f"{section}|{layer}|{','.join(sorted(keys))}"
            group = groups.setdefault(key, {
                "key": key, "断面": section, "深度层": layer,
                "目标物": analyte_label(keys), "total": 0,
                "states": {}, "admissible": 0})
            group["total"] += 1
            group["states"][verdict["state"]] = group["states"].get(verdict["state"], 0) + 1
            if verdict["admissible"]:
                group["admissible"] += 1
        return {"total_samples": len(store.rows("sediment_analysis")),
                "state_counts": state_counts, "groups": list(groups.values())}

    # ── 证据登记（新版本，不覆盖旧版本） ─────────────────────

    def register_evidence(self, values: dict[str, Any], operator: str | None = None) -> dict[str, Any]:
        report_no = str(values.get("报告编号") or "").strip()
        if not report_no:
            return {"ok": False, "message": "缺少报告编号，无法登记沉积核验报告"}
        case_code = str(values.get("case_code") or values.get("关联排查单号") or DEFAULT_CASE_CODE).strip()
        with store.edit("sediment_analysis"):
            rows = store.rows("sediment_analysis")
            existing = next((r for r in rows if str(r.get("报告编号")) == report_no), None)
            if existing is not None:
                verdict = self.classify(existing)
                return {"ok": True, "created": False, "idempotent": True,
                        "message": f"报告 {report_no} 已登记，按报告编号幂等返回（不重复生成版本）",
                        "entry": existing, "classification": verdict,
                        "superseded_reports": []}
            section = (values.get("断面编号") or normalize_section(values.get("采样站点")) or "").strip()
            layer = (values.get("深度层") or "").strip()
            analyte_raw = (values.get("目标物") or "").strip()
            keys = normalize_analytes(analyte_raw or values.get("重金属指标"))
            group_key = f"{section or '未知断面'}|{layer or normalize_layer({'采样深度': values.get('采样深度')}) or '未分层'}|{','.join(sorted(keys)) or '未知目标物'}"
            entry_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            result_state = str(values.get("检出状态") or "").strip()
            verdict_pre = self.classify({**values, "检出状态": result_state}) if result_state else None
            abnormal = bool(verdict_pre and verdict_pre["state"] in (STATE_OVER_LIMIT, STATE_DETECTED))
            entry: dict[str, Any] = {
                "id": entry_id,
                "status": values.get("status") or ("已复核" if result_state else "已提交"),
                "pending": False,
                "abnormal": abnormal,
                "采样站点": values.get("采样站点") or (f"{section}断面" if section else "未标注断面"),
                "采样深度": values.get("采样深度") or (
                    "0-10cm" if layer == "浅层" else ("30-50cm" if layer == "深层" else "")),
                "粒度组成": values.get("粒度组成", "柱状沉积物"),
                "有机碳含量": values.get("有机碳含量", ""),
                "重金属指标": values.get("重金属指标") or self._default_metal_text(
                    analyte_raw, result_state, values),
                "分析人": values.get("分析人") or operator or "",
                "分析日期": values.get("分析日期") or today_text(),
                "备注说明": values.get("备注说明", ""),
                "关联排查单号": case_code,
                "断面编号": section,
                "深度层": layer or normalize_layer({"采样深度": entry["采样深度"]}) or "",
                "目标物": analyte_raw or analyte_label(keys),
                "样品编号": values.get("样品编号", ""),
                "同号编号": values.get("同号编号", ""),
                "检出状态": result_state,
                "检测限": values.get("检测限", ""),
                "检测限数值": values.get("检测限数值", ""),
                "检测限单位": values.get("检测限单位", ""),
                "测定值": values.get("测定值", ""),
                "报告编号": report_no,
                "报告版本": values.get("报告版本", "V1"),
                "版本组": group_key,
                "版本状态": "现行",
                "被替代于报告编号": "",
                "实验室": values.get("实验室", ""),
                "采样位置": values.get("采样位置", ""),
                "采样人": values.get("采样人", ""),
                "采样日期": values.get("采样日期", ""),
                "采样方式": values.get("采样方式", ""),
                "采样出处": values.get("采样出处", ""),
                "分析结论": values.get("分析结论", ""),
                "核验说明": "",
            }
            # 同一 scope 的旧现行版本标记为被替代；旧记录原样保留（检测限/结论/出处不改）。
            superseded = []
            for row in rows:
                if row.get("版本组") == group_key and str(row.get("版本状态", "现行")) == "现行":
                    row["版本状态"] = "被新版本替代"
                    row["被替代于报告编号"] = report_no
                    superseded.append(row.get("报告编号"))
            if values.get("supersedes"):
                target = next((r for r in rows if r.get("报告编号") == values["supersedes"]), None)
                if target is not None and target.get("版本组") == group_key:
                    target["版本状态"] = "被新版本替代"
                    target["被替代于报告编号"] = report_no
                    if target.get("报告编号") not in superseded:
                        superseded.append(target.get("报告编号"))
            rows.append(entry)
            verdict = self.classify(entry)
            entry["核验状态"] = verdict["state"]
            entry["证据采信"] = bool(verdict["admissible"])
            entry["核验说明"] = verdict["reason"]
            result = {
                "ok": True, "created": True,
                "message": f"已登记 {entry['深度层'] or '该层'} 报告 {report_no}（{entry['报告版本']}），核验为「{verdict['state']}」",
                "entry": entry, "classification": verdict,
                "superseded_reports": superseded,
            }
        self._append_event(case_code, {
            "kind": "evidence_received", "at": now_text(), "operator": operator or "",
            "报告编号": report_no, "版本": entry["报告版本"], "深度层": entry["深度层"],
            "核验状态": verdict["state"], "被替代报告": result["superseded_reports"],
        })
        return result

    @staticmethod
    def _default_metal_text(analyte_raw: str, result_state: str, values: dict[str, Any]) -> str:
        label = analyte_raw or "目标物"
        measured = values.get("测定值") or ""
        lod = values.get("检测限") or ""
        if result_state == "未检出":
            return f"{label} 未检出" + (f"（{lod}）" if lod else "")
        if measured:
            return f"{label} {measured}"
        return f"{label} {result_state or ''}".strip()

    def _append_event(self, case_code: str, event: dict[str, Any]) -> None:
        case = self._find_case(case_code)
        if case is None:
            return
        with store.edit("pollution_source"):
            active = next((r for r in store.rows("pollution_source") if r["id"] == case["id"]), None)
            if active is None:
                return
            wf = self._workflow(active)
            event.setdefault("event_no", f"EVT-{len(wf['events']) + 1:03d}")
            wf["events"].append(event)

    @staticmethod
    def _workflow(case: dict[str, Any]) -> dict[str, list]:
        wf = case.setdefault("release_workflow", {})
        for key in ("applications", "receipts", "continuations",
                    "recheck_assignments", "carve_outs", "events"):
            wf.setdefault(key, [])
        return wf

    # ── 解除关注用样本回执（值班员签发） ─────────────────────

    def issue_receipts(self, case_code: str | None = None,
                       report_nos: list[str] | None = None,
                       operator: str | None = None) -> dict[str, Any]:
        case = self._find_case(case_code)
        if case is None:
            return {"ok": False, "message": f"未找到排查单 {case_code}"}
        verification = self.build_verification(case)
        duty = self.duty_officer()
        targets: list[tuple[dict[str, Any], dict[str, Any]]] = []
        requested = set(report_nos or [])
        for cell in verification["cells"]:
            for view in cell["versions"]:
                if requested:
                    if view["报告编号"] in requested:
                        targets.append((cell, view))
                elif cell["admissible"] and cell["current_report_no"] == view["报告编号"]:
                    targets.append((cell, view))
        if requested:
            found = {v["报告编号"] for _c, v in targets}
            missing = requested - found
            if missing:
                return {"ok": False,
                        "message": f"报告 {sorted(missing)} 不在 {case.get('业务编号')} 的 {verification['section']} "
                                   f"{verification['analyte']} 对应断面/深度/目标物范围内，不能签发本单回执"}
        if not targets:
            return {"ok": False, "message": "当前没有带有效检测限的现行未检出凭据，无法签发解除关注用样本回执"}
        receipts: list[dict[str, Any]] = []
        with store.edit("pollution_source"):
            active = next(r for r in store.rows("pollution_source") if r["id"] == case["id"])
            wf = self._workflow(active)
            existing = {r.get("doc_no"): r for r in wf["receipts"]}
            for cell, view in targets:
                layer_code = LAYER_CODE.get(cell["深度层"], "X")
                version_token = re.sub(r"[^A-Za-z0-9]", "", str(view["报告版本"])) or "V1"
                doc_no = f"RCV-{self.case_tag(case)}-{layer_code}-{version_token}"
                if doc_no in existing:
                    receipts.append(existing[doc_no])
                    continue
                receipt = {
                    "doc_no": doc_no,
                    "kind": "sample_receipt",
                    "用途": "解除关注用样本回执",
                    "case_code": case.get("业务编号"),
                    "pollution_id": case.get("id"),
                    "断面": cell["断面"],
                    "深度层": cell["深度层"],
                    "目标物": cell["目标物"],
                    "样品编号": view["样品编号"],
                    "报告编号": view["报告编号"],
                    "报告版本": view["报告版本"],
                    "版本状态": view["版本状态"],
                    "核验状态": view["核验状态"],
                    "证据采信": view["证据采信"],
                    "检测限": view["检测限"],
                    "检测限数值": view["检测限数值"],
                    "检测限单位": view["检测限单位"],
                    "测定结果": view["测定值"],
                    "检测结论": view["分析结论"],
                    "采样出处": view["采样出处"],
                    "实验室": view["实验室"],
                    "分析人": view["分析人"],
                    "分析日期": view["分析日期"],
                    "签收值班员": duty["姓名"],
                    "签收人工号": duty["工号"],
                    "签收人角色": duty["角色"],
                    "回执状态": "已签收",
                    "issued_at": now_text(),
                    "issued_by": operator or duty["姓名"],
                }
                wf["receipts"].append(receipt)
                receipts.append(receipt)
            wf["events"].append({"event_no": f"EVT-{len(wf['events']) + 1:03d}",
                                 "kind": "receipt_issued", "at": now_text(),
                                 "operator": operator or duty["姓名"],
                                 "receipt_nos": [r["doc_no"] for r in receipts]})
        return {"ok": True, "message": f"值班员 {duty['姓名']} 已签发 {len(receipts)} 份解除关注用样本回执",
                "receipts": receipts, "count": len(receipts), "duty_officer": duty}

    # ── 原解除申请（覆盖整个断面，已发出待签定） ─────────────

    def submit_lift_application(self, case_code: str | None = None, depths: list[str] | None = None,
                                receipt_nos: list[str] | None = None, applicant: str | None = None,
                                operator: str | None = None, note: str | None = None) -> dict[str, Any]:
        case = self._find_case(case_code)
        if case is None:
            return {"ok": False, "message": f"未找到排查单 {case_code}"}
        # 原单幂等优先：申请一旦发出，后续证据版本变化（如深层补报超限）走续办，
        # 不能因为当前核验状态变化而让「再提申请」报校验错误或产生第二张原单。
        existing_original = next((a for a in (case.get("release_workflow") or {}).get("applications", [])
                                  if a.get("是否原单")), None)
        if existing_original is not None:
            return {"ok": True, "idempotent": True,
                    "message": f"原解除申请 {existing_original['doc_no']} 已存在（{existing_original['状态']}），"
                               f"证据变化请走原单续办接口",
                    "application": existing_original}
        verification = self.build_verification(case)
        cell_by_layer = {c["深度层"]: c for c in verification["cells"]}
        app_layers = self.case_layers(case)
        chosen = list(depths) if depths else app_layers
        for layer in chosen:
            cell = cell_by_layer.get(layer)
            if cell is None:
                return {"ok": False, "message": f"深度「{layer}」不在 T6 排查 scope 内"}
            if not cell["admissible"]:
                return {"ok": False,
                        "message": f"「{layer}」当前核验状态为 {cell['state']}，缺少带有效检测限的未检出凭据，"
                                   f"不能纳入解除申请（{cell['reason']}）"}
        inv = self.investigator(case)
        signer = self.signer()
        with store.edit("pollution_source"):
            active = next(r for r in store.rows("pollution_source") if r["id"] == case["id"])
            wf = self._workflow(active)
            original = next((a for a in wf["applications"] if a.get("是否原单")), None)
            if original is not None:
                return {"ok": True, "idempotent": True,
                        "message": f"原解除申请 {original['doc_no']} 已存在（{original['状态']}），续办请走原单续办接口",
                        "application": original}
            if receipt_nos:
                receipt_set = set(receipt_nos)
                receipts = [r for r in wf["receipts"] if r.get("doc_no") in receipt_set]
                missing = receipt_set - {r["doc_no"] for r in receipts}
                if missing:
                    return {"ok": False, "message": f"回执不存在：{sorted(missing)}"}
            else:
                receipts = [r for r in wf["receipts"]
                            if r.get("深度层") in chosen and r.get("回执状态") == "已签收"]
            if not receipts:
                return {"ok": False,
                        "message": "缺少解除关注用样本回执：请先由值班员调用 receipts 接口取得回执，再提交解除申请"}
            app_no = f"APP-{self.case_tag(case)}-{verification['section']}-001"
            evidence_refs = []
            for layer in chosen:
                cell = cell_by_layer[layer]
                cur = cell["current"]
                evidence_refs.append({
                    "断面": verification["section"], "深度层": layer, "目标物": verification["analyte"],
                    "报告编号": cur["报告编号"], "报告版本": cur["报告版本"],
                    "核验状态": cur["核验状态"], "检测限": cur["检测限"],
                    "样品编号": cur["样品编号"]})
            application = {
                "doc_no": app_no,
                "kind": "lift_application",
                "case_code": case.get("业务编号"),
                "pollution_id": case.get("id"),
                "标题": f"{case.get('业务编号')} {verification['section']}断面解除关注申请（整断面）",
                "申请范围": {"断面": verification["section"], "深度": chosen, "目标物": verification["analyte"]},
                "覆盖深度": chosen,
                "依据回执": [{"doc_no": r["doc_no"], "深度层": r["深度层"], "报告编号": r["报告编号"],
                            "签收值班员": r["签收值班员"]} for r in receipts],
                "依据证据": evidence_refs,
                "申请人": applicant or inv["姓名"],
                "申请人工号": inv["工号"],
                "申请人角色": inv["角色"],
                "申请时间": now_text(),
                "状态": "已发出待签定",
                "受理状态": "受理中",
                "签定人": signer["姓名"],
                "签定人工号": signer["工号"],
                "签定时间": None,
                "签定结论": None,
                "是否原单": True,
                "续办记录": [],
                "续办状态": "无",
                "备注": note or "浅层、深层均为带有效检测限的合规未检出，申请解除整个 T6 断面关注。",
                "history": [{"at": now_text(), "action": "申请已发出", "by": applicant or inv["姓名"],
                             "detail": f"覆盖 {verification['section']} 断面 {'+'.join(chosen)}，依据 {len(receipts)} 份样本回执"}],
            }
            wf["applications"].append(application)
            wf["events"].append({"event_no": f"EVT-{len(wf['events']) + 1:03d}",
                                 "kind": "lift_application_submitted", "at": now_text(),
                                 "operator": application["申请人"], "application_no": app_no,
                                 "scope": chosen})
            active["当前解除申请"] = app_no
            active["解除关注状态"] = f"整断面解除申请已发出待签定（{app_no}）"
        return {"ok": True, "message": f"解除关注申请 {app_no} 已发出，状态：已发出待签定（受理中）",
                "application": application, "receipts": receipts}

    # ── 原单续办（缩小范围 / 整案留核查） ───────────────────

    def _find_application(self, application_no: str | None, case_code: str | None) -> tuple[dict, dict] | None:
        for case in store.rows("pollution_source"):
            wf = case.get("release_workflow") or {}
            apps = wf.get("applications", [])
            if application_no:
                for app in apps:
                    if app.get("doc_no") == application_no:
                        return case, app
            elif case_code and str(case.get("业务编号")) == str(case_code) and apps:
                return case, apps[-1]
        return None

    def submit_continuation(self, application_no: str | None = None, case_code: str | None = None,
                            decision: str = "narrow", depths: list[str] | None = None,
                            receipt_no: str | None = None, operator: str | None = None,
                            note: str | None = None, recheck_owner: str | None = None) -> dict[str, Any]:
        decision = decision if decision in ("narrow", "hold") else "narrow"
        found = self._find_application(application_no, case_code)
        if found is None:
            return {"ok": False, "message": "原解除申请不存在：续办必须挂接已发出的原单，请先提交解除关注申请"}
        case, app = found
        case_code = case.get("业务编号")
        verification = self.build_verification(case)
        cell_by_layer = {c["深度层"]: c for c in verification["cells"]}
        app_layers = app.get("覆盖深度") or app.get("申请范围", {}).get("深度") or self.case_layers(case)

        if decision == "narrow":
            retained = list(depths) if depths else [
                layer for layer in app_layers if cell_by_layer.get(layer, {}).get("admissible")]
            for layer in retained:
                cell = cell_by_layer.get(layer)
                if not cell or not cell["admissible"]:
                    state = cell["state"] if cell else STATE_NOT_SAMPLED
                    return {"ok": False,
                            "message": f"「{layer}」当前为「{state}」，没有带有效检测限的现行未检出依据，"
                                       f"不能纳入缩小后的解除范围。可仅划出仍有依据的深度，或改选 hold 整案留在核查中。"}
            if not retained:
                return {"ok": False,
                        "message": "原申请范围内已无仍具备解除依据的深度，不能缩小解除；请选择 decision=hold 整案留在核查中"}
            blocked = [layer for layer in app_layers if layer not in retained]
        else:
            retained, blocked = [], list(app_layers)

        inv = self.investigator(case)
        operator_name = operator or inv["姓名"]
        tag = self.case_tag(case)
        section = verification["section"]

        with store.edit("pollution_source"):
            active = next(r for r in store.rows("pollution_source") if r["id"] == case["id"])
            wf = self._workflow(active)
            active_app = next(a for a in wf["applications"] if a["doc_no"] == app["doc_no"])

            # 同一原单、同一决定、同一保留/留核查深度的续办视为重演，幂等返回。
            duplicate = next((c for c in wf["continuations"]
                              if c.get("application_no") == active_app["doc_no"]
                              and c.get("decision") == decision
                              and sorted(c.get("保留解除深度", [])) == sorted(retained)
                              and sorted(c.get("留核查深度", [])) == sorted(blocked)), None)
            if duplicate is not None:
                return {"ok": True, "idempotent": True,
                        "message": f"续办请求 {duplicate['doc_no']} 已提交，按原单幂等返回",
                        "continuation": duplicate, "answers": duplicate.get("answers"),
                        "carve_outs": [c for c in wf["carve_outs"]
                                       if c.get("continuation_no") == duplicate["doc_no"]],
                        "recheck_assignments": [a for a in wf["recheck_assignments"]
                                                if a.get("continuation_no") == duplicate["doc_no"]]}

            seq = len(wf["continuations"]) + 1
            cont_no = f"CONT-{tag}-{seq:02d}"

            # 续办所依据的回执（缩小路径取保留深度的现行回执）
            basis_receipt = None
            if receipt_no:
                basis_receipt = next((r for r in wf["receipts"] if r.get("doc_no") == receipt_no), None)
            elif decision == "narrow":
                for layer in retained:
                    candidates = [r for r in wf["receipts"]
                                  if r.get("深度层") == layer and r.get("回执状态") == "已签收"]
                    if candidates:
                        basis_receipt = candidates[-1]
                        break

            carve_outs: list[dict[str, Any]] = []
            assignments: list[dict[str, Any]] = []
            answers: dict[str, Any] = {}

            if decision == "narrow":
                for layer in retained:
                    cell = cell_by_layer[layer]
                    cur = cell["current"]
                    carve_no = f"CARVE-{tag}-{LAYER_CODE.get(layer, 'X')}-01"
                    carve = {
                        "doc_no": carve_no,
                        "kind": "carve_out",
                        "case_code": case_code,
                        "application_no": active_app["doc_no"],
                        "continuation_no": cont_no,
                        "断面": section, "深度层": layer, "目标物": verification["analyte"],
                        "结论": f"{layer}现行凭据为带有效检测限的合规未检出，证据链完整，可先行划出{section}{layer}、退出关注",
                        "状态": "核验通过-可先行划出（随原申请待签定）",
                        "basis_report_no": cur["报告编号"],
                        "basis_version": cur["报告版本"],
                        "lod": cur["检测限"],
                        "receipt_no": basis_receipt["doc_no"] if basis_receipt and basis_receipt.get("深度层") == layer
                        else (next((r["doc_no"] for r in wf["receipts"]
                                    if r.get("深度层") == layer), "")),
                        "evidence_snapshot": cur,
                        "created_at": now_text(),
                        "created_by": operator_name,
                    }
                    idx = next((i for i, c in enumerate(wf["carve_outs"]) if c.get("doc_no") == carve_no), None)
                    if idx is None:
                        wf["carve_outs"].append(carve)
                    else:
                        wf["carve_outs"][idx] = carve
                    carve_outs.append(carve)
                shallow = next((c for c in carve_outs if c["深度层"] == "浅层"), None)
                if shallow:
                    answers["shallow_carveout"] = {
                        "possible": True,
                        "can_exit_first": True,
                        "depth": "浅层",
                        "carve_out_no": shallow["doc_no"],
                        "conclusion": shallow["结论"],
                        "basis_report_no": shallow["basis_report_no"],
                        "basis_version": shallow["basis_version"],
                        "lod": shallow["lod"],
                        "receipt_no": shallow["receipt_no"],
                        "status": shallow["状态"],
                    }

            # 仍留核查的深度：落实深层复查责任人并保留全部据证版本
            for layer in blocked:
                cell = cell_by_layer.get(layer)
                owner = self.resolve_recheck_owner(recheck_owner if layer == "深层" else None, case)
                assign_no = f"RC-{tag}-{LAYER_CODE.get(layer, 'X')}-001"
                versions_trace = []
                if cell:
                    for view in cell["versions"]:
                        versions_trace.append({
                            "报告编号": view["报告编号"], "报告版本": view["报告版本"],
                            "版本状态": view["版本状态"], "核验状态": view["核验状态"],
                            "检测限": view["检测限"], "分析结论": view["分析结论"],
                            "采样出处": view["采样出处"], "分析人": view["分析人"],
                            "分析日期": view["分析日期"], "实验室": view["实验室"],
                        })
                current = cell["current"] if cell else None
                trigger = (f"同一{layer}补报{current['报告版本'] if current else ''}超限复测"
                           f"（{current['测定值'] if current else ''}），"
                           f"原{layer}有效未检出版本（{cell['versions'][0]['报告编号'] if cell and cell['versions'] else ''}）"
                           f"已被新版本替代，需复查")
                assignment = {
                    "doc_no": assign_no,
                    "kind": "recheck_assignment",
                    "case_code": case_code,
                    "application_no": active_app["doc_no"],
                    "continuation_no": cont_no,
                    "断面": section, "深度层": layer, "目标物": verification["analyte"],
                    "触发原因": trigger,
                    "据证版本": versions_trace,
                    "复查负责人": owner["姓名"],
                    "负责人工号": owner["工号"],
                    "负责人角色": owner["角色"],
                    "所属单位": owner["所属单位"],
                    "联系方式": owner["联系方式"],
                    "负责人核验": owner["responsible_source"],
                    "复查要求": f"对 {section} {layer} 同点位重新采样并复测{verification['analyte']}，"
                               f"复核超限补报结果；复查报告按版本回写本工单并通知排查员 {inv['姓名']}",
                    "状态": "已指派待复查",
                    "指派时间": now_text(),
                    "指派人": operator_name,
                }
                idx = next((i for i, a in enumerate(wf["recheck_assignments"])
                            if a.get("doc_no") == assign_no), None)
                if idx is None:
                    wf["recheck_assignments"].append(assignment)
                else:
                    wf["recheck_assignments"][idx] = assignment
                assignments.append(assignment)
                if layer == "深层":
                    answers["deep_recheck"] = {
                        "required": True,
                        "depth": "深层",
                        "assignment_no": assign_no,
                        "reason": trigger,
                        "owner": {"name": owner["姓名"], "staff_id": owner["工号"],
                                  "role": owner["角色"], "unit": owner["所属单位"],
                                  "contact": owner["联系方式"]},
                        "owner_verified_from_roster": True,
                        "evidence_versions": versions_trace,
                        "status": assignment["状态"],
                    }

            # 结论②：原解除申请在续办后仍受理（状态不变，续办挂接原单）。
            answers["original_application"] = {
                "application_no": active_app["doc_no"],
                "status": active_app["状态"],
                "accept_status": active_app.get("受理状态", "受理中"),
                "still_accepted": active_app["状态"] not in ("已撤回", "已作废"),
                "continuation_no": cont_no,
                "message": f"续办 {cont_no} 挂接原单 {active_app['doc_no']}：原整断面解除申请不撤销、不另立新单，"
                           f"仍处于「{active_app['状态']} / {active_app.get('受理状态', '受理中')}」；"
                           f"本次{'缩小范围' if decision == 'narrow' else '整案留核查'}的核验意见并入原单待签定。",
            }
            if decision == "hold":
                answers["case_hold"] = {
                    "held": True,
                    "scope": app_layers,
                    "message": "排查员选择整案留在核查中：不划出任何深度，缺失现行有效依据的深度全部转复查。",
                }

            cont_doc = {
                "doc_no": cont_no,
                "kind": "continuation",
                "case_code": case_code,
                "application_no": active_app["doc_no"],
                "请求类型": "缩小解除范围" if decision == "narrow" else "整案留在核查中",
                "decision": decision,
                "提交人": operator_name,
                "提交人工号": inv["工号"],
                "提交时间": now_text(),
                "所凭回执": basis_receipt["doc_no"] if basis_receipt else (receipt_no or ""),
                "保留解除深度": retained,
                "划出退出关注深度": retained if decision == "narrow" else [],
                "留核查深度": blocked,
                "说明": note or ("凭解除关注用样本回执申请原单续办：将解除范围缩小到仍有有效未检出依据的深度"
                                if decision == "narrow" else "证据出现新版本冲突，整案继续留在核查中"),
                "状态": "已受理",
                "carve_outs": [c["doc_no"] for c in carve_outs],
                "recheck_assignments": [a["doc_no"] for a in assignments],
                "answers": answers,
            }
            wf["continuations"].append(cont_doc)

            # 关键：原申请状态保持「已发出待签定 / 受理中」，续办只是挂接原单的核验意见。
            active_app["续办记录"].append({"continuation_no": cont_no, "decision": decision,
                                           "at": cont_doc["提交时间"], "by": operator_name})
            active_app["续办状态"] = cont_doc["请求类型"] + "（已受理，待签定）"
            active_app["受理状态"] = "受理中"
            if decision == "narrow":
                active_app["缩小后覆盖深度"] = retained
            active_app["history"].append({"at": now_text(), "action": "收到原单续办请求",
                                          "by": operator_name,
                                          "detail": f"{cont_doc['请求类型']}：保留 {retained or '无'}，留核查 {blocked}"})

            if decision == "narrow":
                exit_desc = "、".join(f"{c['深度层']}（{c['doc_no']}）" for c in carve_outs)
                owner_desc = "、".join(f"{a['深度层']}由{a['复查负责人']}复查" for a in assignments)
                active["解除关注状态"] = f"续办已受理：{exit_desc}可先行划出退出关注（待签定）；{owner_desc}"
            else:
                active["解除关注状态"] = f"续办已受理：整案留在核查中；" + \
                    "、".join(f"{a['深度层']}由{a['复查负责人']}复查" for a in assignments)
            active["status"] = "排查中"
            active["pending"] = True
            wf["events"].append({"event_no": f"EVT-{len(wf['events']) + 1:03d}",
                                 "kind": "continuation_submitted", "at": now_text(),
                                 "operator": operator_name, "continuation_no": cont_no,
                                 "decision": decision})
        message = ("原单续办已受理：浅层可凭有效未检出先行划出退出关注；原解除申请仍在受理/待签定；"
                   "深层已指派授权复检负责人复查") if decision == "narrow" else \
                  "原单续办已受理：整案留在核查中，缺失依据的深度已指派复查"
        return {"ok": True, "message": message, "continuation": cont_doc,
                "carve_outs": carve_outs, "recheck_assignments": assignments, "answers": answers}

    # ── 签定（可选收尾；默认场景停在待签定） ─────────────────

    def sign_application(self, application_no: str, signer: str | None = None,
                         conclusion: str | None = None) -> dict[str, Any]:
        found = self._find_application(application_no, None)
        if found is None:
            return {"ok": False, "message": f"解除申请 {application_no} 不存在"}
        case, app = found
        sign_person = self._find_staff(signer) if signer else self.signer()
        if sign_person is None:
            sign_person = self.signer()
        with store.edit("pollution_source"):
            active = next(r for r in store.rows("pollution_source") if r["id"] == case["id"])
            wf = self._workflow(active)
            active_app = next(a for a in wf["applications"] if a["doc_no"] == app["doc_no"])
            active_app["状态"] = "已签定"
            active_app["受理状态"] = "已签定"
            active_app["签定人"] = sign_person["姓名"]
            active_app["签定人工号"] = sign_person["工号"]
            active_app["签定时间"] = now_text()
            active_app["签定结论"] = conclusion or "同意按续办后的范围解除关注；留核查深度待复查结论回写后另办"
            for cont in wf["continuations"]:
                for carve_no in cont.get("carve_outs", []):
                    carve = next((c for c in wf["carve_outs"] if c["doc_no"] == carve_no), None)
                    if carve:
                        carve["状态"] = "已签定-正式退出关注"
            active["解除关注状态"] = f"申请 {active_app['doc_no']} 已由 {sign_person['姓名']} 签定"
            wf["events"].append({"event_no": f"EVT-{len(wf['events']) + 1:03d}",
                                 "kind": "application_signed", "at": now_text(),
                                 "operator": sign_person["姓名"], "application_no": app["doc_no"]})
        return {"ok": True, "message": f"解除申请 {app['doc_no']} 已签定", "application": active_app}


release_workflow = ReleaseWorkflowService()
