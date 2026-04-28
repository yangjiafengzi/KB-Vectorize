import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3
from config import DB_PATH

db = sqlite3.connect(str(DB_PATH))
rows = db.execute('SELECT file_path, status FROM file_state').fetchall()

print("=== SQLite vs Disk ===")
for path, status in rows:
    exists = "EXISTS" if os.path.exists(path) else "DELETED"
    short = path[-70:]
    print(f"  [{status:12s}] {exists:>8s}  {short}")

print(f"\nTotal in SQLite: {len(rows)}")
db.close()
