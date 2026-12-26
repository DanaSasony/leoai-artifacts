import json
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Path, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, BeforeValidator, ConfigDict

from ..services import items, locks

router = APIRouter(prefix="/items")


def current_user(request: Request, x_user_id: Annotated[int, Header(gt=0, le=2**63 - 1)]) -> int:
    if not items.user_exists(request.app.state.db_path, x_user_id):
        raise HTTPException(400, "Unknown user")
    return x_user_id


UserId = Annotated[int, Depends(current_user)]
PositiveId = Annotated[int, Path(gt=0, le=2**63 - 1)]


def reject_nonfinite_number(value: str) -> None:
    raise HTTPException(400, f"Invalid JSON number in parameters: {value}")


def parameters_json(value: str) -> str | None:
    """Validate JSON without rounding decimals. Encode plain text as a JSON string."""
    if not value.strip():
        return None
    try:
        json.loads(value, parse_float=str, parse_int=str, parse_constant=reject_nonfinite_number)
    except json.JSONDecodeError as exc:
        if value.lstrip().startswith(("{", "[", '"')):
            raise HTTPException(400, "Invalid JSON in parameters") from exc
        return json.dumps(value)
    return value


def decode_metadata(value: object) -> object:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError as exc:
            raise ValueError('Expected a JSON object such as {"Size":"Large"}') from exc
    return value


Parameters = Annotated[
    str, Form(description='Enter plain text (e.g. Large) or JSON (e.g. {"load":500}).')
]

Metadata = Annotated[
    dict[str, str],
    BeforeValidator(decode_metadata),
    Form(
        default_factory=dict,
        description='Enter key-value pairs in braces. Quote each key and value, e.g. {"Size":"Large","Material":"Steel"}',
        json_schema_extra={"example": {}},
    ),
]


@router.post("", status_code=201)
def create_item(
    request: Request,
    user_id: UserId,
    file: UploadFile,
    name: Annotated[str, Form()],
    type: Annotated[str, Form()],
    metadata: Metadata,
    revisionable: Annotated[bool, Form()] = False,
    prompt: Annotated[str, Form()] = "",
    parameters: Parameters = "",
    comment: Annotated[str, Form()] = "",
) -> dict:
    if not name.strip() or not type.strip() or not file.filename:
        raise HTTPException(400, "Name, type and filename are required")
    state = request.app.state
    return items.create_item(
        state.db_path, state.storage_dir, user_id, file.file,
        filename=file.filename, name=name.strip(), type=type.strip(),
        revisionable=revisionable, metadata=metadata, prompt=prompt or None,
        parameters_json=parameters_json(parameters),
        comment=comment,
    )


@router.get("")
def list_items(
    request: Request,
    user_id: UserId,
    q: str = "",
    type: str = "",
    created_by: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
    locked_by: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
    limit: Annotated[int, Query(gt=0, le=2**63 - 1)] = 50,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> list[dict]:
    """Search across all versions. Add exact metadata filters such as meta.Size=Large."""
    metadata = {
        key.removeprefix("meta."): value
        for key, value in request.query_params.items() if key.startswith("meta.")
    }
    if "" in metadata:
        raise HTTPException(400, "Metadata filters require a key after meta.")
    return items.list_items(
        request.app.state.db_path, limit, offset, q.strip(), type, created_by, locked_by, metadata
    )


@router.get("/{id}/versions/{n}/file")
def download(request: Request, user_id: UserId, id: PositiveId, n: PositiveId) -> FileResponse:
    state = request.app.state
    result = items.get_file(state.db_path, id, n)
    if result is None:
        raise HTTPException(404, "Version not found")
    storage_path, filename = result
    path = state.storage_dir / storage_path
    if not path.is_file():
        raise HTTPException(404, "File not found")
    display_name = filename.replace(chr(92), "/").split("/")[-1] or "download"
    return FileResponse(path, filename=display_name, media_type="application/octet-stream")


@router.get("/{id}")
def item_details(request: Request, id: PositiveId, user_id: UserId) -> Response:
    return Response(items.details_json(request.app.state.db_path, id), media_type="application/json")


@router.post("/{id}/checkout")
def checkout(request: Request, id: PositiveId, user_id: UserId) -> dict:
    return locks.checkout(request.app.state.db_path, id, user_id)


@router.delete("/{id}/lock")
def cancel_or_force_unlock(request: Request, id: PositiveId, user_id: UserId) -> dict:
    """Cancel your own check-out. Admins can also remove another user's lock."""
    return locks.unlock(request.app.state.db_path, id, user_id)


@router.post("/{id}/versions", status_code=201)
def checkin(
    request: Request,
    id: PositiveId,
    user_id: UserId,
    file: UploadFile,
    keep_lock: Annotated[bool, Form()] = False,
    prompt: Annotated[str, Form()] = "",
    parameters: Parameters = "",
    comment: Annotated[str, Form()] = "",
) -> dict:
    if not file.filename:
        raise HTTPException(400, "Filename is required")
    state = request.app.state
    return items.checkin(
        state.db_path, state.storage_dir, id, user_id, file.file, file.filename,
        prompt=prompt or None, parameters_json=parameters_json(parameters),
        comment=comment, keep_lock=keep_lock,
    )


@router.get("/{id}/history")
def history(request: Request, id: PositiveId, user_id: UserId) -> list[dict]:
    return items.history(request.app.state.db_path, id)


class ItemEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    metadata: dict[str, str] | None = None


@router.patch("/{id}")
def edit_item(request: Request, id: PositiveId, user_id: UserId, changes: ItemEdit) -> dict:
    """Update the supplied fields. An empty metadata object clears all keys."""
    fields = changes.model_dump(exclude_unset=True)
    if not fields or None in fields.values():
        raise HTTPException(400, "Supply a name or metadata without null values")
    name = changes.name.strip() if changes.name is not None else None
    if name == "":
        raise HTTPException(400, "Name cannot be blank")
    return items.edit(request.app.state.db_path, id, user_id, name, changes.metadata)


@router.post("/{id}/versions/{n}/release")
def release_version(request: Request, id: PositiveId, n: PositiveId, user_id: UserId) -> dict:
    """Permanently label this version with the next revision letter."""
    try:
        return items.release(request.app.state.db_path, id, n, user_id)
    except items.ReleaseConflict as exc:
        raise HTTPException(409, {"message": str(exc), "locked_by": exc.locked_by}) from exc
