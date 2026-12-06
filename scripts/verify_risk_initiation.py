"""风险立项场景端到端核验（仅用标准库）。

用法: python verify_scenario.py <base_url> <mode>
mode=east-first : 完整主线（重复提交→西区复核→窗口→东区独立生效→合办→合办核准）
mode=combine-first : 第二条办理路径（受理后直接合办两区再核准）+ 异常分支
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1].rstrip("/")
MODE = sys.argv[2] if len(sys.argv) > 2 else "east-first"

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def call(method: str, path: str, body=None, expect_http: int = 200):
    url = BASE + path
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        status = exc.code
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = {"_raw": raw}
    if status != expect_http:
        print(f"  !! HTTP {status} for {method} {path}: {raw[:300]}")
    return status, payload


def get(path):
    return call("GET", path)[1]


def post(path, body=None):
    return call("POST", path, body or {})[1]


def concurrent_submit(code, n=2):
    """模拟两个标签页用相同原凭据不加选项同时正常提交。"""
    results = [None] * n
    threads = []

    def worker(i):
        results[i] = post("/api/risk-initiation/cases/submit", {"credential_code": code, "actor": f"负责人-标签{i+1}"})

    for i in range(n):
        t = threading.Thread(target=worker, args=(i,))
        threads.append(t)
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


print(f"== 场景核验 mode={MODE} base={BASE} ==")

health = get("/api/health")
check("健康检查", health.get("ok") is True, str(health)[:200])

# ---------- 1. 按地块+污染物稳定筛选，铅/砷分开 ----------
lead_items = get("/api/risk-initiation/items?" + urllib.parse.urlencode({"plot": "PLOT-001", "pollutant": "铅"}))["items"]
lead_ids = [r["id"] for r in lead_items]
check("PLOT-001 铅筛选只命中铅事项", lead_ids == [6] or all("铅" in r["污染物种类"] for r in lead_items), str(lead_ids))
check("铅事项不包含砷记录", all("砷" not in r["污染物种类"].split("、") for r in lead_items), str([r["污染物种类"] for r in lead_items]))
lead = next(r for r in lead_items if r["id"] == 6)
check("铅事项定位为东区 V1 已核准", lead["适用区域"] == "东区" and "V1" in lead["评级版本"] and lead["status"] == "已核准", str({k: lead.get(k) for k in ("适用区域", "评级版本", "status", "事项编号")}))

arsenic_items = get("/api/risk-initiation/items?" + urllib.parse.urlencode({"plot": "PLOT-001", "pollutant": "砷"}))["items"]
arsenic_ids = [r["id"] for r in arsenic_items]
check("砷筛选命中原砷事项 id=1", 1 in arsenic_ids and all("砷" in r["污染物种类"] for r in arsenic_items), str(arsenic_ids))
check("铅记录 id=6 与砷记录 id=1 是不同记录", 6 not in arsenic_ids and 1 not in lead_ids)

# 通用资源路由的中文过滤同样稳定
generic_lead = get("/api/risk_grade?" + urllib.parse.urlencode({"关联地块": "PLOT-001", "污染物种类": "铅", "size": 200}))
check("通用风险接口按污染物过滤铅", [r["id"] for r in generic_lead["items"]] == [6], str([r["id"] for r in generic_lead["items"]]))

# ---------- 2. 经过核准的原立项凭据 ----------
creds = get("/api/risk-initiation/credentials?" + urllib.parse.urlencode({"plot": "PLOT-001", "pollutant": "铅"}))["items"]
check("存在铅东区原核准凭据", len(creds) == 1, str(creds))
cred = creds[0]
CODE = cred["凭据编号"]
check("凭据绑定 id=6 / 东区 / V1 / 已核准 / 未核销",
      cred["来源评级记录id"] == 6 and cred["适用区域"] == "东区" and "V1" in cred["评级版本"]
      and cred["核准状态"] == "已核准" and cred["凭据状态"] == "有效" and not cred["核销办理单号"],
      str(cred))

# 签发动作幂等（专用接口 + 通用行动作两条路径）
issue1 = post("/api/risk-initiation/credentials/issue", {"risk_grade_id": 6})
check("重复签发凭据幂等返回同一编号", issue1.get("ok") and issue1["credential"]["凭据编号"] == CODE, issue1.get("message", ""))
action = post("/api/risk_grade/6/actions", {"action": "签发立项凭据"})
check("通用风险行动作可签发凭据", action.get("ok") and action.get("entry", {}).get("凭据编号") == CODE, str(action)[:300])

# 未核准事项不能签发
bad_issue = post("/api/risk-initiation/credentials/issue", {"risk_grade_id": 3})
check("待评级事项禁止签发凭据", bad_issue.get("ok") is False, str(bad_issue)[:200])

# 不存在凭据提交
bad_submit = post("/api/risk-initiation/cases/submit", {"credential_code": "LX-NOPE"})
check("未知凭据提交被拒", bad_submit.get("ok") is False, str(bad_submit)[:200])

# ---------- 3. 两个标签页相同原凭据同时正常提交（不加选项） ----------
results = concurrent_submit(CODE, 2)
oks = [r.get("ok") for r in results]
dups = [r.get("duplicated") for r in results]
check("两个标签页提交均返回 ok", all(oks), str([(r.get("ok"), r.get("message")) for r in results]))
check("首次创建与重复幂等恰好各一次", sorted(dups) == [False, True], str(dups))
case_a = next(r["case"] for r in results if r.get("duplicated") is False)
case_b = next(r["case"] for r in results if r.get("duplicated") is True)
check("两个标签页拿到同一办理单", case_a["办理单号"] == case_b["办理单号"], f'{case_a["办理单号"]} vs {case_b["办理单号"]}')
CASE_NO = case_a["办理单号"]
PLAN_ID = case_a["关联方案id"]

# 再顺序提交一次
r3 = post("/api/risk-initiation/cases/submit", {"credential_code": CODE})
check("第三次提交仍幂等", r3.get("ok") and r3.get("duplicated") is True and r3["case"]["办理单号"] == CASE_NO, r3.get("message", ""))

cases = get("/api/risk-initiation/cases?credential_code=" + urllib.parse.quote(CODE))["items"]
check("同一凭据只有一张办理单", len(cases) == 1, str([c["办理单号"] for c in cases]))
plans = get("/api/remedy_plan?size=200")["items"]
linked_plans = [p for p in plans if p.get("凭据编号") == CODE]
check("同一轮凭据只核销一份方案", len(linked_plans) == 1 and linked_plans[0]["id"] == PLAN_ID,
      str([(p["id"], p.get("凭据编号")) for p in linked_plans]))
cred_after = next(c for c in get("/api/risk-initiation/credentials")["items"] if c["凭据编号"] == CODE)
check("凭据状态已核销并记录唯一办理单/方案",
      cred_after["凭据状态"] == "已核销" and cred_after["核销办理单号"] == CASE_NO and cred_after["核销方案id"] == PLAN_ID,
      str({k: cred_after.get(k) for k in ("凭据状态", "核销办理单号", "核销方案id")}))

plan = next(p for p in plans if p["id"] == PLAN_ID)
check("新方案只申请原东区且冻结 V1 依据",
      plan["适用区域"] == "东区" and plan["status"] == "审批中"
      and plan["评级依据快照"]["东区"]["risk_grade_id"] == 6
      and "V1" in plan["评级依据快照"]["东区"]["评级版本"]
      and plan.get("合办区域") == [],
      str({k: plan.get(k) for k in ("适用区域", "status", "评级依据快照", "合办区域")}))
check("办理单状态=已受理（审批未结束），申请区域仅东区，未合办",
      case_a["当前状态"] == "已受理" and case_a["申请区域"] == ["东区"] and case_a["合办"] is False,
      str({k: case_a.get(k) for k in ("当前状态", "申请区域", "合办")}))

# ---------- 4. 另一处页面从原选择追踪办理位置 ----------
for ref, label in [(CODE, "凭据编号"), (CASE_NO, "办理单号"), ("6", "铅评级记录id"),
                   ("RISK-PLOT-001-PB", "事项编号"), (f"REMEDY-{PLAN_ID:03d}", "方案号")]:
    t = get("/api/risk-initiation/track?" + urllib.parse.urlencode({"ref": ref}))["tracking"]
    check(f"追踪入口[{label}]可定位办理单", t.get("found") and (t.get("case") or {}).get("办理单号") == CASE_NO,
          f"ref={ref} found={t.get('found')}")
track_code = get("/api/risk-initiation/track?" + urllib.parse.urlencode({"ref": CODE}))["tracking"]
check("追踪结果含审批窗口判断", track_code.get("window") and track_code["window"]["case_no"] == CASE_NO)
win0 = get("/api/risk-initiation/approval-window")["window"]["items"]
w0 = next(w for w in win0 if w["case_no"] == CASE_NO)
check("西区更正前窗口可办东区、无西区复核", w0["can_approve_east"] is True and w0["west_review"] is None
      and "东区" in w0["verdict"], w0["verdict"])

# ---------- 5. 评级员提交提高西区风险的复核 ----------
recheck = post("/api/risk-initiation/reviews/recheck", {
    "base_risk_grade_id": 6,
    "适用区域": "西区",
    "风险等级": "高风险",
    "污染程度": "重度污染",
    "评级人": "赵博文",
    "复核结论": "西区原电镀车间边界土壤铅含量复核升高，风险等级上调为高风险，需纳入修复范围",
})
check("西区复核提交成功", recheck.get("ok"), recheck.get("message", ""))
west = recheck.get("review") or {}
WEST_ID = west.get("id")
check("西区复核为同事项 V2、西区、待确认",
      west.get("事项编号") == "RISK-PLOT-001-PB" and west.get("适用区域") == "西区"
      and "V2" in str(west.get("评级版本")) and west.get("status") == "复核待确认"
      and west.get("风险等级") == "高风险" and west.get("基于评级记录id") == 6,
      str(west))

all_plot1 = get("/api/risk-initiation/items?" + urllib.parse.urlencode({"plot": "PLOT-001"}))["items"]
by_id = {r["id"]: r for r in all_plot1}
check("同一地块出现三份分级记录（砷+铅东区+铅西区）", set([1, 6, WEST_ID]).issubset(by_id), str(sorted(by_id)))
lead_after = get("/api/risk-initiation/items?" + urllib.parse.urlencode({"plot": "PLOT-001", "pollutant": "铅"}))["items"]
check("铅事项现有东区V1与西区V2两份不同范围复核",
      {(r["适用区域"], r["评级版本"]) for r in lead_after} == {("东区", "V1（原核准版）"), ("西区", west["评级版本"])},
      str([(r["id"], r["适用区域"], r["评级版本"]) for r in lead_after]))
arsenic_after = get("/api/risk-initiation/items?" + urllib.parse.urlencode({"plot": "PLOT-001", "pollutant": "砷"}))["items"]
check("砷记录仍独立可查且未被铅替代", [r["id"] for r in arsenic_after] == [1], str([r["id"] for r in arsenic_after]))

# 合办前无西区时的合办拒绝（在新建的无复核事项上不好造；跳过，combine-first 模式覆盖）

# ---------- 6. 西区更正后，两个标签再次用相同原凭据普通提交 ----------
results2 = concurrent_submit(CODE, 2)
check("西区更正后两标签提交仍全部 ok", all(r.get("ok") for r in results2), str([r.get("message") for r in results2]))
check("再次并发提交全部幂等回到原办理单",
      all(r.get("duplicated") is True and r["case"]["办理单号"] == CASE_NO for r in results2),
      str([(r.get("duplicated"), (r.get("case") or {}).get("办理单号")) for r in results2]))
cases2 = get("/api/risk-initiation/cases?credential_code=" + urllib.parse.quote(CODE))["items"]
plans2 = [p for p in get("/api/remedy_plan?size=200")["items"] if p.get("凭据编号") == CODE]
check("重复提交后仍只有一张单/一份方案", len(cases2) == 1 and len(plans2) == 1,
      f"cases={len(cases2)} plans={len(plans2)}")
case_now = get("/api/risk-initiation/cases")["items"]
case_now = next(c for c in case_now if c["办理单号"] == CASE_NO)
check("不加选项的普通提交没有自动合并西区", case_now["申请区域"] == ["东区"] and case_now["合办"] is False,
      str(case_now["申请区域"]))

win1 = next(w for w in get("/api/risk-initiation/approval-window")["window"]["items"] if w["case_no"] == CASE_NO)
check("窗口同时给出东区可办与合办选项，且西区版本可辨",
      win1["can_approve_east"] is True and win1["can_combine"] is True
      and win1["west_review"]["id"] == WEST_ID and win1["east_basis"]["risk_grade_id"] == 6,
      json.dumps({k: win1.get(k) for k in ("can_approve_east", "can_combine", "verdict")}, ensure_ascii=False)[:400])
check("窗口结论明确普通提交只办东区", "东区" in win1["verdict"] and "合办" in win1["verdict"], win1["verdict"])

# ---------- 7. 原已生效的其他地块与砷事项保持不变 ----------
arsenic_plan = get("/api/remedy_plan/1")
check("原砷方案 REMEDY-001 仍为实施中且目标未改",
      arsenic_plan["status"] == "实施中" and arsenic_plan["关联地块"] == "PLOT-001" and "砷" in arsenic_plan["修复目标"],
      str({k: arsenic_plan.get(k) for k in ("status", "关联地块", "修复目标")}))
arsenic_risk = get("/api/risk_grade/1")
check("原砷评级记录 id=1 内容保留", arsenic_risk["风险等级"] == "高风险" and "砷" in arsenic_risk["污染物种类"], str(arsenic_risk))
p002 = get("/api/remedy_plan/2")
p004 = get("/api/remedy_plan/3")
check("PLOT-002 原已审批方案保留", p002["关联地块"] == "PLOT-002" and p002["status"] == "已审批", str(p002.get("status")))
check("PLOT-004 原实施中方案保留", p004["关联地块"] == "PLOT-004" and p004["status"] == "实施中", str(p004.get("status")))
chain = get("/api/cross-link/by-plot-number?" + urllib.parse.urlencode({"plot_number": "PLOT-001"}))
check("跨模块链路仍含原砷方案与全部风险记录",
      any(p["id"] == 1 for p in chain["chains"]["remedy_plan"]) and len(chain["chains"]["risk_grade"]) >= 3,
      f"plans={[p['id'] for p in chain['chains']['remedy_plan']]} risks={[r['id'] for r in chain['chains']['risk_grade']]}")
progress = get("/api/remedy_progress?size=200")["items"]
check("REMEDY-001 原进展记录仍在", any(p.get("关联方案") == "REMEDY-001" for p in progress))

# ---------- 8. 按模式走审批 ----------
if MODE == "east-first":
    appr = post(f"/api/risk-initiation/cases/{CASE_NO}/approve-east", {"actor": "审批窗口-东区"})
    check("东区独立审批通过", appr.get("ok"), appr.get("message", ""))
    c_east = appr["case"]; p_east = appr["plan"]
    check("办理单=东区已生效，方案=已审批，东区快照仍是 V1#6",
          c_east["当前状态"] == "东区已生效" and p_east["status"] == "已审批"
          and p_east["评级依据快照"]["东区"]["risk_grade_id"] == 6
          and c_east["版本依据"]["东区"]["risk_grade_id"] == 6,
          str(c_east["当前状态"]))
    appr2 = post(f"/api/risk-initiation/cases/{CASE_NO}/approve-east", {})
    check("东区审批重复执行幂等", appr2.get("ok") and "已独立生效" in appr2.get("message", ""), appr2.get("message", ""))

    win2 = next(w for w in get("/api/risk-initiation/approval-window")["window"]["items"] if w["case_no"] == CASE_NO)
    check("东区生效后窗口不再允许重复东区审批，仍可合办",
          win2["east_effective"] is True and win2["can_approve_east"] is False and win2["can_combine"] is True,
          str({k: win2.get(k) for k in ("east_effective", "can_approve_east", "can_combine")}))

    comb = post(f"/api/risk-initiation/cases/{CASE_NO}/combine", {"actor": "审批窗口-合办"})
    check("沿用原编号合办两区成功", comb.get("ok"), comb.get("message", ""))
    c_comb = comb["case"]; p_comb = comb["plan"]
    check("合办后申请区域=东区+西区且状态=合办审批中",
          c_comb["申请区域"] == ["东区", "西区"] and c_comb["当前状态"] == "合办审批中" and c_comb["合办"] is True,
          str(c_comb["申请区域"]))
    check("两区版本分别锁定：东 V1#6 未被覆盖，西 V2#WEST_ID",
          c_comb["版本依据"]["东区"]["risk_grade_id"] == 6
          and c_comb["合办版本依据"]["西区"]["risk_grade_id"] == WEST_ID,
          str({"east": c_comb["版本依据"].get("东区"), "west": c_comb["合办版本依据"].get("西区")}))
    check("原方案东区字段/快照保留，仅追加西区合办依据",
          p_comb["适用区域"] == "东区" and p_comb["评级依据快照"]["东区"]["risk_grade_id"] == 6
          and p_comb["合办区域"] == ["西区"] and p_comb["合办版本依据"]["西区"]["risk_grade_id"] == WEST_ID,
          str({k: p_comb.get(k) for k in ("适用区域", "评级依据快照", "合办区域", "合办版本依据")}))
    comb2 = post(f"/api/risk-initiation/cases/{CASE_NO}/combine", {})
    check("重复合办幂等", comb2.get("ok") and comb2["case"]["当前状态"] == "合办审批中", comb2.get("message", ""))

    final_appr = post(f"/api/risk-initiation/cases/{CASE_NO}/approve-combined", {"actor": "审批窗口"})
    check("合办后续审批核准", final_appr.get("ok"), final_appr.get("message", ""))
    c_final = final_appr["case"]; p_final = final_appr["plan"]
    check("最终状态=两区已生效，方案生效范围东区+西区",
          c_final["当前状态"] == "两区已生效" and p_final["status"] == "已审批" and p_final["生效范围"] == "东区+西区",
          str(c_final["当前状态"]))
    rounds = c_final["审批轮次"]
    check("审批轮次保留两区各自版本",
          any(r.get("类型") == "东西区合办后续审批" and r["状态"] == "已核准生效"
              and r["区域版本"]["东区"].startswith("V1") and str(WEST_ID) in r["区域版本"]["西区"]
              and r["凭据编号"] == CODE for r in rounds),
          json.dumps(rounds, ensure_ascii=False)[:600])

elif MODE == "combine-first":
    # 东区已受理未审批时，直接用原凭据合办两区（不带 west id，自动解析最新西区）
    comb = post(f"/api/risk-initiation/cases/{CASE_NO}/combine", {"actor": "审批窗口"})
    check("受理后可直接发起合办", comb.get("ok"), comb.get("message", ""))
    c_comb = comb["case"]
    check("直接合办状态=合办审批中，区域两区", c_comb["当前状态"] == "合办审批中" and c_comb["申请区域"] == ["东区", "西区"], str(c_comb["当前状态"]))
    final_appr = post(f"/api/risk-initiation/cases/{CASE_NO}/approve-combined", {})
    check("合办核准成功", final_appr.get("ok"), final_appr.get("message", ""))
    check("直接合办最终两区生效且东区 V1 依据不变",
          final_appr["case"]["当前状态"] == "两区已生效"
          and final_appr["case"]["版本依据"]["东区"]["risk_grade_id"] == 6
          and final_appr["case"]["合办版本依据"]["西区"]["risk_grade_id"] == WEST_ID)

    # 无西区复核时合办应被拒绝（新凭据场景：对 PLOT-002 镍事项签发并提交）
    issue2 = post("/api/risk-initiation/credentials/issue", {"risk_grade_id": 2})
    code2 = issue2["credential"]["凭据编号"]
    sub2 = post("/api/risk-initiation/cases/submit", {"credential_code": code2})
    check("PLOT-002 凭据可独立提交", sub2.get("ok"), sub2.get("message", ""))
    case2 = sub2["case"]["办理单号"]
    comb_bad = post(f"/api/risk-initiation/cases/{case2}/combine", {})
    check("缺少西区复核时合办被拒并提示先提交复核", comb_bad.get("ok") is False and "西区" in comb_bad.get("message", ""), comb_bad.get("message", ""))
    appr_e2 = post(f"/api/risk-initiation/cases/{case2}/approve-east", {})
    check("PLOT-002 东区式独立审批可生效", appr_e2.get("ok"), appr_e2.get("message", ""))

# ---------- 9. 最终跨页追踪时间线 ----------
t_final = get("/api/risk-initiation/track?" + urllib.parse.urlencode({"ref": CASE_NO}))["tracking"]
actions = [e["动作"] for e in (t_final.get("case") or {}).get("事件", [])]
check("办理时间线包含提交/重复拦截/西区更正/审批事件",
      "提交立项" in actions and "重复提交" in actions and "西区复核更正" in actions,
      str(actions))
check("追踪同时返回同事项全部复核版本",
      {r["id"] for r in t_final.get("related_risks", [])} >= {6, WEST_ID},
      str([r["id"] for r in t_final.get("related_risks", [])]))

print(f"\n== 结果 mode={MODE}: PASS={PASS} FAIL={FAIL} ==")
sys.exit(1 if FAIL else 0)
