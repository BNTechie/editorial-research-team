"""A stand-in for an external publishing service that honours idempotency keys."""

import hashlib
import sqlite3


def draft_hash(draft: str) -> str:
    return hashlib.sha256(draft.encode("utf-8")).hexdigest()


class Publisher:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS publications "
            "(idempotency_key TEXT PRIMARY KEY, receipt_id TEXT, body TEXT)"
        )
        self.db.commit()

    def publish(self, idempotency_key: str, body: str) -> dict:
        row = self.db.execute(
            "SELECT receipt_id FROM publications WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if row:
            return {"receipt_id": row[0], "key": idempotency_key, "replayed": True}
        receipt_id = "pub-" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:10]
        self.db.execute(
            "INSERT INTO publications VALUES (?, ?, ?)",
            (idempotency_key, receipt_id, body),
        )
        self.db.commit()
        return {"receipt_id": receipt_id, "key": idempotency_key, "replayed": False}

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM publications").fetchone()[0]
