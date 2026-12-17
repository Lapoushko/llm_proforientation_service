"""Public source registry. Reachable documentation does not authorize ingestion."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    key: str
    access: str
    address: str
    status: str = "review"
    terms: str = "Review before import"


SOURCES = (
    Source("catalog", "local", "catalog", "enabled", "Inherited from each catalog record"),
    Source("sber-roles", "docx", "Должностные.docx", "enabled", "Case materials"),
    Source("sber-content", "xlsx", "Контент_раздел_Развитие.xlsx", "enabled", "Case materials"),
    Source("stepik", "api", "https://stepik.org/api/courses", "metadata"),
    Source("urfu", "web", "https://catalog.openedu.urfu.ru/"),
    Source("leti", "api", "https://digital.etu.ru/trajectories/api/docs-public/", "metadata"),
    Source("hh", "api", "https://api.hh.ru/vacancies", "forbidden"),
    Source("trudvsem", "api", "https://opendata.trudvsem.ru/api/v1/vacancies", "timeout"),
    Source("standards", "web", "https://vcot.info/standards", "reachable"),
    Source("mintrud", "web", "https://mintrud.gov.ru/opendata/default/index", "unavailable"),
    Source("kaznu", "web", "https://open.kaznu.kz/catalog_transfer", "tls-error"),
    Source("graduates-university", "dataset", "https://tochno.st/datasets/graduates_university", "reachable"),
    Source("graduates-fields", "dataset", "https://tochno.st/datasets/graduates_fields", "reachable"),
)


def source_id(item):
    for source in SOURCES:
        if source.access in ("docx", "xlsx") and item.source.startswith(source.address):
            return source.key
    return "catalog"
