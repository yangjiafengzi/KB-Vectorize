import time
from pathlib import Path

from pymilvus import Collection, utility

from chunker import chunk_document
from config import ROOT, detect_language
from models import ensure_academic_library, ensure_fieldwork_kb, ensure_project_collection
from scanner import (
    classify_file,
    compute_hash,
    get_field_project_dir,
    get_file_state,
    get_project_meta_hash,
    mark_done,
    mark_processing,
    parse_project_info,
    save_project_meta_hash,
    scan_all_files,
    get_all_done_file_states,
    mark_deleted,
    get_deleted_records,
    purge_deleted_records,
)


def _read_file_safe(fp: Path) -> str:
    for enc in ("utf-8", "utf-8-sig", "utf-16", "gbk", "gb18030", "latin-1"):
        try:
            return fp.read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return fp.read_bytes().decode("utf-8", errors="replace")


_collection_cache: dict[str, Collection] = {}


def _get_collection(coll_name: str) -> Collection:
    if coll_name not in _collection_cache:
        coll = Collection(name=coll_name)
        coll.load()
        _collection_cache[coll_name] = coll
    return _collection_cache[coll_name]


def _delete_old_vectors(coll_name: str, source_file: str):
    if not utility.has_collection(coll_name):
        return
    coll = _get_collection(coll_name)
    escaped = source_file.replace("'", "\\'")
    coll.delete(f"source_file == '{escaped}'")


_EMBEDDING_MAX_BATCH = 30


def _batch_insert(coll: Collection, rows: list[dict]) -> list[int]:
    all_ids = []
    for i in range(0, len(rows), _EMBEDDING_MAX_BATCH):
        batch = rows[i:i + _EMBEDDING_MAX_BATCH]
        result = coll.insert(batch)
        all_ids.extend(result.primary_keys)
    return all_ids


def _insert_coarse_then_fine(coll: Collection, coarse_chunks: list[str],
                             fine_chunks: list[str], parent_indices: list[int],
                             base_fields: dict) -> int:
    now = int(time.time())
    source_file = base_fields["source_file"]
    extra_keys = base_fields.get("extra_keys", {})

    coarse_rows = []
    for i, chunk in enumerate(coarse_chunks):
        row = {
            "text": chunk,
            "source_file": source_file,
            "chunk_index": i,
            "granularity": "coarse",
            "parent_id": 0,
            "created_at": now,
        }
        row.update(extra_keys)
        coarse_rows.append(row)

    coarse_ids = _batch_insert(coll, coarse_rows)
    print(f"    粗块已插入: {len(coarse_ids)} 条")

    if not fine_chunks:
        return len(coarse_ids)

    fine_parent_ids = [int(coarse_ids[pi]) for pi in parent_indices]
    fine_rows = []
    for i, chunk in enumerate(fine_chunks):
        row = {
            "text": chunk,
            "source_file": source_file,
            "chunk_index": i,
            "granularity": "fine",
            "parent_id": fine_parent_ids[i],
            "created_at": now,
        }
        row.update(extra_keys)
        fine_rows.append(row)

    fine_ids = _batch_insert(coll, fine_rows)
    print(f"    细块已插入: {len(fine_ids)} 条")

    return len(coarse_ids) + len(fine_ids)


def process_academic(fp: Path, text: str, info: dict) -> int:
    ensure_academic_library()
    coll = _get_collection("academic_library")
    coarse, fine, parent_idx = chunk_document(text)
    if not coarse:
        return 0

    lang = detect_language(fp.name)
    author = info.get("author", "")
    year = info.get("year", 0)
    title = info.get("title", "")
    print(f"    切片完成: {len(coarse)} 粗块 + {len(fine)} 细块 = {len(coarse)+len(fine)} (语言: {lang})")

    base = {
        "source_file": fp.relative_to(ROOT).as_posix(),
        "extra_keys": {
            "language": lang,
            "author": author,
            "year": year,
            "title": title,
        },
    }
    return _insert_coarse_then_fine(coll, coarse, fine, parent_idx, base)


def process_project(fp: Path, text: str, info: dict) -> int:
    coll_name = info["collection"]
    proj_name = info["project_name"]
    ensure_project_collection(coll_name)
    coll = _get_collection(coll_name)
    coarse, fine, parent_idx = chunk_document(text)
    if not coarse:
        return 0

    print(f"    切片完成: {len(coarse)} 粗块 + {len(fine)} 细块 = {len(coarse)+len(fine)}")

    base = {
        "source_file": fp.relative_to(ROOT).as_posix(),
        "extra_keys": {
            "project_name": proj_name,
        },
    }
    return _insert_coarse_then_fine(coll, coarse, fine, parent_idx, base)


def process_fieldwork(fp: Path, text: str, info: dict) -> int:
    ensure_fieldwork_kb()
    coll = _get_collection("fieldwork_kb")
    proj_dir = get_field_project_dir(fp)
    meta = parse_project_info(proj_dir) if proj_dir else {
        "location": "", "research_date": "", "researchers": "", "notes": ""
    }
    source_type = info["source_type"]
    project_name = info["project_name"]
    source_path = str(fp.parent)

    coarse, fine, parent_idx = chunk_document(text)
    if not coarse:
        return 0

    print(f"    切片完成: {len(coarse)} 粗块 + {len(fine)} 细块 = {len(coarse)+len(fine)} (类型: {source_type})")

    base = {
        "source_file": fp.relative_to(ROOT).as_posix(),
        "extra_keys": {
            "source_type": source_type,
            "source_path": source_path,
            "project_name": project_name,
            "location": meta["location"],
            "research_date": meta["research_date"],
            "researchers": meta["researchers"],
            "notes": meta["notes"],
        },
    }
    return _insert_coarse_then_fine(coll, coarse, fine, parent_idx, base)


def _check_and_update_fieldwork_meta(db_conn, proj_dir_map: dict[str, Path]):
    FIELDWORK_META_KEYS = ["location", "research_date", "researchers", "notes"]
    coll = _get_collection("fieldwork_kb")
    updated = 0
    for project_name, proj_dir in proj_dir_map.items():
        info_file = proj_dir / "_项目信息.md"
        if not info_file.exists():
            continue
        current_hash = compute_hash(str(info_file))
        saved_hash = get_project_meta_hash(db_conn, str(proj_dir))
        if saved_hash == current_hash:
            continue
        meta = parse_project_info(proj_dir)
        expr = f"project_name == '{project_name}'"
        results = coll.query(expr=expr, output_fields=["id"], limit=16384)
        if not results:
            save_project_meta_hash(db_conn, str(proj_dir), current_hash)
            continue
        id_list = [r["id"] for r in results]
        for start in range(0, len(id_list), 30):
            batch_ids = id_list[start:start + 30]
            updated_rows = [{"id": mid, **{k: meta[k] for k in FIELDWORK_META_KEYS}} for mid in batch_ids]
            coll.upsert(updated_rows, partial_update=True)
        save_project_meta_hash(db_conn, str(proj_dir), current_hash)
        updated += 1
        print(f"  ✓ 元数据已更新: {project_name} ({len(id_list)} 条)")
    return updated


def _cleanup_empty_project_collections(db_conn):
    active_colls = set()
    rows = db_conn.execute(
        "SELECT DISTINCT collection_name FROM file_state WHERE status = 'done'"
    ).fetchall()
    for r in rows:
        active_colls.add(r[0])

    dropped = 0
    for name in utility.list_collections():
        if not name.startswith("proj_"):
            continue
        if name in active_colls:
            continue
        if name in _collection_cache:
            _collection_cache.pop(name)
        utility.drop_collection(name)
        print(f"  ✓ 已清理空 Collection: {name}")
        dropped += 1
    return dropped


def run_import(db_conn):
    files = scan_all_files()
    print(f"扫描到 {len(files)} 个 .md 文件\n")

    fieldwork_proj_dirs: dict[str, Path] = {}

    disk_paths = {str(fp) for fp in files}
    all_states = get_all_done_file_states(db_conn)
    deleted_paths = [s["path"] for s in all_states if s["path"] not in disk_paths]

    if deleted_paths:
        print(f"检测到 {len(deleted_paths)} 个已删除文件，清理中...")
        for dp in deleted_paths:
            state = next(s for s in all_states if s["path"] == dp)
            coll_name = state["collection"]
            try:
                coll = _get_collection(coll_name)
                rel_path = dp.replace(str(ROOT) + "\\", "").replace("\\", "/")
                escaped_rel = rel_path.replace("'", "\\'")
                coll.delete(f"source_file == '{escaped_rel}'")
                print(f"  ✓ 已清理 Milvus 数据: {dp[-60:]}")
            except Exception as e:
                print(f"  ✗ 清理失败 ({dp[-60:]}): {e}")
        purge_deleted_records(db_conn, deleted_paths)
        print()

    stats = {"new": 0, "modified": 0, "recovered": 0, "skipped": 0, "empty": 0,
             "error": 0, "deleted": len(deleted_paths)}

    for i, fp in enumerate(files):
        info = classify_file(fp)
        if info is None:
            continue

        if info["kb_type"] == "fieldwork":
            proj_dir = get_field_project_dir(fp)
            if proj_dir and info["project_name"] not in fieldwork_proj_dirs:
                fieldwork_proj_dirs[info["project_name"]] = proj_dir

        file_hash = compute_hash(str(fp))
        rel = fp.relative_to(ROOT)
        print(f"[{i+1}/{len(files)}] {rel}")

        state = get_file_state(db_conn, str(fp))

        if state and state["status"] == "done" and state["hash"] == file_hash:
            print("    未变化，跳过")
            stats["skipped"] += 1
            continue

        if state and state["status"] == "processing":
            print("    上次中断，重新处理")
            stats["recovered"] += 1
        elif state and state["hash"] != file_hash:
            print("    文件已修改，重新处理")
            stats["modified"] += 1
        else:
            print("    新文件，开始处理")
            stats["new"] += 1

        mark_processing(db_conn, str(fp), file_hash, info["collection"])
        _delete_old_vectors(info["collection"], fp.relative_to(ROOT).as_posix())

        try:
            text = _read_file_safe(fp)
            if not text.strip():
                print("    文件为空，记录状态并跳过")
                mark_done(db_conn, str(fp), file_hash, info["collection"], 0)
                stats["empty"] += 1
                continue

            if info["kb_type"] == "academic":
                count = process_academic(fp, text, info)
            elif info["kb_type"] == "project":
                count = process_project(fp, text, info)
            elif info["kb_type"] == "fieldwork":
                count = process_fieldwork(fp, text, info)
            else:
                count = 0

            mark_done(db_conn, str(fp), file_hash, info["collection"], count)
            print(f"    ✓ 处理完成 ({count} 条)\n")
        except Exception as e:
            print(f"    ✗ 处理失败: {e}\n")
            stats["error"] += 1

    if fieldwork_proj_dirs:
        print("检查田野调查项目元数据变更...")
        meta_updated = _check_and_update_fieldwork_meta(db_conn, fieldwork_proj_dirs)
        if meta_updated == 0:
            print("  所有项目元数据均未变化")

    _cleanup_empty_project_collections(db_conn)

    print("=" * 50)
    print("正在 flush 所有 Collection...")
    for name, coll in _collection_cache.items():
        coll.flush()
        print(f"  ✓ {name} 已 flush")
    print(f"导入完成: 新增 {stats['new']}, 修改 {stats['modified']}, "
          f"中断恢复 {stats['recovered']}, 跳过 {stats['skipped']}, "
          f"空文件 {stats['empty']}, 失败 {stats['error']}, "
          f"已删除 {stats['deleted']}")
