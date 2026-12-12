# Wind RAG · 知识问答库

一个最小可用的 RAG（检索增强生成）知识问答库。

- 后端：Python 3.12 + FastAPI + SQLAlchemy 2.0 + MySQL 8.0
- 检索：**混合检索**（向量 + MySQL 关键词全文索引，经 RRF 融合）；可切换 `vector` / `keyword` / `hybrid`
- 模型：阿里云百炼（OpenAI 兼容端点），`text-embedding-v3` 做向量、`qwen-plus` 做生成
- 文档：PDF / Word(.docx) / TXT / Excel(.xlsx, .xls) / Markdown
- 认证：服务端会话令牌（非 JWT）+ `scrypt` 密码哈希，登录后方可使用系统
- 前端：Vue3 + Vite + TDesign + Pinia（UI 参考 Nora 风格），SSE 流式回答 + 引用溯源

## 目录结构

```
app/
  main.py            FastAPI 入口（自动建库建表、托管前端 dist、SPA 回退）
  config.py          .env 配置
  db.py              SQLAlchemy engine / session / 自动建库
  models.py          kb / document / chunk / chat_session / message
  schemas.py         Pydantic 模型
  llm.py             百炼 embedding + 流式 chat
  identity/          认证：security(scrypt/token) / models / schemas / service / deps / router
  rag/
    parser.py        PDF/Word/TXT/Excel/Markdown 解析
    splitter.py      递归分块（带 overlap）
    ingest.py        异步入库：解析 -> 分块 -> embedding -> 写库
    retrieve.py      向量检索 + 检索器工厂（预留扩展点）
  api/
    kb.py            知识库 / 文档接口
    chat.py          SSE 流式问答 + 会话
frontend/
  src/
    api.ts           API 封装（令牌注入、401 跳转、SSE 解析）
    router.ts        路由与登录守卫
    stores/auth.ts   Pinia 认证状态
    views/           登录 / 知识库 / 文档 / 问答页
scripts/
  smoke.py           后端接口冒烟测试（sqlite，含认证流程）
  e2e_auth.ps1       真实 MySQL 端到端认证测试
run.py               启动入口
```

## 前置

- Python 3.12（本项目用 `py -3.12`）
- MySQL 8.0（已安装并运行，需要有建库权限的账号）
- Node.js 18+（仅前端本地开发需要；直接用后端托管 dist 则无需）

## 快速开始

### 1. 配置 `.env`

复制 `.env.example` 为 `.env`，至少修改两项：

```ini
DATABASE_URL=mysql+pymysql://root:你的MySQL密码@127.0.0.1:3306/wind_rag?charset=utf8mb4
DASHSCOPE_API_KEY=sk-你的百炼Key
```

> 首次启动会自动创建 `wind_rag` 数据库和数据表，并自动为 `chunk.content` 创建 `ngram` 全文索引，无需手动执行 SQL。
> 密码请使用英文/数字，`pymysql` 无法编码非 ASCII 密码。

### 2. 启动后端

```powershell
cd d:\WorkSpace\wind
.\.venv\Scripts\Activate.ps1
python run.py          # 或 uvicorn app.main:app --reload --port 8000
```

- 健康检查：http://127.0.0.1:8000/health
- API 文档：http://127.0.0.1:8000/docs

### 3. 前端

两种方式任选其一：

```powershell
# 方式 A：后端托管已构建的前端（最简单，dist 由 npm run build 生成）
# 直接访问 http://127.0.0.1:8000

# 方式 B：前端本地开发（热更新，自动代理 /api 到 8000 端口）
cd frontend
npm install
npm run dev            # 打开 http://localhost:5173
```

前端改动后执行 `npm run build` 重新生成 `dist`，后端会直接托管。

## 使用流程

1. 访问 http://127.0.0.1:8000，未登录会展示全屏登录页（无侧边栏）
2. 使用「立即注册」创建账号，或直接登录
3. 「知识库」页新建知识库
4. 顶部选择该知识库 → 「文档管理」上传文件，等待状态变为 **已就绪**（后台解析 + 向量化）
5. 「知识问答」页提问，答案下方展示引用来源（文档 / 片段序号 / 相关度 / 原文摘录）
6. 右上角用户菜单可修改昵称/密码或退出登录

## 认证说明

- 服务端不透明会话令牌（非 JWT），令牌明文不落库，只存 SHA-256 哈希
- 密码用 Python 标准库 `scrypt` 单向散列（零额外依赖）
- 登录后，所有知识库/文档/问答接口均需携带 `Authorization: Bearer <token>`；前端自动注入，收到 401 自动跳回登录页
- 退出登录会吊销当前令牌，令牌立即失效
- 默认会话 24 小时过期（`.env` 的 `SESSION_TTL_HOURS` 可调）

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| POST | `/api/auth/register` | 注册 `{email, password, display_name}`，返回 `{token, user}` |
| POST | `/api/auth/login` | 登录 `{email, password}`，返回 `{token, user}` |
| POST | `/api/auth/logout` | 吊销当前令牌 |
| GET | `/api/auth/profile` | 当前用户信息 |
| PUT | `/api/auth/profile` | 修改昵称 / 密码 |
| GET / POST | `/api/kb` | 列出 / 创建知识库 |
| DELETE | `/api/kb/{kb_id}` | 删除知识库（级联文档、chunk、会话） |
| GET | `/api/kb/{kb_id}/documents` | 文档列表与状态 |
| POST | `/api/kb/{kb_id}/documents` | 上传文档（multipart，字段名 `file`），后台异步入库 |
| DELETE | `/api/documents/{doc_id}` | 删除文档及其向量 |
| POST | `/api/chat` | 问答 `{kb_id, question, session_id?}`，返回 SSE 流 |
| GET | `/api/chat/sessions?kb_id=` | 会话列表 |
| GET | `/api/chat/sessions/{id}/messages` | 会话消息 |
| DELETE | `/api/chat/sessions/{id}` | 删除会话 |

除 `/health` 和 `/api/auth/*` 外，其余接口都需要登录令牌。

SSE 事件格式（每行 `data: {json}`）：

```json
{"type": "session", "session_id": 1}
{"type": "token", "content": "答"}
{"type": "done", "citations": [{"index": 1, "doc_id": 2, "filename": "手册.pdf", "seq": 0, "score": 0.82, "snippet": "..."}]}
```

## 实现要点

- **入库幂等**：同一知识库内按文件内容 SHA256 去重；失败文档重新上传会自动重试。
- **后台处理**：上传秒级返回，解析/分块/向量化在 BackgroundTask 中进行，前端轮询状态。
- **分块**：按段落/句号递归切分，默认 `CHUNK_SIZE=500`、`CHUNK_OVERLAP=80`（`.env` 可调）。
- **向量检索**：embedding 以 JSON 存 `chunk` 表，查询时加载该知识库全部向量做 numpy 余弦相似度取 top-k（默认 5）。小库毫秒级。
- **关键词检索**：MySQL `ngram` 全文索引（`chunk.content`），适合精确词、人名、型号、数字等向量容易漏掉的内容。
- **混合检索（默认）**：向量与关键词分别召回候选，经 RRF（Reciprocal Rank Fusion）融合后再取 top-k。`.env` 中 `RETRIEVER=vector|keyword|hybrid` 可切换；`VECTOR_TOP_K`、`KEYWORD_TOP_K`、`RRF_K` 可调。
- **检索切换**：`app/rag/retrieve.py` 的 `get_retriever()` 工厂控制模式，切换不影响上层问答逻辑。
- **拒答**：检索无结果时不调用大模型，返回确定性拒答文案。

## 混合检索能提升多少？

没有固定数字，取决于你的语料和问题类型：

- **提升明显的场景**：问题含人名、产品型号、编号、精确术语、数字等——向量容易"理解了但没记住原词"，关键词能直接命中，混合后这类查询的召回通常能提升约 **10%~30%**。
- **提升有限的场景**：纯语义/同义改写类问题——向量本就更擅长，关键词贡献小。
- **成本**：混合比纯向量多一次全文索引 SQL（通常几毫秒~几十毫秒），问答整体延迟几乎无感；向量计算方式不变。
- **建议**：用你自己的文档集，分别设置 `RETRIEVER=vector` 与 `hybrid` 对比相同问题的引用命中情况，再决定长期用哪种。

## 测试

后端冒烟测试（不依赖 MySQL / 百炼 Key，用 sqlite 验证接口、认证流程与解析器）：

```powershell
$env:DATABASE_URL='sqlite:///./smoke.db'
.\.venv\Scripts\python.exe scripts\smoke.py
Remove-Item smoke.db
```

真实 MySQL 端到端认证测试（需 `.env` 已配置且 MySQL 运行）：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\e2e_auth.ps1
```

## 常见问题

- **`Access denied` / 建库失败**：检查 `.env` 中 MySQL 账号密码与建库权限；密码须为 ASCII。
- **文档状态一直「失败」**：查看页面错误信息，多为 `DASHSCOPE_API_KEY` 未配置或无效。
- **回答不带引用 / 检索为空**：确认文档状态为「已就绪」，且提问与该知识库内容相关。
- **embedding 报错**：百炼 embedding 单次最多 10 条，代码已自动分批；若更换模型请确认其批量上限。
- **登录后立刻被踢回登录页**：`SESSION_TTL_HOURS` 过短或后端重启后令牌已失效，重新登录即可。
