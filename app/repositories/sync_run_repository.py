class SyncRunRepository:
    def start(self) -> dict[str, str]:
        return {"status": "started"}

    def finish(self, status: str) -> dict[str, str]:
        return {"status": status}
