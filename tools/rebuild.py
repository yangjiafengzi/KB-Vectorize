import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import time

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
os.environ["PYTHONIOENCODING"] = "utf-8"

from pymilvus import connections, utility, Collection
from config import MILVUS_HOST, MILVUS_PORT
from scanner import init_db
from models import ensure_academic_library, ensure_fieldwork_kb
from importer import run_import

print("=" * 60)
print("  Schema Rebuild + Full Re-import")
print("=" * 60)

connections.connect(host=MILVUS_HOST, port=MILVUS_PORT)
print("  Connected to Milvus")

existing = utility.list_collections()
print(f"\nCurrent Collections: {existing}")

targets = [c for c in existing if c == "academic_library" or c == "fieldwork_kb" or c.startswith("proj_")]
if targets:
    print(f"Will drop: {targets}")
    for name in targets:
        utility.drop_collection(name)
        print(f"  Dropped: {name}")
else:
    print("No collections to drop")

print("\nClearing import_state...")
db_conn = init_db()
db_conn.execute("DELETE FROM file_state")
db_conn.commit()
count = db_conn.execute("SELECT COUNT(*) FROM file_state").fetchone()[0]
print(f"  SQLite cleared ({count} records remain)")

print("\nRebuilding Collection Schemas...")
ensure_academic_library()
ensure_fieldwork_kb()
print("  Schemas rebuilt\n")

print("=" * 60)
print("  Starting Full Import")
print("=" * 60)
print()

run_import(db_conn)
db_conn.close()

print("\nAll done!")
