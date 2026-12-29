"""Optional permanent database: lets Store run its SQLite-style queries on Postgres (for example Neon)."""
from contextlib import contextmanager
import logging
import re
from threading import Lock

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

log = logging.getLogger(__name__)
IntegrityError = psycopg.errors.UniqueViolation


class Unavailable(Exception):
    """The database cannot be reached right now."""


def clean_url(value):
    """Accept what Neon's Copy button gives, which can be a whole `psql '...'` command."""
    url = re.sub(r"^psql\s+", "", value.strip()).strip("'\" ")
    if not url.startswith(("postgres://", "postgresql://")):
        # Never repeat the value: it holds the password, and this text reaches the logs.
        raise RuntimeError("DATABASE_URL must start with postgresql://. Copy the connection string again.")
    return url


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        # Postgres text cannot hold NUL characters.
        params = tuple(p.replace("\x00", "") if isinstance(p, str) else p for p in params)
        return self.raw.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql, rows):
        with self.raw.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), rows)

    def lock(self, key):
        """Hold a named lock until this transaction ends. SQLite needs none: it has a single writer."""
        self.raw.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


class Database:
    def __init__(self, url, schema):
        self.url, self.schema = clean_url(url), schema
        # No server-side prepared statements, because Neon's pooled address may not keep them.
        self.options = {"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 10}
        self.ready, self.setup_lock = False, Lock()
        # Idle connections close, and each one is checked before use, because Neon sleeps after 5 minutes.
        self.pool = ConnectionPool(self.url, min_size=0, max_size=4, max_idle=120, timeout=20, open=True,
                                   check=ConnectionPool.check_connection, kwargs=self.options)
        try:
            self.prepare()
        except Unavailable:
            pass  # logged. Start anyway: the site must not go down because the database is still waking up.

    def prepare(self):
        """Create the tables once. After a failure, the next request tries again."""
        with self.setup_lock:
            if self.ready:
                return
            try:
                with psycopg.connect(self.url, **self.options) as db:
                    db.execute("SELECT pg_advisory_xact_lock(727001)")  # an old and a new deploy can start together
                    db.execute(self.schema)
            except psycopg.OperationalError as exc:
                # Only the error's type: its text can hold parts of the address.
                log.warning("Could not reach the database in DATABASE_URL (%s). Trying again on the next request. "
                            "If this keeps happening, copy the whole connection string again.", type(exc).__name__)
                raise Unavailable from None
            self.ready = True

    @contextmanager
    def connection(self):
        self.prepare()
        try:
            with self.pool.connection() as raw:  # commits, or rolls back after an error
                yield Connection(raw)
        except psycopg.OperationalError as exc:
            log.warning("The database did not answer (%s).", type(exc).__name__)
            raise Unavailable from None
