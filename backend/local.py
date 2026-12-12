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
    parser.add_argument("--with-ui", action="store_true", help="Serve the built student app on the same port")
    args = parser.parse_args()
    if not args.container:
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "backend/tests", "catalog_rag/tests/test_backend.py"],
            check=True, env={**os.environ, "CAREER_ANALYTICS_DB": ":memory:", "CAREER_METRICS_DB": ":memory:"},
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
    from catalog_rag.storage import load
    from backend.main import app

    items = load(db)
    role = next((item.id for item in items if item.type == "role"), None)
    material = next((item.id for item in items if item.type != "role"), None)
    if not role or not material:
        raise SystemExit("SQLite catalog needs a role and a learning item")
    app.state.probe_ids = (role, material)
    if args.with_ui and not args.container:
        from fastapi.staticfiles import StaticFiles
        dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    uvicorn.run(
        app,
        access_log=False,
        host="0.0.0.0" if args.container else "127.0.0.1",
        port=8000 if args.container else args.port,
    )


if __name__ == "__main__":
    main()
