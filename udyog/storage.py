"""Storage (SQLite, or Postgres when a database URL is given) with salted passwords and owner checks on every workspace action."""
from contextlib import contextmanager
import hashlib
from hashlib import pbkdf2_hmac
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time


EMAIL = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(?:\.[a-z0-9\-]+)+")


WRONG_LOGIN = "Incorrect username or password."

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
    salt TEXT NOT NULL, digest TEXT NOT NULL, iterations INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts (username TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS businesses (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL, UNIQUE(user_id, name));
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, business_id INTEGER NOT NULL REFERENCES businesses(id),
    created_at TEXT NOT NULL,
    label TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL, summary TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (
    business_id INTEGER NOT NULL REFERENCES businesses(id), row_id TEXT NOT NULL,
    decision TEXT NOT NULL, notes TEXT NOT NULL,
    updated_at TEXT,
    PRIMARY KEY(business_id, row_id));
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS password_resets (
    user_id INTEGER PRIMARY KEY REFERENCES users(id), salt TEXT NOT NULL,
    code_hash TEXT NOT NULL, expires_at REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0);
"""
# The same tables in Postgres types.
POSTGRES_SCHEMA = (SCHEMA.replace("id INTEGER PRIMARY KEY,", "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,")
                   .replace("_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,", "_id BIGINT PRIMARY KEY,")
                   .replace("INTEGER", "BIGINT").replace(" REAL ", " DOUBLE PRECISION "))


def utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class SqliteConnection(sqlite3.Connection):
    def lock(self, key):
        """Postgres needs a lock here; in SQLite the first write already keeps other writers out."""


class Store:
    def __init__(self, path, security, database_url=None):
        self.security = security
        self.postgres = None
        self.unique_errors = (sqlite3.IntegrityError,)
        if database_url:
            from . import postgres  # only hosted copies need the Postgres driver
            self.postgres = postgres.Database(database_url, POSTGRES_SCHEMA)
            self.unique_errors += (postgres.IntegrityError,)
            return
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(SCHEMA)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    @property
    def kind(self):
        """Where accounts live, for the health check: no query, just what start-up found."""
        return "local" if not self.postgres else "permanent" if self.postgres.ready else "database not reached yet"

    @contextmanager
    def connection(self):
        if self.postgres:
            with self.postgres.connection() as db:
                yield db
            return
        db = sqlite3.connect(self.path, timeout=15, factory=SqliteConnection)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def register(self, username, password):
        username = username.strip().lower()
        # Web accounts use an email address; the Streamlit app still allows a plain username.
        if "@" in username:
            if len(username) > 254 or not EMAIL.fullmatch(username):
                raise ValueError("Enter a valid email address.")
        elif not re.fullmatch(r"[a-z0-9_.-]{3,64}", username):
            raise ValueError("Username: 3–64 letters, numbers, dots, dashes or underscores.")
        salt, digest, iterations = self._hash_password(password)
        try:
            with self.connection() as db:
                row = db.execute("INSERT INTO users(username,salt,digest,iterations) VALUES(?,?,?,?) RETURNING id",
                    (username, salt, digest, iterations)).fetchone()
                return row["id"]
        except self.unique_errors:
            raise ValueError("An account with this email already exists. Sign in or reset the password."
                             if "@" in username else "That username is unavailable.") from None

    def _hash_password(self, password):
        if len(password) < self.security["password_min_length"]:
            raise ValueError(f"Use at least {self.security['password_min_length']} password characters.")
        salt, iterations = secrets.token_bytes(32), self.security["pbkdf2_iterations"]
        return salt.hex(), pbkdf2_hmac("sha256", password.encode(), salt, iterations).hex(), iterations

    # ---- password reset: a short-lived emailed code, of which only a salted hash is stored ----
    RESET_SECONDS, RESET_ATTEMPTS = 15 * 60, 5

    def has_email_account(self, email):
        with self.connection() as db:
            return "@" in email and bool(db.execute("SELECT 1 FROM users WHERE username=?", (email.strip().lower(),)).fetchone())

    def create_reset_code(self, email):
        """A new code replaces the old one. The caller limits how often this happens."""
        code, salt = f"{secrets.randbelow(10 ** 6):06d}", secrets.token_hex(16)
        with self.connection() as db:
            user = db.execute("SELECT id FROM users WHERE username=?", (email.strip().lower(),)).fetchone()
            if not user or "@" not in email:
                return None
            db.execute("""INSERT INTO password_resets(user_id,salt,code_hash,expires_at,attempts) VALUES(?,?,?,?,0)
                       ON CONFLICT(user_id) DO UPDATE SET salt=excluded.salt,code_hash=excluded.code_hash,
                       expires_at=excluded.expires_at,attempts=0""",
                       (user["id"], salt, self._token_hash(salt + code), time.time() + self.RESET_SECONDS))
        return code

    def reset_password(self, email, code, password):
        username = email.strip().lower()
        salt, digest, iterations = self._hash_password(password)  # a weak password must not use up an attempt
        with self.connection() as db:
            # Count the attempt in the same statement that checks the limit, so parallel guesses cannot slip past it.
            counted = db.execute("""UPDATE password_resets SET attempts=attempts+1 WHERE attempts<? AND expires_at>?
                AND user_id=(SELECT id FROM users WHERE username=?)""", (self.RESET_ATTEMPTS, time.time(), username)).rowcount
            row = db.execute("""SELECT r.* FROM password_resets r JOIN users u ON u.id=r.user_id
                WHERE u.username=?""", (username,)).fetchone() if counted else None
            if not row or not hmac.compare_digest(self._token_hash(row["salt"] + code.strip()), row["code_hash"]):
                return None
            db.execute("UPDATE users SET salt=?,digest=?,iterations=? WHERE id=?", (salt, digest, iterations, row["user_id"]))
            db.execute("DELETE FROM password_resets WHERE user_id=?", (row["user_id"],))
            db.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))  # sign out every device
            db.execute("DELETE FROM login_attempts WHERE username=?", (username,))
            return {"id": row["user_id"], "username": username}

    # ---- demo visitors: throwaway accounts that can never be signed in to with a password ----
    DEMO = "!demo"  # not a hex digest, so it can never equal a real password hash

    def create_demo(self, names, keep=200):
        with self.connection() as db:
            db.lock("demo")
            guests = db.execute("SELECT id FROM users WHERE digest=? ORDER BY id DESC", (self.DEMO,)).fetchall()
            for user_id in [r["id"] for r in guests[keep - 1:]]:
                owned = "(SELECT id FROM businesses WHERE user_id=?)"
                db.execute(f"DELETE FROM runs WHERE business_id IN {owned}", (user_id,))
                db.execute(f"DELETE FROM reviews WHERE business_id IN {owned}", (user_id,))
                for table in ("businesses", "sessions"):
                    db.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
                db.execute("DELETE FROM users WHERE id=?", (user_id,))
            username = f"guest-{secrets.token_hex(4)}"
            user_id = db.execute("INSERT INTO users(username,salt,digest,iterations) VALUES(?,?,?,?) RETURNING id",
                                 (username, secrets.token_bytes(32).hex(), self.DEMO, 1)).fetchone()["id"]
            db.executemany("INSERT INTO businesses(user_id,name) VALUES(?,?)", [(user_id, n) for n in names])
        return {"id": user_id, "username": username}

    def login(self, username, password):
        username = username.strip().lower()
        now = time.time()
        with self.connection() as db:
            db.lock(username)  # count guesses for one account in turn, so parallel ones cannot pass the limit
            db.execute("DELETE FROM login_attempts WHERE at < ?", (now - self.security["login_window_seconds"],))
            count = db.execute("SELECT COUNT(*) AS n FROM login_attempts WHERE username=?", (username,)).fetchone()["n"]
            if count >= self.security["login_max_attempts"]:
                return None, "Too many attempts. Try again after the configured login window."
            user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            salt = bytes.fromhex(user["salt"]) if user else bytes(32)
            rounds = user["iterations"] if user else self.security["pbkdf2_iterations"]
            actual = pbkdf2_hmac("sha256", password.encode(), salt, rounds).hex()
            expected = user["digest"] if user else "0" * 64
            if not hmac.compare_digest(actual, expected) or not user:
                db.execute("INSERT INTO login_attempts(username,at) VALUES(?,?)", (username, now))
                return None, WRONG_LOGIN
            db.execute("DELETE FROM login_attempts WHERE username=?", (username,))
            return {"id": user["id"], "username": user["username"]}, None

    # ---- API sessions: only a SHA-256 hash of the random token is stored ----
    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def create_session(self, user_id, ttl_seconds=7 * 24 * 3600):
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            db.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
                       (self._token_hash(token), user_id, now + ttl_seconds))
        return token

    def session_user(self, token):
        if not token:
            return None
        with self.connection() as db:
            row = db.execute("""SELECT u.id, u.username FROM sessions s JOIN users u ON u.id=s.user_id
                WHERE s.token_hash=? AND s.expires_at>?""", (self._token_hash(token), time.time())).fetchone()
            return dict(row) if row else None

    def delete_session(self, token):
        if token:
            with self.connection() as db:
                db.execute("DELETE FROM sessions WHERE token_hash=?", (self._token_hash(token),))

    def businesses(self, user_id):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT id,name FROM businesses WHERE user_id=? ORDER BY name", (user_id,))]

    def create_business(self, user_id, name):
        name = name.strip()
        if not name or len(name) > 120:
            raise ValueError("Enter a business name of 1–120 characters.")
        with self.connection() as db:
            try:
                return db.execute("INSERT INTO businesses(user_id,name) VALUES(?,?) RETURNING id", (user_id, name)).fetchone()["id"]
            except self.unique_errors:
                raise ValueError("A workspace with that name already exists.") from None

    def rename_business(self, user_id, business_id, name):
        name = name.strip()
        if not name or len(name) > 120:
            raise ValueError("Enter a business name of 1–120 characters.")
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            try:
                db.execute("UPDATE businesses SET name=? WHERE id=? AND user_id=?", (name, business_id, user_id))
            except self.unique_errors:
                raise ValueError("A workspace with that name already exists.") from None
            return {"id": business_id, "name": name}

    def delete_business(self, user_id, business_id):
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            db.execute("DELETE FROM runs WHERE business_id=?", (business_id,))
            db.execute("DELETE FROM reviews WHERE business_id=?", (business_id,))
            db.execute("DELETE FROM businesses WHERE id=? AND user_id=?", (business_id, user_id))

    @staticmethod
    def _owner(db, user_id, business_id):
        if not db.execute("SELECT 1 FROM businesses WHERE id=? AND user_id=?", (business_id, user_id)).fetchone():
            raise PermissionError("Workspace not accessible.")

    def save_run(self, user_id, business_id, label, digest, payload, summary):
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            return db.execute("INSERT INTO runs(business_id,created_at,label,digest,payload,summary) VALUES(?,?,?,?,?,?) RETURNING id",
                (business_id, utc_now(), label[:160], digest, json.dumps(payload, allow_nan=False),
                 json.dumps(summary, allow_nan=False))).fetchone()["id"]

    def runs(self, user_id, business_id):
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            return [dict(r) for r in db.execute("SELECT id,label,created_at,digest,summary FROM runs WHERE business_id=? ORDER BY id DESC", (business_id,))]

    def load_run(self, user_id, business_id, run_id):
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            row = db.execute("SELECT payload FROM runs WHERE id=? AND business_id=?", (run_id, business_id)).fetchone()
            if not row:
                raise ValueError("Saved run not found.")
            return json.loads(row["payload"])

    def reviews(self, user_id, business_id):
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            return {r["row_id"]: {"decision": r["decision"], "notes": r["notes"]} for r in
                db.execute("SELECT row_id,decision,notes FROM reviews WHERE business_id=?", (business_id,))}

    def save_reviews(self, user_id, business_id, reviews):
        with self.connection() as db:
            self._owner(db, user_id, business_id)
            for row in reviews:
                if row["decision"] not in ("Unreviewed", "Valid", "Confirmed anomaly", "Needs investigation"):
                    raise ValueError("Invalid review decision.")
                db.execute("""INSERT INTO reviews(business_id,row_id,decision,notes,updated_at) VALUES(?,?,?,?,?)
                    ON CONFLICT(business_id,row_id) DO UPDATE SET decision=excluded.decision,
                    notes=excluded.notes,updated_at=excluded.updated_at""",
                    (business_id, row["row_id"], row["decision"], str(row.get("notes", ""))[:2000], utc_now()))
