import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathlib import Path
from config import LIB_PATH, PROJ_ROOT, FIELD_ROOT

print("=== Data Scan ===")
if LIB_PATH.exists():
    files = [f for f in LIB_PATH.rglob("*.md") if not f.name.startswith("_")]
    print(f"zotero文献库/library: {len(files)} md files")
else:
    print("zotero文献库/library: NOT FOUND")

if PROJ_ROOT.exists():
    for d in sorted(PROJ_ROOT.iterdir()):
        if d.is_dir():
            files = [f for f in d.glob("*.md") if not f.name.startswith("_")]
            if files:
                print(f"  项目文献/{d.name}: {len(files)} md files")

if FIELD_ROOT.exists():
    for d in sorted(FIELD_ROOT.iterdir()):
        if d.is_dir():
            notes_dir = d / "笔记"
            supp_dir = d / "其他材料"
            notes = [f for f in notes_dir.glob("*.md") if not f.name.startswith("_")] if notes_dir.exists() else []
            supps = [f for f in supp_dir.glob("*.md") if not f.name.startswith("_")] if supp_dir.exists() else []
            print(f"  田野调查笔记/{d.name}: {len(notes)} notes + {len(supps)} supplements")
