import hashlib
import re
import sqlite3
from pathlib import Path

from pypinyin import lazy_pinyin

from config import LIB_PATH, PROJ_ROOT, FIELD_ROOT, DB_PATH, parse_academic_filename


def compute_hash(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def to_pinyin(text: str) -> str:
    return "".join(lazy_pinyin(text))


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS file_state (
            file_path TEXT PRIMARY KEY,
            file_hash TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'done',
            last_processed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            collection_name TEXT NOT NULL,
            chunk_count INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS project_meta_state (
            project_dir TEXT PRIMARY KEY,
            meta_hash TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def get_file_state(conn: sqlite3.Connection, file_path: str) -> dict | None:
    row = conn.execute(
        "SELECT file_hash, status FROM file_state WHERE file_path = ?",
        (file_path,),
    ).fetchone()
    if row is None:
        return None
    return {"hash": row[0], "status": row[1]}


def mark_processing(conn: sqlite3.Connection, file_path: str, file_hash: str,
                    collection_name: str):
    conn.execute(
        """INSERT OR REPLACE INTO file_state
           (file_path, file_hash, status, last_processed, collection_name, chunk_count)
           VALUES (?, ?, 'processing', datetime('now'), ?, 0)""",
        (file_path, file_hash, collection_name),
    )
    conn.commit()


def mark_done(conn: sqlite3.Connection, file_path: str, file_hash: str,
              collection_name: str, chunk_count: int):
    conn.execute(
        """UPDATE file_state
           SET status='done', file_hash=?, last_processed=datetime('now'), chunk_count=?
           WHERE file_path=?""",
        (file_hash, chunk_count, file_path),
    )
    conn.commit()


def mark_deleted(conn: sqlite3.Connection, file_path: str):
    conn.execute(
        "UPDATE file_state SET status='deleted' WHERE file_path=?",
        (file_path,),
    )
    conn.commit()


def get_deleted_records(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT file_path, collection_name, chunk_count FROM file_state WHERE status='deleted'"
    ).fetchall()
    return [{"path": r[0], "collection": r[1], "chunks": r[2]} for r in rows]


def purge_deleted_records(conn: sqlite3.Connection, file_paths: list[str]):
    for fp in file_paths:
        conn.execute("DELETE FROM file_state WHERE file_path=?", (fp,))
    conn.commit()


def get_all_done_file_states(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT file_path, file_hash, status, collection_name FROM file_state"
    ).fetchall()
    return [{"path": r[0], "hash": r[1], "status": r[2], "collection": r[3]} for r in rows]


def get_project_meta_hash(conn: sqlite3.Connection, project_dir: str) -> str | None:
    row = conn.execute(
        "SELECT meta_hash FROM project_meta_state WHERE project_dir = ?",
        (project_dir,),
    ).fetchone()
    return row[0] if row else None


def save_project_meta_hash(conn: sqlite3.Connection, project_dir: str, meta_hash: str):
    conn.execute(
        """INSERT OR REPLACE INTO project_meta_state (project_dir, meta_hash)
           VALUES (?, ?)""",
        (project_dir, meta_hash),
    )
    conn.commit()


def classify_file(fp: Path) -> dict | None:
    if fp.suffix.lower() != ".md":
        return None

    if fp.parent == LIB_PATH or LIB_PATH in fp.parents:
        if fp.name.startswith("_"):
            return None
        meta = parse_academic_filename(fp.name)
        return {
            "kb_type": "academic",
            "collection": "academic_library",
            "author": meta["author"],
            "year": meta["year"],
            "title": meta["title"],
        }

    if PROJ_ROOT in fp.parents and fp.parent != PROJ_ROOT:
        rel = fp.relative_to(PROJ_ROOT)
        proj_name = rel.parts[0]
        return {
            "kb_type": "project",
            "collection": "proj_" + to_pinyin(proj_name),
            "project_name": proj_name,
        }

    if FIELD_ROOT in fp.parents and fp.parent != FIELD_ROOT:
        rel = fp.relative_to(FIELD_ROOT)
        parts = rel.parts
        if len(parts) < 2:
            return None
        proj_part = parts[0]
        source_type = None
        if "笔记" in parts:
            source_type = "note"
        elif "其他材料" in parts:
            source_type = "supplement"
        if source_type is None:
            return None
        return {
            "kb_type": "fieldwork",
            "collection": "fieldwork_kb",
            "source_type": source_type,
            "project_name": proj_part,
        }

    return None


def parse_project_info(project_dir: Path) -> dict:
    info_file = project_dir / "_项目信息.md"
    result = {"location": "", "research_date": "", "researchers": "", "notes": ""}
    if not info_file.exists():
        return result
    text = None
    for enc in ("utf-8", "utf-8-sig", "utf-16", "gbk", "gb18030", "latin-1"):
        try:
            text = info_file.read_text(encoding=enc)
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    if text is None:
        text = info_file.read_bytes().decode("utf-8", errors="replace")
    text = text.lstrip("\ufeff")
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("- 调研地点：") or line.startswith("- 调研地点:"):
            result["location"] = line.split("：", 1)[-1].split(":", 1)[-1].strip()
        elif line.startswith("- 调研时间：") or line.startswith("- 调研时间:"):
            result["research_date"] = line.split("：", 1)[-1].split(":", 1)[-1].strip()
        elif line.startswith("- 调研人员：") or line.startswith("- 调研人员:"):
            result["researchers"] = line.split("：", 1)[-1].split(":", 1)[-1].strip()
    notes_match = re.search(r'## 备注\s*\n(.+)', text, re.DOTALL)
    if notes_match:
        result["notes"] = notes_match.group(1).strip()[:2048]
    return result


def scan_all_files() -> list[Path]:
    files = []
    for scan_dir in [LIB_PATH, PROJ_ROOT, FIELD_ROOT]:
        if scan_dir.exists():
            for f in scan_dir.rglob("*.md"):
                files.append(f)
    return files


def get_field_project_dir(fp: Path) -> Path | None:
    if FIELD_ROOT in fp.parents:
        rel = fp.relative_to(FIELD_ROOT)
        if rel.parts:
            return FIELD_ROOT / rel.parts[0]
    return None
