"""HTTP API (FastAPI) that exposes the existing Python backend to a web front end.

Run:  python -m uvicorn udyog.api:app --port 8000
Auth: random session token in an HttpOnly cookie; only its SHA-256 hash is stored in SQLite.
All workspace routes reuse Store, which already enforces per-user ownership.
"""
import os
from typing import Any

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import ai, analysis, mailer
from .api_tools import add_tools
from .config import database_path, load_config
from .storage import EMAIL, Store, WRONG_LOGIN

COOKIE = "udyog_session"
SESSION_TTL = 7 * 24 * 3600


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=254)  # an email address for web accounts
    password: str = Field(min_length=1, max_length=256)  # upper bound limits PBKDF2 abuse


class ForgotIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetIn(ForgotIn):
    code: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=1, max_length=256)


class BusinessIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class RunIn(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    digest: str = Field(min_length=1, max_length=128)
    payload: dict[str, Any]
    summary: dict[str, Any]


class ReviewRow(BaseModel):
    row_id: str = Field(min_length=1, max_length=200)
    decision: str
    notes: str = Field(default="", max_length=2000)


class PreviewIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_b64: str = Field(min_length=1, max_length=40_000_000)


class AnalysisIn(PreviewIn):
    mapping: dict[str, str | None]
    options: dict[str, Any] = Field(default_factory=dict)


class ChatTurn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=8000)


class RecommendIn(BaseModel):
    analysis: dict[str, Any]


class ChatIn(RecommendIn):
    question: str = Field(min_length=1, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=6)


class ReviewsIn(BaseModel):
    reviews: list[ReviewRow] = Field(max_length=5000)


def create_app(store: Store | None = None) -> FastAPI:
    app = FastAPI(title="Udyog Mitra API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
    if store is None:
        store = Store(database_path(), load_config()["security"], os.environ.get("DATABASE_URL", "").strip() or None)
    app.state.store = store
    secure_cookie = os.environ.get("UDYOG_COOKIE_SECURE", "").lower() in {"1", "true", "yes"}

    origins = [o.strip() for o in os.environ.get("UDYOG_CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:  # only needed when the browser calls the API directly (not via the Next.js proxy)
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                           allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type"])

    def set_session(response: Response, user_id: int):
        token = app.state.store.create_session(user_id, SESSION_TTL)
        response.set_cookie(COOKIE, token, max_age=SESSION_TTL, httponly=True, samesite="lax",
                            secure=secure_cookie, path="/")

    def current_user(request: Request) -> dict:
        user = app.state.store.session_user(request.cookies.get(COOKIE))
        if not user:
            # Drop a dead cookie (expired, or the free host erased the account); the web app
            # sends any browser that still holds one away from the login page.
            expired = Response()
            expired.delete_cookie(COOKIE, path="/")
            raise HTTPException(401, "Not signed in.", headers={"set-cookie": expired.headers["set-cookie"]})
        return user

    if store.postgres:
        from .postgres import Unavailable

        @app.exception_handler(Unavailable)
        def database_unavailable(request, exc):
            return JSONResponse({"detail": "The database is waking up. Try again in a few seconds."}, 503)

    @app.get("/api/health")
    def health():
        # No database query: hosts call this every few seconds, which would keep a sleeping database awake.
        return {"status": "ok", "accounts": app.state.store.kind}

    # ---------------- auth ----------------
    @app.post("/api/auth/register", status_code=201)
    def register(body: Credentials, response: Response):
        if not EMAIL.fullmatch(body.username.strip().lower()):
            raise HTTPException(400, "Enter a valid email address.")
        try:
            user_id = app.state.store.register(body.username, body.password)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        set_session(response, user_id)
        return {"user": {"id": user_id, "username": body.username.strip().lower()}}

    @app.post("/api/auth/login")
    def login(body: Credentials, response: Response):
        user, error = app.state.store.login(body.username, body.password)
        if error == WRONG_LOGIN:
            # The same words for every address, so they do not reveal who has an account.
            error = "Incorrect email or password. "
            error += ("This free site erases accounts when it restarts. If yours worked before, create it again."
                      if os.environ.get("RENDER") and not app.state.store.postgres
                      else "If you do not have an account yet, create one first.")
        if error:
            raise HTTPException(429 if error.startswith("Too many") else 401, error)
        set_session(response, user["id"])
        return {"user": user}

    reset_limits = ai.RateLimiter(per_minute=1, per_day=5)  # per account
    mail_limit = ai.RateLimiter(per_minute=20, per_day=250)  # whole site; Brevo's free plan allows 300 a day

    def email_code(email):
        # Runs after the reply, so its timing does not reveal whether the account exists.
        store = app.state.store
        if store.has_email_account(email) and reset_limits.allow(email) and mail_limit.allow("all"):
            mailer.send_reset_code(email, store.create_reset_code(email), store.RESET_SECONDS // 60)

    @app.post("/api/auth/forgot")
    def forgot(body: ForgotIn, tasks: BackgroundTasks):
        email = body.email.strip().lower()
        if not EMAIL.fullmatch(email):
            raise HTTPException(400, "Enter a valid email address.")
        if not mailer.enabled():
            raise HTTPException(503, "Password reset by email is not set up on this site yet.")
        tasks.add_task(email_code, email)
        return {"ok": True}

    @app.post("/api/auth/reset")
    def reset(body: ResetIn, response: Response):
        try:
            user = app.state.store.reset_password(body.email, body.code, body.password)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        if not user:
            raise HTTPException(400, "That code is wrong or has expired. Check it or ask for a new one.")
        set_session(response, user["id"])
        return {"user": user}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        app.state.store.delete_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(user: dict = Depends(current_user)):
        return {"user": user}

    # ---------------- workspaces ----------------
    def guarded(call):
        try:
            return call()
        except PermissionError as exc:
            raise HTTPException(404, str(exc)) from None  # 404 avoids revealing other users' ids
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/api/businesses")
    def list_businesses(user: dict = Depends(current_user)):
        return {"businesses": app.state.store.businesses(user["id"])}

    @app.post("/api/businesses", status_code=201)
    def create_business(body: BusinessIn, user: dict = Depends(current_user)):
        business_id = guarded(lambda: app.state.store.create_business(user["id"], body.name))
        return {"id": business_id, "name": body.name.strip()}

    @app.put("/api/businesses/{business_id}")
    def rename_business(business_id: int, body: BusinessIn, user: dict = Depends(current_user)):
        return guarded(lambda: app.state.store.rename_business(user["id"], business_id, body.name))

    @app.delete("/api/businesses/{business_id}")
    def delete_business(business_id: int, user: dict = Depends(current_user)):
        guarded(lambda: app.state.store.delete_business(user["id"], business_id))
        return {"ok": True}

    @app.get("/api/businesses/{business_id}/runs")
    def list_runs(business_id: int, user: dict = Depends(current_user)):
        return {"runs": guarded(lambda: app.state.store.runs(user["id"], business_id))}

    @app.post("/api/businesses/{business_id}/runs", status_code=201)
    def save_run(business_id: int, body: RunIn, user: dict = Depends(current_user)):
        run_id = guarded(lambda: app.state.store.save_run(
            user["id"], business_id, body.label, body.digest, body.payload, body.summary))
        return {"id": run_id}

    @app.get("/api/businesses/{business_id}/runs/{run_id}")
    def load_run(business_id: int, run_id: int, user: dict = Depends(current_user)):
        return {"payload": guarded(lambda: app.state.store.load_run(user["id"], business_id, run_id))}

    @app.get("/api/businesses/{business_id}/reviews")
    def get_reviews(business_id: int, user: dict = Depends(current_user)):
        return {"reviews": guarded(lambda: app.state.store.reviews(user["id"], business_id))}

    @app.put("/api/businesses/{business_id}/reviews")
    def put_reviews(business_id: int, body: ReviewsIn, user: dict = Depends(current_user)):
        guarded(lambda: app.state.store.save_reviews(
            user["id"], business_id, [r.model_dump() for r in body.reviews]))
        return {"ok": True}

    # ---------------- analysis (stateless: nothing from the upload is stored) ----------------
    @app.post("/api/analysis/preview")
    def analysis_preview(body: PreviewIn, user: dict = Depends(current_user)):
        return guarded(lambda: analysis.preview(body.filename, body.content_b64, load_config()))

    @app.post("/api/analysis/run")
    def analysis_run(body: AnalysisIn, user: dict = Depends(current_user)):
        return guarded(lambda: analysis.run(body.filename, body.content_b64, body.mapping,
                                            body.options, load_config()))

    add_tools(app, current_user, guarded, set_session)
    # ---------------- AI advisor (Gemini when GEMINI_API_KEY is set, otherwise offline) ----------------
    limiter = ai.RateLimiter()

    @app.get("/api/ai/status")
    def ai_status(user: dict = Depends(current_user)):
        return ai.status()

    @app.post("/api/ai/chat")
    def ai_chat(body: ChatIn, user: dict = Depends(current_user)):
        return guarded(lambda: ai.chat(body.question, [t.model_dump() for t in body.history], body.analysis,
                                       load_config()["app"]["currency"], lambda: limiter.allow(user["id"])))

    @app.post("/api/ai/recommendations")
    def ai_recommendations(body: RecommendIn, user: dict = Depends(current_user)):
        return guarded(lambda: ai.recommend(body.analysis, load_config()["app"]["currency"],
                                            lambda: limiter.allow(user["id"])))

    return app


def _default_app():
    # Lazily created so importing this module (e.g. in tests) never touches the real database.
    return create_app()


class _Lazy:
    """ASGI shim so `uvicorn udyog.api:app` builds the app on first request."""
    _app = None

    async def __call__(self, scope, receive, send):
        if self._app is None:
            self._app = _default_app()
        await self._app(scope, receive, send)


app = _Lazy()
