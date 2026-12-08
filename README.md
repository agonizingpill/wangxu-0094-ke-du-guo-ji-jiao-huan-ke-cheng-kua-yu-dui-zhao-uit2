# 课渡 · 国际交换课程跨语对照

为有 6 名教务协调员的模拟机构澄原大学交换办公室提供课程检索和学分对照 API。合作院校每学期交来不同语种的简章，学生用中文填写初选表，协调员在三个目录逐个查词。移动端简章的课程译名不统一，低学分课程容易被标题高分掩盖，复核时也容易找不到当初命中的字段。课渡将合作方目录和经审双语词表整理为可追溯的待审对照单，供教务审核后进入交换计划。

| 角色 | 权限 | 演示口令 |
|---|---|---|
| `viewer` | 查合作目录、词表、对照清单和任务状态 | `viewer-wangxu-demo` |
| `operator` | 提议词条、创建对照请求、安排比对 | `operator-wangxu-demo` |
| `admin` | 兼协调权限，审批词条、提交选定课程、查审计 | `admin-wangxu-demo` |

## 一天的教务流程

1. 09:00，协调员打开合作目录，确认秋季 FR-208 有 6 学分，EN-108 有 3 学分。
2. 09:15，协调员将学生常用的「汇水分析」登记为水文词条，状态为草稿。
3. 09:30，审核员确认语义对应后，将词条设为已审批。
4. 10:00，协调员打开种子请求 EX-27，要求秋季至少 5 学分并查询「水文 模拟」。
5. 10:10，后台计算保留两项标题命中的 FR-208，以及学分不够、学期不符、未开放交换的其他匹配。
6. 10:30，审核员尝试提交 EN-108，被学分准入规则拒绝，清单继续待审。
7. 10:40，审核员提交 FR-208，对照清单保留课程编号和匹配证据。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

Nginx 入口是 `http://localhost:18393`，FastAPI 是 `http://localhost:19393`，PostgreSQL 宿主端口是 17893。用 `POST /auth/login` 换取 Bearer JWT，读取 `GET /openapi.json` 查看接口合同。`SEED_DEMO` 控制启动种子，`DB_PASSWORD` 和 `JWT_SECRET` 按部署覆盖，端口可在 `.env` 中修改。

| 模块 | 入口 |
|---|---|
| 合作院校目录 | `GET /catalog` |
| 术语审核 | `GET/POST /glossary`、`POST /glossary/{id}/approve` |
| 对照清单 | `GET/POST /equivalencies`、`GET /equivalencies/{ref}` |
| 异步比对与提交 | `POST /equivalencies/{ref}/compare`、`GET /jobs/{id}`、`POST /equivalencies/{ref}/submit` |

## 匹配口径

根据请求语种先执行不重叠最长词条匹配，再从已审核词典按候选课程语种展开。去除拉丁字母重音，保留拉丁单词边界，中文逐字匹配。每个概念只保留最强命中，标题给 3 分，简介给 1 分。总分除以查询概念数乘 3。同语种标题全文匹配可给 1 分。可提交候选优先，再按得分及课程编号稳定排序。

**完整覆盖口径**：回读（`GET /equivalencies/{ref}` 的 `courses`）只保留覆盖全部查询概念的课程——短标题里的常用词（如标题中的「水文」「模拟」）与长简介里的专业词（如 `hydrology`/`simulation`、`hydrologie`/`modélisation` 或简介中的「水文」「模拟」）都算该概念命中；只对上一个词的课程不进入复核清单。清单最多返回 12 个复核位（`match_sheet.REVIEW_LIMIT`），完整覆盖的课不足 12 门时就按实际数量少显示，不补位。排序在完整覆盖集合内仍按「可提交候选优先、得分降序、课程编号升序」，因此复核位不足时先后顺序确定，重跑不会改变交换生拿到的课。无词条命中会生成空清单供审核。

异步比对由独立 worker 的线程池并发领取任务（`WORKER_CONCURRENCY`，默认 8，`FOR UPDATE SKIP LOCKED`），20 张单各对 1200 门课同送时结果可在数秒内查齐。比对在单个事务内先删后插原子切换命中行：重跑得到同一批行、不新增重复命中；切换中途失败则整笔回滚，旧版清单原样保留。命中译词、字段、分值与排除原因持久化在 `course_match`；提交时按目录数据再检查资格，并把当时的完整命中依据写入 `equivalency_submission` 快照（迁移 `030_submission_snapshot.sql`），此后即使清单重算，已交单记录仍按原命中依据经 `GET /equivalencies/{ref}` 的 `submission` 或 `GET /equivalencies/{ref}/submission` 可查，记录不丢失。已提交的对照单不再接受重跑。

| 约束 | 代码 |
|---|---|
| 语种 `zh/en/fr` 与学期 `autumn/spring` | `domain/contracts.py`、`010_exchange_catalog.sql`、`020_equivalency_requests.sql` |
| 请求状态 `draft/queued/review/submitted` | `domain/briefs.py`、`domain/tasks.py`、`domain/submission.py`、`020_equivalency_requests.sql` |

`backend/domain/` 存放术语、目录、匹配、清单与提交模块。`backend/migrations/` 定义约束。`gateway/` 是 HTTP 反代配置。运行时包含 Python 3.11.2/FastAPI、PostgreSQL 16、Redis 7、独立 Python worker 和 Nginx。通过 Compose 日志诊断 API/worker，本地可用已启动的 PostgreSQL/Redis 启动 `uvicorn main:app` 并另起 `python -m core.queue_worker`。许可证见 `LICENSE`。

## 目录结构

```text
├── backend/                 FastAPI 应用、业务处理和后台任务
│   ├── main.py              应用入口，注册 API 路由并在启动时执行数据库迁移
│   ├── Dockerfile           构建 API 和 worker 共用的 Python 镜像
│   ├── requirements.txt     Python 依赖清单
│   ├── core/                运行配置、权限、数据库、审计与任务队列
│   │   ├── config.py        读取数据库、Redis 和应用运行配置
│   │   ├── auth_routes.py   登录和身份查询接口
│   │   ├── jobs.py          后台任务入队与状态查询
│   │   └── queue_worker.py  线程池并发从 PostgreSQL 取任务，执行后记录结果并更新 Redis 心跳
│   ├── domain/              交换课程目录、双语词表、检索排序及学分对照
│   │   ├── routes.py        业务 API 的路由入口
│   │   ├── glossary.py      管理交换课程检索用的双语词表
│   │   ├── lexical.py       计算跨语检索依赖的词项匹配
│   │   ├── ranking.py       结合查询相关性和学分要求为课程排序
│   │   ├── match_sheet.py   原子替换命中依据，回读完整覆盖的前 12 个复核位
│   │   ├── tasks.py         为 worker 注册本项目的异步任务
│   │   └── seed.py          准备业务演示数据
│   ├── migrations/          按编号执行的 PostgreSQL 迁移，覆盖合作院校课程目录和对照申请
│   │   └── 001_core.sql     创建账号、审计事件和任务队列表
│   └── scripts/             演示环境初始化命令
│       └── seed_demo.py     初始化演示账号并导入业务样例
├── gateway/                 Nginx 网关配置
│   └── default.conf         转发 HTTP 请求到 API，并限制登录频率
├── .env.example             本地启动所需的环境变量示例
└── docker-compose.yml       编排网关、API、worker、PostgreSQL 与 Redis
```
