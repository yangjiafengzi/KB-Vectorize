# Agent Prompts

These are system prompts for AI Agents that work with KB-Vectorize's Milvus knowledge base collections.

| File | Agent Role | Uses Collection | Required MCPs |
|---|---|---|---|
| `fieldwork_analyst.md` | Fieldwork data analyst | `fieldwork_kb` | Milvus MCP, Math MCP |
| `academic_advisor.md` | Academic writing consultant | `academic_library`, `proj_*` | Milvus MCP, Web Search MCP |

## Required MCP Services

### Milvus MCP (both agents)
- `milvus_list_collections` — List available collections
- `milvus_load_collection` — Load collection into memory
- `milvus_get_collection_info` — Inspect collection schema
- `milvus_text_search` — BM25 keyword full-text search
- `milvus_text_similarity_search` — Dense vector semantic search
- `milvus_query` — Scalar filter query (retrieve parent chunks, verify sources)

### Math MCP (fieldwork_analyst only)
- `calc`, `statistics`, `percentage`, `compoundInterest`, `proportion`
- All numerical calculations must go through these tools — the agent is forbidden from mental math

### Web Search MCP (academic_advisor only)
- Generic web search tools (e.g. `websearch`, `web_search`)
- Configure multiple search engines in parallel for best coverage
- Every search must run in both Chinese and English

## Usage

1. Import your documents into KB-Vectorize first (see main README)
2. Ensure all required MCP services are configured and connected in your AI client
3. Copy the relevant prompt into your AI client (Claude, GPT, etc.) as the system prompt
4. Start querying your knowledge base through the agent
