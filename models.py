from pymilvus import (
    CollectionSchema,
    DataType,
    FieldSchema,
    Function,
    FunctionType,
    Collection,
    connections,
    utility,
)

from config import HNSW_INDEX, SPARSE_INDEX, MILVUS_HOST, MILVUS_PORT

EMBEDDING_DIM = 1024


def connect():
    connections.connect(host=MILVUS_HOST, port=MILVUS_PORT)


def _base_fields() -> list[FieldSchema]:
    return [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=65535, enable_analyzer=True, analyzer_params={"type": "chinese"}),
        FieldSchema(name="source_file", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="chunk_index", dtype=DataType.INT32),
        FieldSchema(name="granularity", dtype=DataType.VARCHAR, max_length=16),
        FieldSchema(name="parent_id", dtype=DataType.INT64),
        FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=EMBEDDING_DIM),
        FieldSchema(name="sparse", dtype=DataType.SPARSE_FLOAT_VECTOR),
        FieldSchema(name="created_at", dtype=DataType.INT64),
    ]


def _build_functions() -> list[Function]:
    dense_func = Function(
        name="text_dense_emb",
        input_field_names=["text"],
        output_field_names=["vector"],
        function_type=FunctionType.TEXTEMBEDDING,
        params={
            "provider": "dashscope",
            "model_name": "text-embedding-v3",
        },
    )
    bm25_func = Function(
        name="text_bm25_emb",
        input_field_names=["text"],
        output_field_names=["sparse"],
        function_type=FunctionType.BM25,
    )
    return [dense_func, bm25_func]


def _create_indexes(coll: Collection, scalar_fields: list[str] = None):
    coll.create_index(field_name="vector", index_params=HNSW_INDEX)
    coll.create_index(field_name="sparse", index_params=SPARSE_INDEX)
    if scalar_fields:
        for field in scalar_fields:
            coll.create_index(field_name=field, index_params={"index_type": "INVERTED"})


def ensure_academic_library() -> Collection:
    name = "academic_library"
    if utility.has_collection(name):
        return Collection(name=name)
    fields = _base_fields() + [
        FieldSchema(name="language", dtype=DataType.VARCHAR, max_length=16),
        FieldSchema(name="author", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="year", dtype=DataType.INT32),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=512),
    ]
    schema = CollectionSchema(fields=fields, description="学术文献总库")
    for func in _build_functions():
        schema.add_function(func)
    coll = Collection(name=name, schema=schema)
    _create_indexes(coll, scalar_fields=["language"])
    print(f"  ✓ 已创建 Collection: {name}")
    return coll


def ensure_project_collection(coll_name: str) -> Collection:
    if utility.has_collection(coll_name):
        return Collection(name=coll_name)
    fields = _base_fields() + [
        FieldSchema(name="project_name", dtype=DataType.VARCHAR, max_length=256),
    ]
    schema = CollectionSchema(fields=fields, description=f"项目文献库: {coll_name}")
    for func in _build_functions():
        schema.add_function(func)
    coll = Collection(name=coll_name, schema=schema)
    _create_indexes(coll, scalar_fields=["project_name"])
    print(f"  ✓ 动态创建项目 Collection: {coll_name}")
    return coll


def ensure_fieldwork_kb() -> Collection:
    name = "fieldwork_kb"
    if utility.has_collection(name):
        return Collection(name=name)
    fields = _base_fields() + [
        FieldSchema(name="source_type", dtype=DataType.VARCHAR, max_length=32),
        FieldSchema(name="source_path", dtype=DataType.VARCHAR, max_length=1024),
        FieldSchema(name="project_name", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="location", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="research_date", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="researchers", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="notes", dtype=DataType.VARCHAR, max_length=2048),
    ]
    schema = CollectionSchema(fields=fields, description="田野调查知识库")
    for func in _build_functions():
        schema.add_function(func)
    coll = Collection(name=name, schema=schema)
    _create_indexes(coll, scalar_fields=["source_type", "project_name"])
    print(f"  ✓ 已创建 Collection: {name}")
    return coll
