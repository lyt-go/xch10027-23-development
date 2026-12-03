# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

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
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 沉积检出状态核验与解除关注（pollution_p81 / T6 断面）

针对「沉积分析把未采样、待实验、有检测限的未检出混为零值」的问题，新增了一条跨
`sediment_analysis`（沉积物证据）与 `pollution_source`（污染源排查单）的核验-回执-
解除-续办工作流，领域逻辑集中在 `backend/app/services/release.py`，接口在
`backend/app/routers/release.py`（前缀 `/api/release`），前端工作台为
`frontend/src/views/ReleaseReviewView.vue`（导航「沉积物核验解除」，路由
`/release-review`），并在「沉积物分析」「污染源排查」两个模块页内嵌核验面板。

### 核验规则

- 检出状态分为 `未采样 / 待实验 / 有效未检出 / 未检出（检测限无效）/ 检出 / 超限`；
  只有**同一断面 + 同一深度层 + 同一目标物**且携带**有效检测限数值与单位**的未检出
  才标记为 `有效未检出`、`证据采信=true`。
- 已采样但没有结果（待分析/分析中/待测）一律为 `待实验`，不计作零；未检出但缺检测限
  的记录不能作证。
- 数据按复合 scope（如 `T6|深层|Cd`）归集版本：实验室补报形成新版本（V2 超限），
  旧版本只标记 `被新版本替代`，其检测限、检测结论、采样出处（样品编号/位置/采样人/
  日期/方式）原样保留。
- 邻断面（如 T7）即使样品编号相同也进入 `excluded_controls` 并给出排除原因，不能为
  `pollution_p81` 签发回执或支撑解除。
- 解除申请是原单（`APP-P81-T6-001`，状态「已发出待签定 / 受理中」）；续办
  （`POST /api/release/applications/{app_no}/continue`）挂接原单：
  - `decision=narrow`：只把仍有有效依据的深度纳入缩小后的解除范围（T6 浅层先行划出，
    生成 `CARVE-P81-S-01`）；请求含无依据深度（如补报超限后的深层）会被拒绝；
  - `decision=hold`：整案留在核查中；
  - 未纳入解除的深度生成复查指派 `RC-P81-D-001`，负责人取自 `release_staff`
    责任人名册中的「授权复检负责人」**孙复检**（STF-RC-01），工单可回查 V1/V2 全部
    据证版本。续办不改变原申请的待签定/受理状态。

### 主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/release/cases` | 解除关注排查单列表与各深度当前结论 |
| GET | `/api/release/cases/{case_code}` | 详情：核验矩阵、对照记录、回执/申请/续办/划出/复查指派、三结论 |
| GET | `/api/release/verification?case_code=pollution_p81` | 断面×深度×目标物核验矩阵 |
| GET | `/api/release/overview` | 沉积物模块三态核验总览（模块页面板用） |
| GET | `/api/release/staff` | 回执/排查/复检/签定责任人名册 |
| POST | `/api/release/evidence` | 登记报告（`{values, operator}`）；同 scope 自动版本化，按报告编号幂等 |
| POST | `/api/release/cases/{code}/receipts` | 值班员签发解除关注用样本回执（可指定报告编号） |
| POST | `/api/release/cases/{code}/lift-applications` | 凭回执提交整断面解除申请（原单幂等） |
| POST | `/api/release/applications/{app_no}/continue` | 原单续办（`decision=narrow|hold`、`depths`、`receipt_no`） |
| POST | `/api/release/applications/{app_no}/sign` | 签定收尾（签定后划出工单正式退出关注） |

### 一键场景核验

脚本用标准库 urllib 驱动真实 HTTP，按任务时序走完「T6 浅/深有效未检出 → T7 同号
对照 → 回执 → 整断面申请 → 深层 V2 超限补报 → 原单续办缩小浅层」，并断言 25 项
业务规则（含跨断面排除、深层拒入、原单仍受理、孙复检负责、旧版本保留）：

```bash
cd backend
./.venv/bin/python scripts/scenario_walkthrough.py http://127.0.0.1:8000
```

前端「一键演练 pollution_p81 全流程」按钮（`src/api/scenario.ts`）编排同一组载荷。

> 路由注意：`/api/release`、`/api/analysis`、`/api/stats` 等固定前缀路由已在
> `app/routers/__init__.py` 中排在通用资源路由 `resource` 之前注册——否则
> `/api/{module}/{entry_id}`（`entry_id:int`）会抢先匹配 `/api/analysis/dashboard`
> 这类两段式路径并返回 422。前端 `npm run build`（vue-tsc 严格检查）现已通过。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
