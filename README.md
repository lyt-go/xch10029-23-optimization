# 地质灾害隐患点管理系统

地质工程师、监测员和应急指挥员共同管理地质灾害隐患点巡查监测，记录变形数据和触发因素，核验预警等级后启动应急响应方案。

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
| 隐患点登记 | `hazard_point` | 隐患点 | 隐患点编号、灾害类型、地理位置 |
| 监测设备 | `monitor_device` | 仪器档案 | 设备编号、设备类型、安装位置 |
| 位移监测 | `displacement_data` | 位移数据 | 关联设备、水平位移、垂直位移 |
| 降雨记录 | `rainfall_record` | 降雨数据 | 监测站点、小时雨量、日累计雨量 |
| 巡查路线 | `patrol_route` | 巡查方案 | 路线名称、途经隐患点、巡查周期 |
| 现场检查 | `site_inspect` | 检查记录 | 检查隐患点、检查项目、检查结果 |
| 应急方案 | `emergency_plan` | 应急预案 | 方案名称、适用灾种、响应级别 |
| 疏散演练 | `evacuation_drill` | 演练记录 | 演练方案、演练区域、参与人数 |
| 预警发布 | `early_warning` | 预警信息 | 预警编号、隐患点、预警等级 |
| 避让搬迁 | `relocate_record` | 搬迁档案 | 隐患点、受威胁户数、受威胁人数 |
| 地质调查 | `geology_survey` | 调查报告 | 调查区域、地层岩性、构造特征 |
| 专家评审 | `expert_review` | 评审意见 | 评审项目、评审专家、评审意见 |
| 工程治理 | `engineering_treat` | 治理工程 | 关联隐患点、工程类型、承建单位 |
| 资金拨付 | `fund_allocate` | 资金台账 | 项目名称、资金来源、申请金额 |
| 无人机巡查 | `drone_survey` | 航拍任务 | 任务区域、飞行路线、拍摄分辨率 |
| 卫星InSAR | `satellite_insar` | 形变分析 | 分析区域、数据源、形变速率 |
| 科普宣传 | `public_education` | 宣传活动 | 活动主题、宣传形式、受众群体 |
| 值班安排 | `duty_schedule` | 值班记录 | 值班人员、值班时段、值班区域 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 预警发布范围更新 × 科普宣传采用范围一致性（EW-531 场景）

`app/services/dissemination.py` 是该场景的领域协调器，种子数据内置完整初始态势：

- `early_warning` EW-531：同一轮发布覆盖**河西村、河东村**（v1）；同点 HP-25006 另有警次 EW-528（仅河西，自带采用单 AD-528-01，许可不得借给 EW-531）。
- `warning_supplement` PS-186：预警补报取消河西、保留河东；适用后 EW-531 升至 v2、有效范围仅河东，v1 范围/版本/时间进入 `版本留档`。
- `warning_adoption`：预警传播采用单 AD-531-01（v1 两村，原选择留档不静默改写）、AD-528-01（EW-528 自有）、撤区后复核保存的 AD-531-2（EW-531 v2 仅河东）。
- `print_order`：ED-141（已受理的河西·河东合版一摞宣传页，未交村委）、ED-142（另一班送来的独立河东小册）、ED-138（撤回前已交付的首批旧版）；流程中派生 ED-141-R1（仅河东返工，排下一班 `2026-12-04 20:00` 第 1 顺位）。
- `dispatch_record`：FX-531-01（撤回前 EW-531 v1 旧版，原样可查）与流程中登记的 FX-531-02（ED-142 河东小册真正交付河东村委会）。
- `dissemination_event` 记录全过程事件；`round_settlement` 保存本轮核定单 `SETTLE-EW-531`，写明为什么只能给一村分发。

业务铁律（服务层强制，通用登记/动作接口同样生效）：

1. PS-186 撤河西后，任何模块都不能再新增对河西的有效宣传发布（采用单/印发单/发放记录/科普草稿均校验当前有效区域）。
2. 传播采用单必须与来源警次一致；同点另一警次（EW-528）的许可不能借给 EW-531。
3. 科普宣传必须凭覆盖对应区域的有效采用单办理真实分发；发放台账记录当班最终发出的材料、地区与警次版本。
4. 变更不静默改写编辑前选择：ED-141、AD-531-01、两村科普草稿的原始字段保留，返工/新采用单以派生记录呈现。
5. 撤回前已发旧版按原刊发范围、预警版本、时间冻结回查（`GET /api/dissemination/trace/EW-531`）。
6. 印发席当班完成产能为 1：ED-142 依序抢占当班槽位后，ED-141 河东返工只能排下一班；本轮实际交付村委的是 ED-142 河东小册。

专用接口（均在 `app/routers/dissemination.py`，先于动态 `/{module}` 路由注册）：

```text
GET  /api/dissemination/scenario?warning=EW-531          场景完整状态
GET  /api/dissemination/trace/EW-531                    按范围/版本/时间回查
GET  /api/dissemination/print-queue                     当班槽位与下一班队列
GET  /api/dissemination/settlement/EW-531               本轮核定单
POST /api/dissemination/print-orders/ED-141/claim        印发席领单
POST /api/dissemination/supplements/PS-186/apply        适用补报、撤河西
POST /api/dissemination/adoptions/review                 复核并保存采用单（可传 code/values）
POST /api/dissemination/print-orders/ED-142/preempt      河东小册抢占当班
POST /api/dissemination/print-orders/ED-141/rework       从原受理派生仅河东返工
POST /api/dissemination/print-orders/ED-142/deliver     交付村委并登记发放台账
POST /api/dissemination/print-orders/ED-141/retain-old   已印旧页留存回查
POST /api/dissemination/settle/EW-531                    生成本轮核定说明
POST /api/dissemination/resolve/EW-531                  一键按规定顺序执行全流程（幂等）
```

上述对象也全部接入通用资源接口：模块 key 为 `warning_supplement`、`warning_adoption`、`print_order`、
`dispatch_record`、`dissemination_event`、`round_settlement`（另注册了少量命名别名），
可经 `GET/POST /api/{module}` 与 `POST /api/{module}/{id}/actions` 操作；
前端「传播协调台（EW-531）」路由 `/coordination` 提供分步按钮与一键流程。

