"""Public registers, separate test database, no network."""
from types import SimpleNamespace

import pytest
from catalog_rag import occupations, universities as uni
from catalog_rag.fixture import demo_items
from catalog_rag.knowledge_db import migrate
from catalog_rag.programs import connection
from catalog_rag.storage import save, load


@pytest.fixture
def local(monkeypatch, tmp_path):
    path = tmp_path / "review.db"
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_CATALOG_DB", str(path))
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    save(path, demo_items())
    with connection() as (db, _):
        migrate(db)
    return path


def test_register():
    raw = b'''<html><table>
    <tr><td itemprop="eduCode" rowspan="2">09.03.01</td>
    <td itemprop="eduName" rowspan="2">IT</td>
    <td itemprop="eduLevel" rowspan="2">BA</td>
    <td itemprop="eduProf">SQL</td>
    <td><a itemprop="educationPlan" href="/first.pdf">plan</a></td></tr>
    <tr><td itemprop="eduProf">AI</td>
    <td itemprop="educationPlan"><a href="/two.pdf">plan</a></td></tr>
    <tr><td itemprop="eduProf">unrelated</td><td itemprop="educationPlan">
    <a href="/three.pdf">bad</a></td></tr></table></html>'''
    rows = uni.collect("hse", raw)
    assert [r[5] for r in rows] == ["SQL", "AI"]
    assert rows[0][10] == ["https://www.hse.ru/first.pdf"]
    with pytest.raises(ValueError):
        uni.collect("hse", raw[:-20])
    for url in ["https://hse.ru.example.org", "//evil.example", "javascript:alert(1)", "http://hse.ru"]:
        assert not uni.safe_link("hse", url)


def test_catalog(local):
    role = SimpleNamespace(hard="SQL", title="Junior")
    data = [uni.program("hse", "09.03.01", "IT", f"Data {i}", "BA", "", ["/plan"]) for i in range(8)]
    other = uni.program("misis", "09.03.01", "IT", "Engineering", "BA", "", ["/a"], {"SQL": "https://misis.ru/b"})
    for _ in range(2):
        with connection() as conn:
            uni.publish(*conn, {"hse": data, "misis":[other]})
    page = uni.browse(role)
    assert len(page["items"]) == 6 and page["total"] == 9
    assert page["items"][0]["subjects"] == ["SQL"]
    assert page["items"][0]["topics"] == ["SQL"]
    assert len(uni.browse(role, "hse", "DATA", 6)["items"]) == 2
    with pytest.raises(ValueError), connection() as conn:
        uni.publish(*conn, {"misis":[other], "hse":data[:1]})
    assert uni.browse(role) == page
    with pytest.raises(ValueError), connection() as conn:
        uni.publish(*conn, {"hse":[]}, True)
    assert uni.browse(role, "hse")["total"] == 8


def test_roles(local):
    old = {r.id for r in load(local)}
    for _ in range(2):
        occupations.publish()
    assert {r.id for r in load(local)} == old | {r.id for r in occupations.templates()}
    with connection() as (db, _):
        assert db.execute("SELECT count(*) FROM kg_items WHERE source_id='trudvsem'").fetchone()[0] == 10
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
