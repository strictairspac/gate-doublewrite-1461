# 闸北水工·启闭日志双写巡检

在值守交班前识别撕裂、旧代或双损日志页，生成可修复与隔离清单。

## 业务流程

1. 启闭值守
2. 故障页清单
3. 双写复核
4. 修复隔离单

字节级部分写入与页号、代次、内容校验，按已知持久线选择可恢复页。

一次启闭会改写多张日志页，掉电后逐页挑副本可能只恢复半笔。巡检把落盘凭证和页副本对账：凭证确认落盘、且该笔会话涉及的页都能复原，才整笔采用新内容；任一页无法复原或凭证未到，整笔隔离，笔内其余可复原页也不采用。共用日志页按启闭顺序处理，上游会话在该页被隔离时，依赖同一页的后续会话一并隔离，无关会话照常恢复。晚到的落盘记录在新一批复演中补入并参与对账，首批已签核的原证据保持不变。修复隔离单逐笔列出恢复结论、凭证状态、可复原/受阻页数与卡点说明。

闸北水工的 9 人值守及 DBA 小组以前凭日志拷贝时间判定恢复顺序。撕裂页能打开但内容错误，旧代副本经常通过校验，同代副本冲突不能靠时间戳解释。上游是已脱敏的闸控日志页和故障注入输入，下游是负责修复隔离审批的当班主管。

07:10–07:15 采集 N1 的 021–025 页；07:18–07:23 录入第二版启闭日志；07:25 按故障发生阶段造出二进制页；07:27 核对页号、代次和 SHA-256；07:28 检查退代拒绝；07:30 查看 N1-021 修复文本；07:35 为 N1-023 与 025 导出隔离证据。

模拟页通过页号、代次、正文长度和字节内容计算校验和。双写持久化之后断电，可从正确代次的双写页恢复损坏目标页；持久前断电则保留前代。部分写入后若目标字节恰好与完整新版一致，校验通过并保留目标页。假设数据库已提供可信的持久代。模拟器在内存中选择可读取的页内容，MySQL 保存批单和复核结果。

## 启动

```sh
cp -n .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
```

打开 <http://localhost:18257>。OpenAPI 在 <http://localhost:19257/docs>，数据库映射到本机 17757。所有暴露端口只绑定回环地址。Compose 启动 frontend、backend、worker、db、redis，各自通过健康探针检查。数据库、Redis 和共享产物目录各有命名卷；任务状态及导出内容以数据库中的证据为准。

首次启动时幂等载入演示数据。手动载入可运行 `docker compose exec -T backend python -m scripts.seed_demo`。常规停止可用 `docker compose down`。验收环境清理才加 `-v`，它会删除本项目的数据卷。

## 角色与交接

演示账号共用口令 `Demo-DbWorkbench-2026`。

| 登录名 | 角色 | 可执行操作 |
|---|---|---|
| operator | 资料操作员 | 登记业务资料、设置「撕裂写入前缀（字节，1–128）」、提交、查看和下载结果 |
| reviewer | 业务复核员 | 查看执行证据、签署单次复核、下载交接单 |
| viewer | 只读观察员 | 查看资料、执行结果及审计，下载证据 |

选用「GT-N1-1125 / 北一闸启闭整笔对账（首批）」对应的演示资料，保存一份复演资料，再以默认参数 6 提交。worker 保存结果摘要、启闭会话台账、页面采用明细和 SHA-256。再选用「GT-N1-1126」复演资料提交，可看到晚到凭证补入后 KQ-05 由隔离转为整笔恢复，而首批批次的已签核证据不变。复核员登录后在「修复隔离单」签署。

整笔对账资料用 `sessions` 描述按启闭顺序排列的会话，每笔会话含 `session`（启闭号）与 `entries`（日志页条目，字段与逐页资料一致）；`vouchers` 列出已确认落盘的启闭号，`late_vouchers` 列出本批复演才补到的落盘记录。仅含 `pages` 的逐页资料仍按原口径处理，两种格式由同一入口自动识别。

## 开发说明

| 部分 | 实现 |
|---|---|
| 前端 | 原生 HTML、CSS、JavaScript ES Modules、Nginx |
| 后端 | Python 3.11、FastAPI、SQLAlchemy、JWT |
| 数据库 | MySQL 8.0 |
| 后台执行 | Redis 通知、数据库持久任务队列和行锁、Python worker |

域模型按职责拆分：`domain/image.py` 负责成像与校验和，`domain/fault.py` 负责断电阶段故障注入，`domain/recovery.py` 负责单页副本选择，`domain/ledger.py` 负责凭证对账、整笔裁决与共用页级联隔离，`domain/scenario.py` 负责资料校验、两种格式入口与结果口径。纯标准库的域逻辑可用 `python3 -I -m unittest discover -s tests` 直接验证，无需启动数据库。

角色枚举在 `backend/src/constants/roles.py`、`frontend/src/constants/roles.js`，用于服务端访问控制、账号初始化、前端导航与签署。批次状态在 `backend/src/constants/job_state.py`、`frontend/src/constants/states.js`，用于队列、状态 API、状态标记与轮询。登记、提交、完成和签署事件写入审计表。从 `backend/src/domain/scenario.py` 调整输入校验与演示口径，运行 `docker compose up -d --build --wait` 查看变更。数据库表结构在 `backend/src/models` 和 `backend/migrations`，输入模型在 `backend/src/schemas`。业务页和请求接口在 `frontend/src/pages`、`frontend/src/api`。资料、执行、复核三个工作流实体各有独立表和 API；场景输入及结果保留在所属资料和批次中。

`COMPOSE_PROJECT_NAME` 设置栈名，`FRONTEND_PORT`、`BACKEND_PORT`、`DB_PORT` 设置端口。通过 `DB_PASSWORD`、`JWT_SECRET`、`DEMO_PASSWORD` 配置本地凭据。设置 `SEED_DEMO=false` 可关闭演示数据载入，此时数据库初始没有演示账号。数据库密码调整后，已有数据卷需在数据库内同步修改用户密码。

## 验收范围

合成页与撕裂故障用于复演，恢复文本和隔离结果作为证据。实际数据库存储由 MySQL 承担。 当前界面用 JSON 编辑业务资料，以 JSON 下载证据。过程和截图保存在批次的 [验收记录](../../test-artifacts/gb-6108/TESTING.md)。

[MIT License](LICENSE)
