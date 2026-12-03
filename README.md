# 砖途 · 市政铺装余料跨库召回

为栖原市政养护二队的 11 名库管、带班和质检人员查找可直接修补的回收铺装砖。三处库以前分别更新盘存表，带班要逐库问规格和整砖片数，交叉用途的临时替代模糊，回复当晚又可能早于下一班盘点。砖途接收三库过账、养护工程需料单、质检替代审批，向现场带班和库管交付一张唯一调拨联。

## 工作方式

- **台账与盘点**。由库管逐批入账，货品规格含长、宽、厚和表面型式。管理员复盘现场未锁定余量时附上读取时的账面值，账存变化会要求重新核对。
- **用途替代资格**。质检按请求规格、供货规格、工程用途签发或撤回资格。仅长宽厚、表面都一致的规格可以进入审核；慢行用途审核不会授权车行。
- **工地需料与召回**。按单批满足所需整片数筛选，硬约束包含最低品相、兼容规格和工地半径。真实 Worker 保存候选批次、分数、召回通道位次和读取时的库存。
- **调拨联**。只允许最新召回中的批次被选中，锁定时复查现行资格和实存。锁库、状态迁移与调拨联同一事务提交。

| 账号 | 演示密码 | 可做的事 |
|---|---|---|
| viewer | `viewer-wangxu-demo` | 查询台账、需料、候选和调拨联 |
| operator | `operator-wangxu-demo` | 新增台账批次和需料、发起召回、锁料 |
| admin | `admin-wangxu-demo` | 拥有操作权限，审批或撤销替代，回写盘点 |

## 一天的交接

1. 08:10，库管读《龙沙路东段翻修-移交.csv》，北渠周转场 C-108 有 150 片可用的 60 毫米灰岩面花岗岩。
2. 08:25，桥下临时库确认同规格 B-207 有 110 片 B 级整砖，另有 160 片玄武岩 B-221。
3. 09:00，带班查看《桥北坡道找补-031.json》，桥北两段坡道需要 90 片，允许 B 级，搜库半径 6 千米。
4. 09:15，工地发起 WALK-031 召回。C-108 和 B-207 命中规格通道，已获慢行区资格的 B-221 另从替代通道入围。
5. 09:40，北渠盘点发现 C-108 仅余 50 片可用。质检暂停 B-221 用料资格；两个旧候选在锁料时分别拒绝。
6. 10:00，带班重新召回后选 B-207，系统锁定 90 片，账面可用量更新为 20 片。
7. 10:05，库管读 WALK-031 的调拨联，复核发往桥北两段坡道；再次提交同单会得到 409。

上述文件名和记录为合成场景。启动数据预置需料、余料和慢行资格，不预置召回与调拨。

## 召回口径

先按用途批准名单、品相等级、单批够量与本地投影距离过滤。完全规格通道按品相、片数排序，获准替代通道按审批偏好、品相和片数排序，距离通道按欧氏距离排序。各通道最多取 40 批。按 `Σ w_c/(20+r_c)` 融合，其中 `r_c` 从 1 开始，完全规格、批准替代、距离的权重分别为 1.2、0.9 和 0.8。最多持久化 20 批，同分选近库再比批次号。固定台账、替代规则与需料产生相同的排名和分数。无候选时召回成功保存 0 行；现场库存不足、资格撤销或旧批次会阻止锁料。

## 权重试调与新旧对照

库管可把三套通道权重保存为**权重版次**（迁移 `014_weight_trial.sql` 预置 `LEGACY` 旧版，权重即上述 1.2/0.9/0.8，初始为 active 且是基线锚点），再对同一次搜料生成旧版/新版两份前二十名对照。

- `GET /recall-weight-versions`（别名 `/recall-weights`）列出版次、权重、`active` 与 `is_baseline`。
- `POST /recall-weight-versions`（admin/operator）建版，请求体 `{"code","label","weights":{"exact":1.5,"substitution":0.6,"nearby":1.0},"note"}`；也接受扁平的 `exact/substitution/nearby` 或 `exact_weight` 等别名，`"activate": true` 可建版即切换。
- `POST /recall-weight-versions/{id或code}/activate`（或 `POST /recall-weight-versions/switch`，体传 `{"version": id或code}`）切换当前生效版次。切换在一个事务内把旧 active 置为 `retired`、目标置为 `active`；权重非法或版次不存在时请求失败，事务回滚，**旧版继续生效**。
- `POST /recall-comparisons`（admin/operator，202）发起对照：`{"requisition_code":"WALK-031","baseline_version":"LEGACY","candidate_version":"<新版code或id>"}`；两侧版次均可省略（旧版默认 `LEGACY` 基线，新版默认当前 active，否则取最近创建的非基线版次）。别名入口：`POST /weight-comparisons`、`POST /requisitions/{code}/weight-comparison(s)`。
- `GET /recall-comparisons/{id}` 取结果（别名 `/weight-comparisons/{id}`，需轮询至 `succeeded`；也可查 `GET /jobs/{job_id}`）。响应同时给出 `old`/`new` 与 `baseline`/`candidate` 两侧，每侧含 `version{id,code,label,weights}`、`candidate_count` 和 `candidates`（rank、lot_code、score、channels、`version_code/label/weights` 逐行标注）。`GET /recall-comparisons?requisition_code=` 与 `GET /requisitions/{code}/weight-comparisons` 列历史；`POST /recall-comparisons/{id}/resume` 为中断/失败后重新排队，已成功的对照幂等返回。

一致性口径：

1. **排队即冻结**。创建对照的同一事务内保存搜料单、排队时盘存候选宇宙（片数、品相、坐标与距离）和已批准替代资格（含审批偏好），并复制两套权重及其版次标识。Worker 中断恢复只重算冻结快照，不再读当前盘存、资格或 active 版次；重复执行幂等，候选不重复。
2. **权重随排队钉住**。普通 `POST /requisitions/{code}/recall` 入队时把当时 active 版次的 id/code/权重写入 job 载荷与 `recall_runs` 新列；切换后，切换前排队的搜料无论何时出榜都用原权重。历史无钉住信息的任务回落到 `LEGACY` 口径。
3. **正式榜不受对照影响**。对照结果只写 `recall_comparisons*` 独立表；现场锁料仍按 `recall_runs` 中该需料单最新正式榜与现行复查执行，对照任务进行期间搜料照常接单、领料照常锁批。

## 启动与开发

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18392/health
```

网关为 `http://127.0.0.1:18392`，FastAPI 直连为 `http://127.0.0.1:19392`，PostgreSQL 为 `127.0.0.1:17892`。从 `POST /auth/login` 获取 JWT 后以 `Authorization: Bearer <token>` 请求；接口契约见 `GET /openapi.json`。开发时可在宿主替换 `DATABASE_URL` 与 `REDIS_URL` 指向自己的测试库和 Redis，用 Python 3.11.2 执行 `pip install -r requirements.txt`，从 `backend/` 执行 `uvicorn main:app` 和 `python -m core.queue_worker`。

| 模块 | HTTP 入口 | 目录 |
|---|---|---|
| 规格、台账、盘点 | `GET /stock/catalog`、`GET /stock/lots`、`POST /stock/lots`、`POST /stock/lots/{code}/recount` | `backend/domain/inventory.py` |
| 用途替代 | `GET /substitutions`、`POST /substitutions/review` | `backend/domain/compatibility.py` |
| 需料与候选 | `GET /requisitions`、`POST /requisitions`、`POST /requisitions/{code}/recall`、`GET /recall-runs/{id}` | `backend/domain/requisition.py`、`recall.py` |
| 权重版次与新旧对照 | `GET/POST /recall-weight-versions`、`POST /recall-weight-versions/{ref}/activate`、`POST /recall-comparisons`、`GET /recall-comparisons/{id}`、`POST /recall-comparisons/{id}/resume` | `backend/domain/weights.py`、`comparison.py`、`weight_routes.py` |
| 锁料 | `GET /requisitions/{code}/allocation`、`POST /requisitions/{code}/allocation` | `backend/domain/allocation.py` |

Python 3.11.2 与 FastAPI 提供 HTTP 接口，PostgreSQL 16 保存台账、审计和持久任务，Redis 7 保存 Worker 心跳，Nginx 为入口网关；Compose 共五个服务。配置项见 `.env.example`，启动参数包括端口、数据库密码、JWT 密钥、自动演示数据开关与三角色密码。对外环境应替换演示凭据。枚举 `SiteUse`、`Grade`、`RuleState` 定义在 `backend/domain/contracts.py` 并由 SQL 约束保护，`open/allocated` 状态由需料和调拨模块及迁移约束共同定义。

许可见 [LICENSE](LICENSE)。
