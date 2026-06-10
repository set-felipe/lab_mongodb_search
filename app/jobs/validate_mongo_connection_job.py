from __future__ import annotations

import sys
import time
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pymongo.errors import PyMongoError

from app.core.config import settings
from app.db.mongo import get_database, get_mongo_client


def main() -> None:
    last_error: Exception | None = None

    for attempt in range(1, 11):
        client = get_mongo_client()

        try:
            ping_result = client.admin.command("ping")
            db = get_database(client)

            print("Conexão com MongoDB OK.")
            print(f"Database: {db.name}")
            print(f"Ping: {ping_result}")
            print(f"Collections atuais: {db.list_collection_names()}")
            return

        except PyMongoError as exc:
            last_error = exc
            print(f"Tentativa {attempt}/10 falhou: {exc}")
            time.sleep(2)

        finally:
            client.close()

    raise SystemExit(
        f"Não foi possível conectar ao MongoDB usando {settings.mongodb_uri!r}. "
        f"Último erro: {last_error}"
    )


if __name__ == "__main__":
    main()
