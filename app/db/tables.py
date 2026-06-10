from dataclasses import dataclass


@dataclass
class Edital:
    source_record_id: str
    titulo: str | None = None


@dataclass
class SyncRun:
    status: str
