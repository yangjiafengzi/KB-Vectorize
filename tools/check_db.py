import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3
from config import DB_PATH

conn = sqlite3.connect(str(DB_PATH))
rows = conn.execute('SELECT COUNT(*) FROM file_state').fetchone()
print(f'Total records: {rows[0]}')
rows2 = conn.execute("SELECT COUNT(*) FROM file_state WHERE status != 'done'").fetchone()
print(f'Non-done records: {rows2[0]}')
conn.close()
