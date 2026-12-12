"""Run from the project root. Only the HTTP response of GigaChat is synthetic."""
import asyncio
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import zipfile


def measure():
    import httpx
    from backend.gigachat import GigaChat
    from backend.smoke_test import TestClient, create_app, proposal
    from catalog_rag.fixture import demo_items
    from catalog_rag.search import Catalog

    class Counted(Catalog):
        calls = 0

        def search_catalog(self, *args):
            self.calls += 1
            return super().search_catalog(*args)

    if os.getenv("PIVOT_CATALOG"):
        from catalog_rag.storage import load
        items = load(Path(os.environ["PIVOT_CATALOG"]))

        def find(title):
            return next(item for item in items if item.title == title)

        analyst = find("Стажер Analytics (SQL, VBA)")
        sql = find("Использование функции DATETRUNC() в SQL")
        developer = find("Стажер Python")
        lesson = find("Python для анализа рынка ценных бумаг")
    else:
        items = demo_items()
        analyst, developer, sql, lesson = items
    catalog = Counted(items)
    turns = [
        "Люблю SQL и Android", "Умею Python и Kotlin", "Разрабатывал приложение Android",
        "Хочу работать с данными", "Какие направления подходят по SQL и Kotlin?",
        "Сравни SQL и Kotlin", "Расскажи подробнее про SQL и Kotlin",
        "Предложи роли SQL Python Kotlin Android",
    ]
    turns += [turns[-1]] * 4
    contexts, sizes = [], []

    def respond(request):
        messages = json.loads(request.content)["messages"]
        sizes.append(sum(len(m["content"]) for m in messages))
        data, _ = json.JSONDecoder().raw_decode(messages[1]["content"])
        reply = {"allow": True}
        if "history" in data:
            contexts.append(data)
            reply = {"status": "clarify", "message": f"Что интересно в задаче {len(contexts)}?",
                     "hypotheses": []}
            if len(contexts) == len(turns):
                reply = dict(status="ready", message="", hypotheses=[
                    proposal(analyst.id, sql.id), proposal(developer.id, lesson.id)])
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    provider = GigaChat()
    asyncio.run(provider.close())
    provider.token, provider.expires = "fixture", 4102444800
    provider.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with TestClient(create_app(model=provider, catalog=catalog)) as client:
        sid = None
        for text in turns:
            result = client.post("/api/v1/chat", json={"message": text, "session_id": sid}).json()
            sid = result["session_id"]
            assert result["status"] in ("clarify", "ready"), result
    asyncio.run(provider.close())
    pairs = [(h["role"]["id"], h["steps"][0]["item"]["id"]) for h in result["hypotheses"]]
    assert pairs == [(analyst.id, sql.id), (developer.id, lesson.id)]
    assert len(contexts) == len(turns)
    for role, step in pairs:
        assert role in {r["id"] for r in contexts[-1]["roles"]}
        assert step in {s["id"] for s in contexts[-1]["materials"]}
    facts = json.dumps([contexts[-1]["profile"], contexts[-1]["history"]], ensure_ascii=False)
    assert all(x in facts for x in ["SQL", "Android", "Python", "Kotlin", "приложение", "работать с данными"])
    print(dict(records=len(items), turns=len(turns), searches=catalog.calls, requests=len(sizes),
               total_chars=sum(sizes), final_decision_chars=sizes[-2], verified_pairs=len(pairs)))
    if Path("dialogs.sqlite3").exists():
        from contextlib import closing
        with closing(sqlite3.connect("dialogs.sqlite3")) as db:
            print("users, assistants, hits, misses, first map:", db.execute(
                "SELECT user_messages, assistant_messages, cache_hits, cache_misses, "
                "first_map_at IS NOT NULL FROM dialogs").fetchall())


if __name__ == "__main__":
    if "--measure" in sys.argv:
        sys.path.insert(0, os.environ["PIVOT_ROOT"])
        measure()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline"
            archive = subprocess.check_output(["git", "archive", "--format=zip", "03d606b",
                                               "backend", "catalog_rag", "API-CONTRACT.json"])
            with zipfile.ZipFile(io.BytesIO(archive)) as source:
                source.extractall(baseline)
            for root in (baseline, Path.cwd()):
                print(root.name, flush=True)
                env = {k: v for k, v in os.environ.items() if not k.startswith(("CAREER_", "GIGACHAT_"))}
                env.update(PIVOT_ROOT=str(root), CAREER_ANALYTICS_DB="dialogs.sqlite3",
                           CAREER_METRICS_DB=":memory:", GIGACHAT_CA_BUNDLE="", GIGACHAT_CREDENTIALS="")
                if "--local" in sys.argv:
                    env["PIVOT_CATALOG"] = str(Path("catalog_rag/.local/catalog.sqlite3").resolve(strict=True))
                else:
                    env.pop("PIVOT_CATALOG", None)
                subprocess.run([sys.executable, str(Path(__file__).resolve()), "--measure"],
                               cwd=tmp, env=env, check=True)
