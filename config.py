import os
import re
from pathlib import Path

DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")

MILVUS_HOST = os.environ.get("MILVUS_HOST", "localhost")
MILVUS_PORT = os.environ.get("MILVUS_PORT", "19530")

ROOT = Path(os.environ.get("KB_ROOT", str(Path.home() / "knowledge_base")))
LIB_PATH = ROOT / os.environ.get("KB_LIB_DIR", "zotero文献库/library")
PROJ_ROOT = ROOT / os.environ.get("KB_PROJ_DIR", "项目文献")
FIELD_ROOT = ROOT / os.environ.get("KB_FIELD_DIR", "田野调查笔记")
DB_PATH = Path(os.environ.get("KB_DB_PATH", str(Path(__file__).parent / "import_state.db")))

COARSE_SIZE = int(os.environ.get("KB_COARSE_SIZE", "8192"))
COARSE_OVERLAP = int(os.environ.get("KB_COARSE_OVERLAP", "1024"))
FINE_SIZE = int(os.environ.get("KB_FINE_SIZE", "1024"))
FINE_OVERLAP = int(os.environ.get("KB_FINE_OVERLAP", "256"))

SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", " "]

HNSW_INDEX = {
    "index_type": "HNSW",
    "metric_type": "IP",
    "params": {"M": 16, "efConstruction": 256},
}

SPARSE_INDEX = {
    "index_type": "SPARSE_INVERTED_INDEX",
    "metric_type": "BM25",
}


def detect_language(filename: str) -> str:
    zh_count = len(re.findall(r'[\u4e00-\u9fff]', filename))
    en_count = len(re.findall(r'[a-zA-Z]', filename))
    return "zh" if zh_count >= en_count else "en"


_ACADEMIC_FILENAME_RE = re.compile(
    r'^(?P<author>.+?)\s*[-–—]\s*(?P<year>\d{4})\s*[-–—]\s*(?P<title>.+?)(?:\.md)?$',
    re.IGNORECASE,
)


def parse_academic_filename(filename: str) -> dict:
    m = _ACADEMIC_FILENAME_RE.match(filename.strip())
    if m:
        return {
            "author": m.group("author").strip(),
            "year": int(m.group("year")),
            "title": m.group("title").strip(),
        }
    return {"author": "", "year": 0, "title": filename.rsplit(".md", 1)[0].strip()}
