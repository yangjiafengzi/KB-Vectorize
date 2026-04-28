import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
os.environ["PYTHONIOENCODING"] = "utf-8"

from pymilvus import (
    connections, Collection, utility,
    AnnSearchRequest, RRFRanker,
)
from config import MILVUS_HOST, MILVUS_PORT
from scanner import init_db

connections.connect(host=MILVUS_HOST, port=MILVUS_PORT)

print("=" * 60)
print("  Comprehensive Verification")
print("=" * 60)

errors = []

# ========== Part 1: Collection Structure ==========
print("\n[1/5] Collection Structure")

for name in ["academic_library", "fieldwork_kb"]:
    assert utility.has_collection(name), f"{name} does not exist"
    coll = Collection(name)
    fields = {f.name: f for f in coll.schema.fields}

    assert "vector" in fields, f"{name} missing vector field"
    assert "sparse" in fields, f"{name} missing sparse field"
    assert fields["text"].max_length == 65535, f"{name} text.max_length={fields['text'].max_length}, expected 65535"

    indexes = {idx.field_name: idx.params for idx in coll.indexes}
    assert "vector" in indexes, f"{name} missing vector index"
    assert "sparse" in indexes, f"{name} missing sparse index"

    sparse_idx_type = indexes["sparse"].get("index_type", "")
    assert sparse_idx_type == "SPARSE_INVERTED_INDEX", f"{name} sparse index type={sparse_idx_type}"

    coll.load()
    count = coll.num_entities
    print(f"  OK {name}: {count} entities, max_length=65535, sparse={sparse_idx_type}")
    print(f"    Indexed fields: {list(indexes.keys())}")

# ========== Part 2: Data Integrity ==========
print("\n[2/5] Data Integrity")

ac = Collection("academic_library")
coarse = ac.query(expr='granularity == "coarse"', output_fields=["id"], limit=1)
assert len(coarse) > 0, "No coarse chunks"
coarse_id = coarse[0]["id"]
children = ac.query(expr=f'parent_id == {coarse_id}', output_fields=["id", "granularity"], limit=10)
assert len(children) > 0, f"Coarse chunk {coarse_id} has no children"
assert all(c["granularity"] == "fine" for c in children)
print(f"  OK Parent-child: coarse {coarse_id} -> {len(children)} fine chunks")

sample = ac.query(expr='author != ""', output_fields=["author", "year", "title", "language"], limit=3)
for s in sample:
    assert s["author"] != ""
    assert s["year"] > 0
    print(f"  OK Metadata: {s['author']} ({s['year']}) [{s['language']}] - {s['title'][:30]}...")

# ========== Part 3: Scalar Indexes ==========
print("\n[3/5] Scalar Indexes")

ac_indexes = {idx.field_name: idx.params for idx in ac.indexes}
if "language" in ac_indexes:
    print(f"  OK academic_library: language index = {ac_indexes['language'].get('index_type', '?')}")
else:
    errors.append("academic_library missing language scalar index")
    print("  FAIL academic_library: missing language scalar index")

fw = Collection("fieldwork_kb")
fw_indexes = {idx.field_name: idx.params for idx in fw.indexes}
for f in ["source_type", "project_name"]:
    if f in fw_indexes:
        print(f"  OK fieldwork_kb: {f} index = {fw_indexes[f].get('index_type', '?')}")
    else:
        errors.append(f"fieldwork_kb missing {f} scalar index")
        print(f"  FAIL fieldwork_kb: missing {f} scalar index")

# ========== Part 4: Search ==========
print("\n[4/5] Search Verification")

test_queries = [
    ("actor network theory", "en"),
    ("social mechanisms", "en"),
]

print("\n  [4a] Dense Vector Search")
for q, lang in test_queries:
    try:
        results = ac.search(
            data=[q], anns_field="vector",
            param={"metric_type": "IP", "params": {"ef": 128}},
            limit=3, output_fields=["title", "author"]
        )
        if results and results[0]:
            top = results[0][0]
            print(f"    OK \"{q}\" -> top: {top.entity.get('title','')[:40]} (score={top.distance:.4f})")
        else:
            errors.append(f"Dense search no results: {q}")
            print(f"    FAIL \"{q}\" -> no results")
    except Exception as e:
        errors.append(f"Dense search error: {q}: {e}")
        print(f"    FAIL \"{q}\" -> error: {e}")

print("\n  [4b] BM25 Sparse Search")
for q, lang in test_queries:
    try:
        results = ac.search(
            data=[q], anns_field="sparse",
            param={"metric_type": "BM25"},
            limit=3, output_fields=["title", "author"]
        )
        if results and results[0]:
            top = results[0][0]
            print(f"    OK \"{q}\" -> top: {top.entity.get('title','')[:40]} (score={top.distance:.4f})")
        else:
            errors.append(f"BM25 search no results: {q}")
            print(f"    FAIL \"{q}\" -> no results")
    except Exception as e:
        errors.append(f"BM25 search error: {q}: {e}")
        print(f"    FAIL \"{q}\" -> error: {e}")

# Hybrid search (RRF)
print("\n  [4c] Hybrid Search (RRF)")
for q, lang in test_queries:
    try:
        dense_req = AnnSearchRequest(
            data=[q], anns_field="vector",
            param={"metric_type": "IP", "params": {"ef": 128}},
            limit=10
        )
        sparse_req = AnnSearchRequest(
            data=[q], anns_field="sparse",
            param={"metric_type": "BM25"},
            limit=10
        )
        results = ac.hybrid_search(
            reqs=[dense_req, sparse_req],
            rerank=RRFRanker(),
            limit=3, output_fields=["title", "author"]
        )
        if results and results[0]:
            top = results[0][0]
            print(f"    OK \"{q}\" -> top: {top.entity.get('title','')[:40]} (score={top.distance:.4f})")
        else:
            errors.append(f"Hybrid search no results: {q}")
            print(f"    FAIL \"{q}\" -> no results")
    except Exception as e:
        errors.append(f"Hybrid search error: {q}: {e}")
        print(f"    FAIL \"{q}\" -> error: {e}")

# ========== Part 5: SQLite State ==========
print("\n[5/5] SQLite State")
conn = init_db()
total = conn.execute("SELECT COUNT(*) FROM file_state").fetchone()[0]
done = conn.execute("SELECT COUNT(*) FROM file_state WHERE status='done'").fetchone()[0]
processing = conn.execute("SELECT COUNT(*) FROM file_state WHERE status='processing'").fetchone()[0]
ac_files = conn.execute("SELECT COUNT(*) FROM file_state WHERE collection_name='academic_library'").fetchone()[0]
fw_files = conn.execute("SELECT COUNT(*) FROM file_state WHERE collection_name='fieldwork_kb'").fetchone()[0]
print(f"  Total files: {total}, done: {done}, processing: {processing}")
print(f"  academic_library: {ac_files} files, fieldwork_kb: {fw_files} files")
assert processing == 0, f"{processing} files stuck in processing state"
print(f"  OK All files in normal state")
conn.close()

# ========== Summary ==========
print("\n" + "=" * 60)
if errors:
    print(f"  Verification done! {len(errors)} issue(s) found:")
    for e in errors:
        print(f"    - {e}")
else:
    print("  All checks passed!")
