import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
os.environ["PYTHONIOENCODING"] = "utf-8"

from models import connect, ensure_academic_library, ensure_fieldwork_kb
from scanner import init_db
from importer import run_import

print("=" * 50)
print("  Knowledge Base Vectorization - Import")
print("=" * 50)

print("\n[1/3] Connecting to Milvus...")
connect()
print("  Connected\n")

print("[2/3] Initializing Collections...")
ensure_academic_library()
ensure_fieldwork_kb()
print()

print("[3/3] Scanning and importing files...\n")
db_conn = init_db()
try:
    run_import(db_conn)
finally:
    db_conn.close()

print("\n=== All done ===")
