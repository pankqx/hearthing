"""An append-only record. Each line carries the hash of the line before it, so an edited or
deleted forecast breaks the chain and `python3 -m desk check` says where."""
import fcntl
import hashlib
import json

from . import config as c


class JournalError(Exception):
    pass


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()


def read():
    if not c.JOURNAL.exists():
        return []
    rows, last = [], ""
    for n, line in enumerate(c.JOURNAL.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
            claimed = row.pop("hash")
        except (ValueError, KeyError, AttributeError):
            raise JournalError(f"Line {n} of the journal is damaged") from None
        if row.get("prev") != last or digest(row) != claimed:
            raise JournalError(f"Line {n} of the journal was changed after it was written")
        last = claimed
        rows.append(row)
    return rows


def append(row, unique):
    """Add a row unless one with the same values for the `unique` keys exists. Returns True if added."""
    with open(c.JOURNAL.with_suffix(".lock"), "w") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        rows = read()
        if any(all(r.get(k) == row[k] for k in unique) for r in rows):
            return False
        row = {**row, "prev": digest(rows[-1]) if rows else ""}
        with c.JOURNAL.open("a", encoding="utf-8") as f:
            f.write(json.dumps({**row, "hash": digest(row)}, ensure_ascii=False) + "\n")
    return True


def of(kind, rows):
    return [r for r in rows if r["type"] == kind]
