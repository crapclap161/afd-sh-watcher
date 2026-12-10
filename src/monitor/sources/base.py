from dataclasses import dataclass


@dataclass
class RawItem:
    url: str
    title: str
    text: str            # untrusted, wird nie veröffentlicht
    published_date: str | None
    document_number: str | None = None
    procedure_id: str | None = None
