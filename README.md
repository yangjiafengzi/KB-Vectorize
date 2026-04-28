# KB-Vectorize

基于 **Milvus 2.6+** 混合检索架构与**阿里云 DashScope** 嵌入模型的本地知识库向量化系统。支持学术文献、项目文献、田野调查笔记三种知识库的增量导入，自动生成密集 + 稀疏双路向量，实现混合检索。

## 特性

- **混合检索** — Milvus 2.6 Embedding Function 自动生成密集（text-embedding-v3）+ 稀疏（BM25）双向量
- **双层切片** — 粗块（8KB 父块）+ 细块（1KB 子块），父子关联，兼顾宏观理解与精确检索
- **三种知识库** — 学术文献库、项目文献库、田野调查知识库，各自拥有定制化 Schema
- **增量导入** — SQLite 状态跟踪：仅处理新增/修改文件，自动清理已删除文件
- **中断恢复** — 导入中断后下次运行自动恢复
- **元数据提取** — 自动解析文件名中的作者/年份/标题，从 `_项目信息.md` 提取田野调查元数据
- **多编码兼容** — 支持 UTF-8、UTF-16、GBK/GB18030 等多种编码

## 系统架构

```
KB_ROOT/
├── zotero文献库/library/          → academic_library（学术文献总库）
├── 项目文献/<项目名>/              → proj_<拼音>（项目文献库）
└── 田野调查笔记/<项目名>/
    ├── _项目信息.md                 → 元信息文件（不入库）
    ├── 笔记/                        → source_type='note'
    └── 其他材料/                    → source_type='supplement'
```

## 前置条件

- **Milvus 2.6+** 已启动，且配置了 `DASHSCOPE_API_KEY`
- **Python 3.10+**
- **DashScope API Key**（用于 text-embedding-v3 嵌入）

### 启动 Milvus

```yaml
# docker-compose.yml
services:
  standalone:
    container_name: milvus-standalone
    image: milvusdb/milvus:v2.6.x
    environment:
      - DASHSCOPE_API_KEY=sk-your-key
    ports:
      - "19530:19530"
      - "9091:9091"
    volumes:
      - ./volumes/milvus:/var/lib/milvus
```

```bash
docker compose up -d
```

## 快速开始

```bash
# 1. 克隆并安装依赖
git clone <仓库地址>
cd KB-Vectorize
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，将 KB_ROOT 设置为你的知识库根目录

# 3. 运行导入
python main.py
```

导入流程自动完成以下步骤：

1. 连接 Milvus，创建/验证 Collection（含 Embedding Function、索引）
2. 扫描三个数据源目录
3. 检测新增、修改和已删除的文件
4. 切片并插入文档（Milvus 自动生成向量）
5. 输出导入统计信息

## 配置说明

所有配置通过环境变量（或 `.env` 文件）管理：

| 变量                  | 默认值                   | 说明                  |
| --------------------- | ------------------------ | --------------------- |
| `MILVUS_HOST`       | `localhost`            | Milvus 服务地址       |
| `MILVUS_PORT`       | `19530`                | Milvus 服务端口       |
| `KB_ROOT`           | `~/knowledge_base`     | 知识库根目录          |
| `KB_LIB_DIR`        | `zotero文献库/library` | 学术文献子目录        |
| `KB_PROJ_DIR`       | `项目文献`             | 项目文献子目录        |
| `KB_FIELD_DIR`      | `田野调查笔记`         | 田野调查笔记子目录    |
| `KB_DB_PATH`        | `./import_state.db`    | SQLite 状态数据库路径 |
| `KB_COARSE_SIZE`    | `8192`                 | 粗块大小（字节）      |
| `KB_COARSE_OVERLAP` | `1024`                 | 粗块重叠量（字节）    |
| `KB_FINE_SIZE`      | `1024`                 | 细块大小（字节）      |
| `KB_FINE_OVERLAP`   | `256`                  | 细块重叠量（字节）    |

> **注意：** `DASHSCOPE_API_KEY` 需要在 **Milvus 服务端**（Docker 环境变量）配置，而非 `.env` 中。嵌入函数在服务端执行。

## Collection Schema

### 通用字段（所有 Collection 共享）

| 字段名          | 类型                | 说明                                  |
| --------------- | ------------------- | ------------------------------------- |
| `id`          | INT64               | 主键，自增                            |
| `text`        | VARCHAR(65535)      | 文本片段，启用中文分词器              |
| `source_file` | VARCHAR(512)        | 来源文件相对路径                      |
| `chunk_index` | INT32               | 当前粒度下的片段序号                  |
| `granularity` | VARCHAR(16)         | `coarse`（粗块）或 `fine`（细块） |
| `parent_id`   | INT64               | 细块指向所属粗块的 id                 |
| `vector`      | FLOAT_VECTOR(1024)  | 密集向量（自动生成）                  |
| `sparse`      | SPARSE_FLOAT_VECTOR | BM25 稀疏向量（自动生成）             |
| `created_at`  | INT64               | 导入时间戳                            |

### academic_library 额外字段

| 字段名       | 类型         | 说明                                      |
| ------------ | ------------ | ----------------------------------------- |
| `language` | VARCHAR(16)  | `zh`（中文）或 `en`（英文），自动检测 |
| `author`   | VARCHAR(256) | 作者，从文件名解析                        |
| `year`     | INT32        | 发表年份，从文件名解析                    |
| `title`    | VARCHAR(512) | 文章标题，从文件名解析                    |

### fieldwork_kb 额外字段

| 字段名            | 类型          | 说明                                          |
| ----------------- | ------------- | --------------------------------------------- |
| `source_type`   | VARCHAR(32)   | `note`（笔记）或 `supplement`（补充材料） |
| `source_path`   | VARCHAR(1024) | 原始文件所在目录                              |
| `project_name`  | VARCHAR(256)  | 调研项目名                                    |
| `location`      | VARCHAR(256)  | 调研地点                                      |
| `research_date` | VARCHAR(64)   | 调研时间段                                    |
| `researchers`   | VARCHAR(512)  | 调研人员                                      |
| `notes`         | VARCHAR(2048) | 项目备注/概述                                 |

## 项目结构

```
KB-Vectorize/
├── main.py              # 一键导入入口
├── config.py            # 配置（环境变量）
├── chunker.py           # 切片逻辑（按字节滑动窗口）
├── models.py            # Milvus Schema、Embedding Function、索引
├── scanner.py           # 文件扫描、分类、增量状态管理
├── importer.py          # 导入流程编排
├── requirements.txt     # Python 依赖
├── .env.example         # 配置模板
├── agents/              # Agent 提示词示例
│   ├── fieldwork_analyst.md   # 田野调查数据分析师
│   └── academic_advisor.md    # 学术写作顾问
└── tools/               # 辅助工具脚本
    ├── rebuild.py       # 删除并重建所有 Collection
    ├── verify_all.py    # 综合验证套件
    ├── scan.py          # 扫描并列出数据源
    ├── check_state.py   # 对比 SQLite 状态与磁盘文件
    ├── check_fail.py    # 检查失败/中断的文件
    ├── check_db.py      # 快速查看 SQLite 记录数
    └── run_import.py    # 无交互导入（供自动化调用）
```

## 文件命名规范

学术文献文件请遵循以下格式：

```
作者 - 年份 - 标题.md
```

示例：`Abbott - 1988 - Transcending general linear reality.md`

语言检测（`zh`/`en`）根据文件名中中英文字符比例自动判断。

## 田野调查元数据

在每个田野调查项目目录下放置 `_项目信息.md` 文件：

```markdown
# 项目信息

## 基本信息
- 调研地点：某省某市某县某镇某村
- 调研时间：2026年3月
- 调研人员：张三、李四
- 调研主题：基层治理与产业发展

## 备注
关于某村产业发展和基层治理的田野调查项目。
```

此文件不会被切片入库，仅用于提取元数据并附加到该项目的所有 chunk 上。

## 增量更新逻辑

| 场景                              | 行为                           |
| --------------------------------- | ------------------------------ |
| 新文件                            | 切片 + 入库                    |
| 文件已修改（哈希变化）            | 删除旧向量 → 重新处理         |
| 文件未变化                        | 跳过                           |
| 上次中断（status=`processing`） | 重新处理                       |
| 文件已删除                        | 从 Milvus 和 SQLite 中清理     |
| 项目 Collection 为空              | 自动删除 `proj_*` Collection |

## 索引配置

| 字段             | 索引类型              | 参数                              |
| ---------------- | --------------------- | --------------------------------- |
| `vector`       | HNSW                  | M=16, efConstruction=256, 度量=IP |
| `sparse`       | SPARSE_INVERTED_INDEX | BM25                              |
| `language`     | INVERTED              | 标量索引                          |
| `source_type`  | INVERTED              | 标量索引                          |
| `project_name` | INVERTED              | 标量索引                          |

## 检索示例

```python
from pymilvus import Collection, AnnSearchRequest, RRFRanker

coll = Collection("academic_library")
coll.load()

# 密集向量检索
results = coll.search(
    data=["社会学理论"],
    anns_field="vector",
    param={"metric_type": "IP", "params": {"ef": 128}},
    limit=5, output_fields=["title", "author"]
)

# 混合检索（密集 + 稀疏，RRF 重排序）
dense_req = AnnSearchRequest(
    data=["社会学理论"], anns_field="vector",
    param={"metric_type": "IP", "params": {"ef": 128}}, limit=10
)
sparse_req = AnnSearchRequest(
    data=["社会学理论"], anns_field="sparse",
    param={"metric_type": "BM25"}, limit=10
)
results = coll.hybrid_search(
    reqs=[dense_req, sparse_req],
    rerank=RRFRanker(),
    limit=5, output_fields=["title", "author"]
)
```

## Agent 提示词示例

`agents/` 目录下提供了两个可直接使用的 AI Agent 系统提示词，配合 KB-Vectorize 的知识库检索能力使用：

### 1. 田野调查数据分析师 (`agents/fieldwork_analyst.md`)

基于 `fieldwork_kb` Collection，对一手田野调查资料进行事实驱动的查询、总结与数据计算。

**核心能力**：

- 自动区分「总结事实」「查找事实」「计算数据」三种意图，调整检索策略
- 双路并行检索（语义搜索 + BM25 关键词搜索），子块命中后回取父块获取完整上下文
- 内置 Chain-of-Verification 事实核查流程：逐条回溯核实 → 交叉验证 → 删除无源声称
- 严格的零幻觉纪律：禁止四舍五入、禁止自行推算、所有计算必须调用数学 MCP 工具

### 2. 学术写作顾问 (`agents/academic_advisor.md`)

基于 `academic_library` 和 `proj_*` Collection，结合联网搜索，对论文段落进行深度诊断。

**核心能力**：

- Milvus 三路并行检索（精炼关键词 BM25 + 描述性短句 BM25 + 论点驱动语义搜索），中英文双搜
- 父子块 + 邻近父块上下文扩取，确保理解完整论证
- 联网搜索作为独立信息源，发现用户未检索到的新研究与竞争性观点
- 结构化输出：问题诊断（含学术盲区）→ 改进建议（立即可操作）→ 扩展对话 → 资源支持

### 使用方式

1. 先用 KB-Vectorize 将你的文档导入 Milvus
2. 将对应的提示词文件内容复制为 AI 客户端（支持 MCP 工具调用的 Claude、GPT 等）的系统提示词
3. 确保 Milvus MCP 工具已连接并指向你的 Milvus 实例
4. 通过 Agent 直接查询和对话

> **提示**：这两个提示词是通用的方法论模板。你可以根据自己的资料编号体系、学科领域和研究习惯对它们进行调整。

## 许可证

MIT — 详见 [LICENSE](LICENSE)。
