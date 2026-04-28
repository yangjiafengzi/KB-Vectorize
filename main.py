import sys
import os

# 设置标准输出编码
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# 设置环境变量
os.environ["PYTHONIOENCODING"] = "utf-8"

from models import connect, ensure_academic_library, ensure_fieldwork_kb
from scanner import init_db
from importer import run_import


def main():
    print("=" * 50)
    print("  知识库向量化系统 - 一键导入")
    print("=" * 50 + "\n")

    print("[1/3] 连接 Milvus...")
    try:
        connect()
        print("  ✓ 已连接 Milvus\n")
    except Exception as e:
        print(f"  ✗ 连接失败: {e}")
        print("  请确认 Milvus Docker 已启动")
        input("\n按回车退出...")
        sys.exit(1)

    print("[2/3] 初始化 Collection...")
    try:
        ensure_academic_library()
        ensure_fieldwork_kb()
        print()
    except Exception as e:
        print(f"  ✗ 初始化失败: {e}")
        input("\n按回车退出...")
        sys.exit(1)

    print("[3/3] 扫描并导入文件...\n")
    db_conn = init_db()
    try:
        run_import(db_conn)
    finally:
        db_conn.close()

    print("\n全部完成！")
    input("按回车退出...")


if __name__ == "__main__":
    main()
