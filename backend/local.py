"""Start the local SQLite backend after verifying its catalog."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import uvicorn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--container", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.container:
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "backend/tests", "catalog_rag/tests/test_backend.py"],
            check=True,
        )
    if args.env_file:
        from dotenv import load_dotenv

        load_dotenv(args.env_file.resolve(strict=True), interpolate=False, encoding="utf-8-sig")

    db = args.db or Path(os.environ.get("CAREER_CATALOG_DB", "catalog_rag/.local/catalog.sqlite3"))
    os.environ.update(
        CAREER_CATALOG_DB=str(db.resolve(strict=True)),
        CAREER_CATALOG_MODULE="catalog_rag",
        CAREER_CATALOG_STORAGE="sqlite",
        CAREER_EMBEDDINGS_PROVIDER="local",
        CAREER_CATALOG_MODEL="",
    )
    from catalog_rag import search_catalog

    # Initialize the same in-process catalog used by FastAPI before binding the port.
    search_catalog("SQL", ["role"], 1)
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0" if args.container else "127.0.0.1",
        port=8000 if args.container else args.port,
    )


if __name__ == "__main__":
    main()
