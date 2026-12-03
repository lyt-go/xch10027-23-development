#!/usr/bin/env python3
"""pollution_p81 / T6 断面「沉积检出状态核验 + 解除关注续办」端到端场景脚本。

按任务规定的操作顺序驱动真实 HTTP 接口（仅用标准库，系统 python3 即可运行）：

  1. 为同一 T6 断面浅层、深层各登记一份带有效检测限的合规未检出报告（V1）；
  2. 留一笔邻断面 T7「同号」未检出作为对照（不得被 pollution_p81 采信）；
  3. 值班员签发解除关注用样本回执；
  4. 提交覆盖整个 T6 断面（浅+深）的解除关注申请（已发出、尚未签定）；
  5. 实验室补报同一深层的超限复测 V2（与原深层 V1 形成不同版本，旧版本保留）；
  6. 从原单 APP-P81-T6-001 提交续办：缩小到仍有依据的浅层；
  7. 核验三个结论：浅层能否先行划出、原解除是否仍受理、深层由谁复查；
  8. 反向校验：深层超限后不能再纳入缩小解除；T7 同号报告不能签发本单回执。

用法：
  python3 scripts/scenario_walkthrough.py [BASE_URL]
默认 BASE_URL=http://127.0.0.1:8000。所有写入按业务编号/原单内容幂等；
完整时序断言在干净库上运行可得到 25/25，在已演完的库上重跑时早期步骤会按
历史凭据（V1 版本链）校验，不会把后补的 V2 误当成申请时的状态。
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
CASE = "pollution_p81"

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(condition), detail))
    print(f"[{'PASS' if condition else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def call(method: str, path: str, body: dict | None = None) -> dict:
    url = f"{BASE_URL}{path}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return {"ok": False, "message": f"HTTP {exc.code}: {payload[:300]}"}


def evidence(**overrides) -> dict:
    payload = {
        "case_code": CASE,
        "断面编号": "T6",
        "目标物": "镉(Cd)",
        "实验室": "国家海洋环境监测中心沉积物实验室",
        "分析人": "吴地质",
        "分析日期": "2026-11-25",
        "采样人": "周沉积",
        "采样日期": "2026-11-20",
        **overrides,
    }
    return call("POST", "/api/release/evidence", {"values": payload, "operator": "周沉积"})


def main() -> int:
    print(f"== 场景演练目标：{BASE_URL}  排查单 {CASE} ==")
    health = call("GET", "/api/health")
    check("后端健康检查", health.get("ok") is True, str(health.get("modules")) + " 个模块")

    # ── 步骤 1：T6 浅层有效未检出 V1 ─────────────────────────
    shallow = evidence(
        采样站点="T6断面", 采样深度="0-10cm", 粒度组成="粉砂质泥",
        深度层="浅层", 样品编号="P81-T6-S1",
        检出状态="未检出", 检测限="0.02 mg/kg", 检测限数值="0.02", 检测限单位="mg/kg",
        测定值="<0.02 mg/kg", 报告编号="RPT-P81-T6-S-V1", 报告版本="V1",
        分析日期="2026-11-25",
        采样位置="T6-S点位 35.62N,120.45E", 采样方式="箱式采泥器0.1m²",
        分析结论="浅层镉未检出，低于方法检出限0.02mg/kg，符合解除关注凭据要求")
    s_cls = shallow.get("classification", {})
    check("T6浅层 V1 登记为有效未检出（带检测限）",
          shallow.get("ok") and s_cls.get("state") == "有效未检出" and s_cls.get("admissible") is True,
          f"{shallow.get('message')} / {s_cls.get('reason')}")

    # ── 步骤 2：T6 深层有效未检出 V1 ─────────────────────────
    deep_v1 = evidence(
        采样站点="T6断面", 采样深度="30-50cm", 粒度组成="黏质粉砂",
        深度层="深层", 样品编号="P81-T6-D1",
        检出状态="未检出", 检测限="0.03 mg/kg", 检测限数值="0.03", 检测限单位="mg/kg",
        测定值="<0.03 mg/kg", 报告编号="RPT-P81-T6-D-V1", 报告版本="V1",
        分析日期="2026-11-26",
        采样位置="T6-D柱状点位 35.60N,120.47E", 采样方式="柱状采样器",
        分析结论="深层镉未检出，低于方法检出限0.03mg/kg，合规")
    d1_cls = deep_v1.get("classification", {})
    check("T6深层 V1 登记为有效未检出（带检测限）",
          deep_v1.get("ok") and d1_cls.get("state") == "有效未检出" and d1_cls.get("admissible") is True,
          deep_v1.get("message", ""))

    # ── 步骤 3：邻断面 T7 同号未检出对照 ───────────────────────
    decoy = evidence(
        采样站点="T7邻断面", 采样深度="30-50cm",
        断面编号="T7", 深度层="深层", 样品编号="P81-T6-D1",
        检出状态="未检出", 检测限="0.03 mg/kg", 检测限数值="0.03", 检测限单位="mg/kg",
        测定值="<0.03 mg/kg", 报告编号="RPT-P81-T7-D-V1", 报告版本="V1",
        实验室="某地方监测实验室", 分析人="钱复测", 分析日期="2026-11-27",
        采样位置="T7邻断面点位", 备注说明="邻断面同号未检出对照：编号相同但断面不同，不得拿来解除 pollution_p81")
    check("邻断面T7同号未检出已留作对照", decoy.get("ok")
          and decoy.get("classification", {}).get("state") == "有效未检出", decoy.get("message", ""))

    matrix0 = call("GET", f"/api/release/verification?case_code={CASE}")
    cells0 = {c["深度层"]: c for c in matrix0.get("verification", {}).get("cells", [])}
    controls0 = matrix0.get("verification", {}).get("excluded_controls", [])
    # 申请时点的依据是两层 V1 有效未检出；用版本链断言，干净库与重演库都成立。
    v1_basis = {}
    for layer, report in (("浅层", "RPT-P81-T6-S-V1"), ("深层", "RPT-P81-T6-D-V1")):
        cell = cells0.get(layer, {})
        v1 = next((v for v in cell.get("versions", []) if v.get("报告编号") == report), None)
        v1_basis[layer] = bool(v1 and v1.get("核验状态") == "有效未检出" and v1.get("证据采信") is True)
    check("申请前 T6 浅/深两层 V1 均为带检测限的可采信未检出",
          all(v1_basis.values()), str(v1_basis))
    t7_controls = [c for c in controls0 if c.get("断面") == "T7"]
    check("T7同号记录被识别为跨断面对照并排除",
          len(t7_controls) == 1 and t7_controls[0].get("excluded") is True
          and "断面不匹配" in t7_controls[0].get("reason", ""),
          t7_controls[0].get("reason") if t7_controls else "未找到 T7 对照")
    check("T6 自身凭据未被误列为对照",
          all(c.get("断面") == "T7" for c in controls0),
          f"对照条数={len(controls0)}")

    # 反向校验：T7 报告不能签发 pollution_p81 的回执
    bad_receipt = call("POST", f"/api/release/cases/{CASE}/receipts",
                       {"report_nos": ["RPT-P81-T7-D-V1"], "operator": "何值岗"})
    check("邻断面报告不能签发本单解除回执", bad_receipt.get("ok") is False,
          bad_receipt.get("message", ""))

    # ── 步骤 4：值班员针对两份 V1 凭据签发样本回执 ─────────────
    receipts = call("POST", f"/api/release/cases/{CASE}/receipts",
                    {"report_nos": ["RPT-P81-T6-S-V1", "RPT-P81-T6-D-V1"], "operator": "何值岗"})
    receipt_docs = receipts.get("receipts", [])
    shallow_receipt = next((r for r in receipt_docs if r.get("深度层") == "浅层"), None)
    deep_receipt = next((r for r in receipt_docs if r.get("深度层") == "深层"), None)
    check("值班员签发浅/深两份解除关注用样本回执",
          receipts.get("ok") and receipts.get("count") == 2
          and shallow_receipt and deep_receipt
          and shallow_receipt.get("签收值班员") == "何值岗",
          f"{[r.get('doc_no') for r in receipt_docs]} / 签收={receipts.get('duty_officer', {}).get('姓名')}")

    # ── 步骤 5：申请整个 T6 断面解除 ─────────────────────────
    app = call("POST", f"/api/release/cases/{CASE}/lift-applications",
               {"operator": "江环保",
                "note": "T6浅层、深层均为带有效检测限的合规未检出，申请解除整个断面关注"})
    application = app.get("application", {})
    app_no = application.get("doc_no", "APP-P81-T6-001")
    check("整断面解除申请已发出且待签定（受理中）",
          app.get("ok") and app_no == "APP-P81-T6-001"
          and application.get("状态") == "已发出待签定"
          and application.get("受理状态") == "受理中"
          and application.get("覆盖深度") == ["浅层", "深层"],
          f"{app_no} / {application.get('状态')} / 申请人={application.get('申请人')}")

    # 无回执不能重复？申请幂等：再提一次返回原单
    app_replay = call("POST", f"/api/release/cases/{CASE}/lift-applications", {"operator": "江环保"})
    check("重复提交解除申请幂等挂回原单",
          app_replay.get("ok") and app_replay.get("application", {}).get("doc_no") == app_no
          and app_replay.get("idempotent") is True, app_replay.get("message", ""))

    # ── 步骤 6：实验室补报同一深层超限复测 V2 ────────────────
    v2 = evidence(
        采样站点="T6断面", 采样深度="30-50cm", 粒度组成="黏质粉砂",
        深度层="深层", 样品编号="P81-T6-D1-RT",
        检出状态="超限", 检测限="0.03 mg/kg", 检测限数值="0.03", 检测限单位="mg/kg",
        测定值="0.46 mg/kg（管控限0.30 mg/kg）", 报告编号="RPT-P81-T6-D-V2", 报告版本="V2",
        分析人="钱复测", 分析日期="2026-12-02",
        采样位置="T6-D柱状点位 35.60N,120.47E", 采样人="周沉积", 采样日期="2026-11-28",
        采样方式="柱状采样器复测",
        分析结论="深层镉复测0.46mg/kg，超过排查管控限0.30mg/kg，判定超限；与V1未检出形成不同版本",
        operator="实验室补报")
    check("深层超限复测 V2 已登记并判定超限（重演时按编号幂等返回）",
          v2.get("ok") and (v2.get("classification", {}).get("state") == "超限"
                            or v2.get("idempotent") is True),
          v2.get("message", ""))

    detail = call("GET", f"/api/release/cases/{CASE}")
    ver = detail.get("verification", {})
    cells = {c["深度层"]: c for c in ver.get("cells", [])}
    shallow_cell = cells.get("浅层", {})
    deep_cell = cells.get("深层", {})
    check("补报后浅层仍为现行有效未检出",
          shallow_cell.get("admissible") is True
          and shallow_cell.get("current_report_no") == "RPT-P81-T6-S-V1"
          and shallow_cell.get("current_version") == "V1",
          f"{shallow_cell.get('state')} / {shallow_cell.get('current_report_no')}")
    s_cur = shallow_cell.get("current", {})
    check("原浅层报告的检测限/结论/采样出处完整保留",
          s_cur.get("检测限") == "0.02 mg/kg"
          and "0.02" in (s_cur.get("分析结论") or "")
          and s_cur.get("采样出处", {}).get("采样人") == "周沉积"
          and s_cur.get("采样出处", {}).get("采样位置")
          and s_cur.get("分析人") == "吴地质",
          f"LOD={s_cur.get('检测限')} 采样人={s_cur.get('采样出处', {}).get('采样人')}")
    check("补报后深层现行状态为超限、整断面已不具备整体解除条件",
          deep_cell.get("state") == "超限" and deep_cell.get("admissible") is False
          and detail.get("summary", {}).get("whole_section_releaseable_now") is False
          and detail.get("summary", {}).get("releasable_depths") == ["浅层"]
          and detail.get("summary", {}).get("blocked_depths") == ["深层"],
          str(detail.get("summary")))
    deep_versions = deep_cell.get("versions", [])
    check("深层保留 V1/V2 两个版本且 V1 仅标记被替代、内容未删改",
          len(deep_versions) == 2
          and deep_versions[0]["报告版本"] == "V1"
          and deep_versions[0]["核验状态"] == "有效未检出"
          and deep_versions[0]["版本状态"] == "被新版本替代"
          and deep_versions[0]["检测限"] == "0.03 mg/kg"
          and deep_versions[1]["报告版本"] == "V2"
          and deep_versions[1]["核验状态"] == "超限"
          and deep_versions[1]["版本状态"] == "现行",
          str([(v["报告版本"], v["核验状态"], v["版本状态"]) for v in deep_versions]))

    # 反向校验：深层超限后不能被缩小纳入解除
    bad_narrow = call("POST", f"/api/release/applications/{app_no}/continue",
                      {"case_code": CASE, "decision": "narrow", "depths": ["深层"],
                       "operator": "江环保"})
    check("深层无有效依据时拒绝缩小解除", bad_narrow.get("ok") is False
          and "深层" in bad_narrow.get("message", ""), bad_narrow.get("message", ""))

    # ── 步骤 7：排查员从原单续办，缩小到浅层 ─────────────────
    cont = call("POST", f"/api/release/applications/{app_no}/continue", {
        "case_code": CASE, "decision": "narrow", "depths": ["浅层"],
        "receipt_no": shallow_receipt["doc_no"] if shallow_receipt else None,
        "operator": "江环保",
        "note": "重新打开污染排查详情页，按解除关注用样本回执提交续办：浅层凭据仍有效先划出；深层接受超限复测，转真正负责人员复查"})
    answers = cont.get("answers", {})
    sc_ans = answers.get("shallow_carveout") or {}
    ar_ans = answers.get("original_application") or {}
    dr_ans = answers.get("deep_recheck") or {}
    owner = dr_ans.get("owner") or {}
    check("续办请求受理", cont.get("ok") is True, cont.get("message", ""))
    check("结论①：浅层可先行划出退出关注",
          sc_ans.get("possible") is True and sc_ans.get("can_exit_first") is True
          and sc_ans.get("depth") == "浅层" and sc_ans.get("carve_out_no"),
          f"{sc_ans.get('carve_out_no')} / {sc_ans.get('status')}")
    check("结论②：原解除申请仍受理（保持待签定，未被续办撤销）",
          ar_ans.get("still_accepted") is True and ar_ans.get("status") == "已发出待签定"
          and ar_ans.get("accept_status") == "受理中",
          f"{ar_ans.get('application_no')} / {ar_ans.get('status')}")
    check("结论③：深层复查落实到名册中的真实负责人孙复检",
          dr_ans.get("required") is True and owner.get("name") == "孙复检"
          and owner.get("staff_id") == "STF-RC-01"
          and "复检负责人" in owner.get("role", "")
          and dr_ans.get("assignment_no") == "RC-P81-D-001"
          and dr_ans.get("owner_verified_from_roster") is True,
          f"{owner.get('name')}（{owner.get('role')}，{owner.get('unit')}，{owner.get('contact')}）")
    check("深层复查工单可回查 V1/V2 据证版本",
          len(dr_ans.get("evidence_versions", [])) == 2
          and any(v["报告编号"] == "RPT-P81-T6-D-V1" and v["检测限"] == "0.03 mg/kg"
                  for v in dr_ans["evidence_versions"])
          and any(v["报告编号"] == "RPT-P81-T6-D-V2" and v["核验状态"] == "超限"
                  for v in dr_ans["evidence_versions"]),
          str([(v["报告编号"], v["核验状态"]) for v in dr_ans.get("evidence_versions", [])]))

    # 回读详情，确认原单状态与工单持久化
    final = call("GET", f"/api/release/cases/{CASE}")
    final_app = final.get("latest_application", {})
    assigns = final.get("workflow", {}).get("recheck_assignments", [])
    carves = final.get("workflow", {}).get("carve_outs", [])
    check("回读：原单仍为已发出待签定/受理中且挂有续办记录",
          final_app.get("状态") == "已发出待签定"
          and final_app.get("受理状态") == "受理中"
          and len(final_app.get("续办记录", [])) >= 1
          and final_app.get("缩小后覆盖深度") == ["浅层"],
          f"续办记录={len(final_app.get('续办记录', []))}")
    check("回读：深层复查工单与浅层划出工单均已持久化",
          any(a.get("doc_no") == "RC-P81-D-001" and a.get("复查负责人") == "孙复检"
              and a.get("状态") == "已指派待复查" for a in assigns)
          and any(c.get("doc_no") == "CARVE-P81-S-01" for c in carves),
          f"assignments={[a.get('doc_no') for a in assigns]} carves={[c.get('doc_no') for c in carves]}")

    # 重演幂等
    cont2 = call("POST", f"/api/release/applications/{app_no}/continue",
                 {"case_code": CASE, "decision": "narrow", "depths": ["浅层"],
                  "receipt_no": shallow_receipt["doc_no"] if shallow_receipt else None,
                  "operator": "江环保"})
    check("续办请求重复提交幂等返回同一笔",
          cont2.get("ok") and cont2.get("idempotent") is True
          and cont2.get("continuation", {}).get("doc_no") == cont.get("continuation", {}).get("doc_no"),
          cont2.get("continuation", {}).get("doc_no", ""))

    # ── 汇总三个业务答案 ─────────────────────────────────────
    print("\n================ 场景核验结论 ================")
    print(f"① 浅层划出：可以。{sc_ans.get('carve_out_no')} 依据 {sc_ans.get('basis_report_no')}"
          f"（{sc_ans.get('basis_version')}，检测限 {sc_ans.get('lod')}），状态：{sc_ans.get('status')}")
    print(f"② 原解除：仍受理。原单 {ar_ans.get('application_no')} 状态「{ar_ans.get('status')}」"
          f"/{ar_ans.get('accept_status')}，续办 {cont.get('continuation', {}).get('doc_no')} 挂接原单，未另立新单。")
    print(f"③ 深层复查：{dr_ans.get('assignment_no')} 已指派 {owner.get('name')}（{owner.get('role')}，"
          f"工号 {owner.get('staff_id')}，{owner.get('unit')}，电话 {owner.get('contact')}）；"
          f"据证可回查 {len(dr_ans.get('evidence_versions', []))} 个版本（V1 有效未检出保留 / V2 超限现行）。")
    passed = sum(1 for _, ok, _ in CHECKS if ok)
    total = len(CHECKS)
    print(f"=============================================")
    print(f"检查项 {passed}/{total} 通过")
    if passed != total:
        print("失败项：")
        for name, ok, detail in CHECKS:
            if not ok:
                print(f"  - {name}: {detail}")
        return 1
    print("场景全部业务规则校验通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
