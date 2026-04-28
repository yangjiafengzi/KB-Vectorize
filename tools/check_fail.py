import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3
from pathlib import Path
from config import DB_PATH, ROOT

conn = sqlite3.connect(str(DB_PATH))
rows = conn.execute("SELECT file_path, status, collection_name FROM file_state").fetchall()
failed = [r for r in rows if r[1] == "processing"]
if failed:
    print("Failed/Interrupted files:")
    for f in failed:
        fp = Path(f[0])
        print(f"  {fp.relative_to(ROOT)}")
        print(f"  Collection: {f[2]}")
else:
    print("No failed/interrupted files found.")

done = len([r for r in rows if r[1] == "done"])
proc = len([r for r in rows if r[1] == "processing"])
print(f"\nTotal: done={done}, failed(processing)={proc}")
conn.close()
