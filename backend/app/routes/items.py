import json
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Path, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BeforeValidator

from ..services import items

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
    parameters: Annotated[
        str,
        Form(
            description='Enter plain text (e.g. Large) or JSON (e.g. {"load":500}).',
        ),
    ] = "",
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
    limit: Annotated[int, Query(gt=0, le=2**63 - 1)] = 50,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> list[dict]:
    return items.list_items(request.app.state.db_path, limit, offset)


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
