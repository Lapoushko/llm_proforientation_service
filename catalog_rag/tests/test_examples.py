import json
from pathlib import Path

from catalog_rag.records import Item
from catalog_rag.search import Catalog


def test_labeled_queries():
    folder = Path(__file__).parents[1] / "examples"
    raw = json.loads((folder / "catalog.json").read_text("utf8"))
    catalog = Catalog([Item.model_validate(row) for row in raw])
    seen = set()
    for split in ("train", "test"):
        for line in (folder / f"{split}.jsonl").read_text("utf8").splitlines():
            record = json.loads(line)
            query = record["query"]
            assert query.casefold() not in seen
            seen.add(query.casefold())
            for kind, field in [("role", "role_id"), ("course", "material_id")]:
                hits = catalog.search_catalog(query, [kind], 1)
                assert [h["id"] for h in hits] == ([record[field]] if record[field] else []), query
