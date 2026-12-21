from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .db import initialize
from .routes.items import router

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

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        error = exc.errors()[0]
        detail = f"{error['loc'][-1]} {error['msg']}"
        return JSONResponse({"detail": detail}, status_code=400)

    return app


app = create_app()
