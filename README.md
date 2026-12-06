# 土壤污染详查数据系统

环境工程师、采样员和数据分析师共同管理农用地和建设用地土壤污染详查，记录样品检测结果和风险分级，核验修复效果后按地块编制污染管控方案。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 地块登记 | `plot_register` | 地块档案 | 地块编号、地块位置、地块类型 |
| 采样布点 | `sample_point` | 采样点位 | 关联地块、点位编号、经纬度 |
| 样品流转 | `sample_dispatch` | 流转档案 | 采样点位、样品编号、样品类型 |
| 检测结果 | `detect_result` | 检测报告 | 样品编号、检测项目、分析方法 |
| 风险分级 | `risk_grade` | 分级结果 | 关联地块、污染物种类、污染程度 |
| 修复方案 | `remedy_plan` | 方案文档 | 关联地块、修复目标、修复技术 |
| 修复进展 | `remedy_progress` | 实施记录 | 关联方案、施工阶段、完成进度 |
| 效果评估 | `effect_assess` | 评估报告 | 关联方案、评估指标、修复前值 |
| 管控措施 | `control_measure` | 管控档案 | 关联地块、管控类型、管控范围 |
| 监测井管理 | `monitor_well` | 监测井档案 | 井位编号、关联地块、井深 |
| 地下水检测 | `groundwater_test` | 地下水数据 | 关联监测井、检测项目、检出值 |
| 农用地安全 | `agriculture_safe` | 安全利用 | 关联地块、农作物、超标元素 |
| 技术评审 | `tech_review` | 评审档案 | 评审项目、评审专家、评审意见 |
| 企业监管 | `enterprise_super` | 监管档案 | 企业名称、所属行业、监管地块 |
| 信息公开 | `public_disclose` | 公开档案 | 公开事项、公开内容、公开渠道 |
| 数据汇总 | `data_summary` | 汇总报表 | 汇总范围、时间周期、详查地块 |
| 质量控制 | `quality_control` | 质控记录 | 质控项目、质控措施、平行样 |
| 技术培训 | `training_record` | 培训记录 | 培训主题、培训对象、培训讲师 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 风险立项办理（地块 → 污染物/区域 → 凭据 → 方案 → 审批窗口）

在通用风险分级之上新增了一条稳定的立项办理链路，前端入口为左侧导航「风险立项办理」
（路由 `/risk-initiation`，视图 `frontend/src/views/RiskInitiationView.vue`），
后端接口前缀 `/api/risk-initiation`（`app/routers/initiation.py` +
`app/services/risk_initiation.py`，凭据与办理单持久化在 `risk_credential`、
`initiation_case` 两个内部集合中，不计入 18 个业务模块概览）。

业务约束与接口对应关系：

- **稳定筛选、事项分开**：`GET /api/risk-initiation/items?plot=PLOT-001&pollutant=铅&zone=东区`
  按污染物令牌匹配（`铅` 不会命中 `砷、六六六、DDT`）；同一地块的铅（`risk_grade#6`，
  事项号 `RISK-PLOT-001-PB`，东区 V1，已核准）与砷（`risk_grade#1`，事项号
  `RISK-PLOT-001-AS`）是各自独立的记录。通用 `GET /api/risk_grade` 也支持新增的
  `事项编号/适用区域/评级版本` 字段过滤与列展示。
- **核准凭据**：种子已为铅东区 V1 签发凭据 `LX-PLOT-001-铅-东区-006`；
  `POST /api/risk-initiation/credentials/issue {risk_grade_id}` 可对已核准记录幂等签发，
  通用风险行动作「签发立项凭据」（`POST /api/risk_grade/{id}/actions`）走同一领域逻辑。
- **一次立项提交、凭据只核销一份方案**：`POST /api/risk-initiation/cases/submit`
  仅传 `credential_code`（正常提交不带合办选项）即按凭据锁定的原区域生成一张办理单和
  一份 `remedy_plan`（PLOT-001 即东区，状态「审批中/已受理」），并在
  `store.multi_edit` 的同一写事务内核销凭据；两个标签页并发或重复提交同一凭据时
  幂等返回同一办理单（`duplicated=true`），不会产生第二份方案。
- **西区更正复核与版本分辨**：`POST /api/risk-initiation/reviews/recheck`
  以同一 `事项编号` 追加西区 `V2（复核更正）` 记录（状态「复核待确认」），与东区 V1
  适用范围不同、互不覆盖。
- **审批窗口两条路径**：`GET /api/risk-initiation/approval-window` 计算每张办理单
  当前可办动作与文字结论；`POST /cases/{no}/approve-east` 让东区依据 V1 独立生效
  （方案 `评级依据快照` 永久保留）；`POST /cases/{no}/combine` 沿用同一原凭据把西区
  V2 追加到同一办理单（`版本依据.东区` 不变、`合办版本依据.西区` 单独留痕），
  `POST /cases/{no}/approve-combined` 核准合办后续审批。
- **跨页追踪**：`GET /api/risk-initiation/track?ref=<凭据编号|办理单号|评级记录id|事项编号|REMEDY-nnn>`
  返回凭据、办理单时间线/审批轮次、关联方案与同事项全部版本；风险分级行的
  「立项办理台」链接（`?riskId=`）与修复方案行的「凭据追踪」链接（`?planId=`）
  以及修复方案页顶部的凭据受理栏都携带原选择进入同一办理台。
- **基线不受影响**：PLOT-001 砷方案 `REMEDY-001`（实施中）、PLOT-002（已审批）、
  PLOT-004（实施中）等既有记录与跨模块链路保持原样。

`scripts/verify_risk_initiation.py` 是仅用标准库的场景核验脚本，覆盖上述主线与
「先合办后核准」分支、双标签并发幂等和基线核查（先启动后端，再运行
`python scripts/verify_risk_initiation.py http://127.0.0.1:8000 east-first`，
另可用 `combine-first` 模式验证受理后直接合办路径；两条模式均为 0 失败）。

