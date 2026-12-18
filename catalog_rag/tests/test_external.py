"""Offline checks. Never touch the deployed catalog or the providers."""
import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from catalog_rag import education, external
from catalog_rag.fixture import demo_items
from catalog_rag.knowledge_db import migrate
from catalog_rag.programs import connection
from catalog_rag.storage import save


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    path = tmp_path / "test.sqlite"
    monkeypatch.setenv("CAREER_CATALOG_DB", str(path))
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.delenv("CAREER_CATALOG_MODEL", raising=False)
    save(path, demo_items())
    with connection() as (db, pg):
        migrate(db)
    return SimpleNamespace(title="Data Analyst", hard="SQL", soft="")


def test_course_snapshot(catalog, monkeypatch):
    snapshot = json.loads(external.SNAPSHOT.read_text(encoding="utf8"))
    snapshot["checked"] = date.today().isoformat()
    assert len({row["uni"] for row in snapshot["courses"]}) == 10
    assert len(list(external.course_rows(snapshot))) == 73
    monkeypatch.setattr(external, "UNIVERSITIES", {"msu": ("МГУ", "SQL OTHER")})
    payload = external.courses(lambda url: "<title>SQL - Открытое образование</title>" +
        ("Войти и записаться" if "/SQL/" in url else "Запись на курс завершена"))
    for _ in range(2):
        with connection() as conn:
            assert external.publish(*conn, "openedu", payload) == 2
    with pytest.raises(ValueError), connection() as conn:
        external.publish(*conn, "openedu", dict(payload, courses=[]))
    assert len(external.directory(catalog)["courses"]) == 2
    search = education.Resources("openedu")
    assert [c.url for c in search.search(external.skills("SQL"), 4)] == ["https://openedu.ru/course/msu/SQL/"]
    payload["checked"] = (date.today()-timedelta(days=31)).isoformat()
    with connection() as conn:
        external.publish(*conn, "openedu", payload)
    assert not search.search(external.skills("SQL"), 4)
    assert all(c["status"] == "unknown" for c in external.directory(catalog)["courses"])


def test_jobs(catalog):
    v = {"id":"x", "vac_url":"https://trudvsem.ru/vacancy/card/a/x", "job-name":"Аналитик данных",
         "region":{"name":"Москва"}, "requirement":{"experience":0}, "contact_list":["private"],
         "date_modify":date.today().isoformat()}

    def fetch(url):
        return json.dumps({"status":200, "results":{"vacancies":[{"vacancy":v}]}})

    jobs = external.vacancies(fetch)
    assert len(jobs) == 1 and "private" not in str(jobs)
    with connection() as conn:
        external.publish(*conn, "trudvsem", jobs)
    result = external.directory(catalog)
    assert result["standard"] == "06.042" and len(result["jobs"]) == 1
    assert not external.directory(SimpleNamespace(title="Java", hard="SQL", soft=""))["jobs"]
    with connection() as (db, pg):
        db.execute("UPDATE edu_resources SET fetched_at='2000-01-01' WHERE source='trudvsem'")
    assert not external.directory(catalog)["jobs"]
    v["vac_url"] = "https://example.com/x"
    with pytest.raises(ValueError):
        external.vacancies(fetch)
