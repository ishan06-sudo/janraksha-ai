import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, Protocol, TypeVar

from google.cloud.firestore_v1 import Client, Transaction, transactional

Record = dict[str, Any]
T = TypeVar("T")

# Mutation callbacks must be deterministic. Firestore can replay them on transaction conflicts.
class Store(Protocol):
    def read(self, key: str) -> Record | None: ...
    def change(
        self, key: str, update: Callable[[Record | None], tuple[Record | None, T]],
    ) -> T: ...
    def ready(self) -> None: ...


def visible(record: Record | None, now: float) -> Record | None:
    return record if record and record["expires_at"] > now else None


class SQLiteStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS records "
                "(key TEXT PRIMARY KEY, value TEXT NOT NULL, expires REAL NOT NULL)"
            )
            connection.execute("CREATE INDEX IF NOT EXISTS record_expiry ON records(expires)")

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=2, factory=ClosingConnection)

    def ready(self) -> None:
        with self.connect() as connection:
            connection.execute("SELECT 1 FROM records LIMIT 1").fetchone()

    def read(self, key: str) -> Record | None:
        now = datetime.now(UTC).timestamp()
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM records WHERE key=? AND expires>?", (key, now)).fetchone()
        return json.loads(row[0]) if row else None

    def change(
        self, key: str, update: Callable[[Record | None], tuple[Record | None, T]],
    ) -> T:
        now = datetime.now(UTC).timestamp()
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM records WHERE expires <= ?", (now,))
            row = connection.execute("SELECT value FROM records WHERE key=?", (key,)).fetchone()
            record, result = update(json.loads(row[0]) if row else None)
            if record is None:
                connection.execute("DELETE FROM records WHERE key=?", (key,))
            else:
                connection.execute(
                    "INSERT OR REPLACE INTO records(key, value, expires) VALUES(?, ?, ?)",
                    (key, json.dumps(record), record["expires_at"]),
                )
            return result


class ClosingConnection(sqlite3.Connection):
    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None, /,
    ) -> Literal[False]:
        try:
            return super().__exit__(exc_type, exc, traceback)
        finally:
            self.close()


class FirestoreStore:
    def __init__(self, project: str, database: str):
        self.client = Client(project=project, database=database)
        self.collection = self.client.collection("janraksha_v1")

    def ready(self) -> None:
        self.collection.document("_readiness").get(retry=None, timeout=2)

    def read(self, key: str) -> Record | None:
        snapshot = self.collection.document(key).get(retry=None, timeout=3)
        document = visible(snapshot.to_dict(), datetime.now(UTC).timestamp())
        return json.loads(document["payload"]) if document else None

    def change(
        self, key: str, update: Callable[[Record | None], tuple[Record | None, T]],
    ) -> T:
        ref = self.collection.document(key)
        now = datetime.now(UTC).timestamp()

        @transactional
        def apply(transaction: Transaction) -> T:
            snapshot = ref.get(transaction=transaction, retry=None, timeout=3)
            document = visible(snapshot.to_dict(), now)
            original = json.loads(document["payload"]) if document else None
            record, result = update(original)
            if record is None:
                transaction.delete(ref)
            else:
                # Firestore cannot store arrays nested directly in arrays. Keep payload JSON opaque.
                transaction.set(ref, {
                    "payload": json.dumps(record),
                    "expires_at": record["expires_at"],
                    "purge_at": datetime.fromtimestamp(record["expires_at"], UTC),
                })
            return result

        return apply(self.client.transaction(max_attempts=3))
