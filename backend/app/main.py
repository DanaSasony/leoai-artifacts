from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import initialize
from .routes.items import router
from .services import locks

BASE_DIR = Path(__file__).resolve().parents[1]


def create_app(
    db_path: Path = BASE_DIR / "items.db",
    storage_dir: Path = BASE_DIR / "uploads",
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        storage_dir.mkdir(parents=True, exist_ok=True)
        initialize(db_path)
        yield

    app = FastAPI(title="Engineering Artifact Manager", lifespan=lifespan)
    app.state.db_path = db_path
    app.state.storage_dir = storage_dir
    app.include_router(router)
    app.mount("/", StaticFiles(directory=BASE_DIR.parent / "frontend", html=True), name="frontend")

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        error = exc.errors()[0]
        detail = f"{error['loc'][-1]} {error['msg']}"
        return JSONResponse({"detail": detail}, status_code=400)

    @app.exception_handler(locks.ItemNotFound)
    async def missing_item(request: Request, exc: locks.ItemNotFound) -> JSONResponse:
        return JSONResponse({"detail": "Item not found"}, status_code=404)

    @app.exception_handler(locks.NotAllowed)
    async def forbidden(request: Request, exc: locks.NotAllowed) -> JSONResponse:
        return JSONResponse({"detail": "You do not hold this lock"}, status_code=403)

    @app.exception_handler(locks.LockConflict)
    async def conflict(request: Request, exc: locks.LockConflict) -> JSONResponse:
        message = "Item is unlocked" if exc.locked_by is None else "Item is already locked"
        detail = {"message": message, "locked_by": exc.locked_by}
        return JSONResponse({"detail": detail}, status_code=409)

    return app


app = create_app()
