"""json-tools-api — validate, format, diff JSON and generate types from it.

POST /validate       check a JSON text
POST /format         pretty-print a JSON value
POST /minify         compact a JSON value
POST /to-typescript  generate a TypeScript interface from an example value
POST /to-python      generate a Python dataclass from an example value
POST /diff           recursive path-by-path diff of two JSON values

No LLM, no API key — fully deterministic. Built with FastAPI; runtime
dependencies are only fastapi + uvicorn.
"""

import json
import re
from typing import Any, List, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

SERVICE = "json-tools-api"

app = FastAPI(title=SERVICE, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- errors
def error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    msg = first.get("msg", "Invalid input")
    return error_response(422, f"{loc}: {msg}" if loc else msg)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return error_response(exc.status_code, str(exc.detail))


# ---------------------------------------------------------------- models
class TextRequest(BaseModel):
    text: str


class ValidateResponse(BaseModel):
    valid: bool
    error: Optional[str] = None


class ValueRequest(BaseModel):
    value: Any


class FormatRequest(BaseModel):
    value: Any
    indent: int = Field(default=2, ge=0, le=8)


class FormatResponse(BaseModel):
    result: str


class TypeGenRequest(BaseModel):
    value: Any
    name: Optional[str] = None


class TypeGenResponse(BaseModel):
    result: str


class DiffRequest(BaseModel):
    a: Any
    b: Any


class DiffItem(BaseModel):
    path: str
    before: Any = None
    after: Any = None


class DiffResponse(BaseModel):
    differences: List[DiffItem]
    count: int


# ---------------------------------------------------------------- helpers
def type_name_ts(value: Any, name_hint: str, interfaces: List[str]) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if value is None:
        return "null"
    if isinstance(value, list):
        if not value:
            return "unknown[]"
        inner = type_name_ts(value[0], name_hint, interfaces)
        return f"{inner}[]"
    if isinstance(value, dict):
        interfaces.append(build_ts_interface(value, name_hint, interfaces))
        return name_hint
    return "unknown"


def pascal(name: str) -> str:
    parts = re.split(r"[^0-9A-Za-z]+", name)
    out = "".join(p[:1].upper() + p[1:] for p in parts if p)
    return out or "Root"


def build_ts_interface(obj: dict, name: str, interfaces: List[str]) -> str:
    lines = [f"export interface {name} {{"]
    for key, val in obj.items():
        child_name = pascal(name) + pascal(str(key)) if isinstance(val, (dict, list)) else ""
        if isinstance(val, dict):
            t = type_name_ts(val, child_name, interfaces)
        elif isinstance(val, list) and val and isinstance(val[0], dict):
            t = type_name_ts(val, child_name, interfaces)
        else:
            t = type_name_ts(val, "", interfaces)
        lines.append(f"  {key}: {t};")
    lines.append("}")
    return "\n".join(lines)


def to_typescript(value: Any, name: Optional[str]) -> str:
    root = pascal(name or "Root")
    if not isinstance(value, dict):
        t = type_name_ts(value, root, [])
        return f"export type {root} = {t};"
    interfaces: List[str] = []
    main = build_ts_interface(value, root, interfaces)
    return "\n\n".join(interfaces + [main])


def py_type(value: Any, name_hint: str, classes: List[str]) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if value is None:
        return "Optional[Any]"
    if isinstance(value, list):
        if not value:
            return "List[Any]"
        return f"List[{py_type(value[0], name_hint, classes)}]"
    if isinstance(value, dict):
        classes.append(build_py_class(value, name_hint, classes))
        return name_hint
    return "Any"


def snake(name: str) -> str:
    s = re.sub(r"[^0-9A-Za-z]+", "_", name).strip("_")
    return s or "root"


def build_py_class(obj: dict, name: str, classes: List[str]) -> str:
    lines = ["@dataclass", f"class {name}:"]
    if not obj:
        lines.append("    pass")
        return "\n".join(lines)
    for key, val in obj.items():
        field_name = snake(str(key))
        child_name = pascal(name) + pascal(str(key)) if isinstance(val, (dict, list)) else ""
        if isinstance(val, dict):
            t = py_type(val, child_name, classes)
        elif isinstance(val, list) and val and isinstance(val[0], dict):
            t = py_type(val, child_name, classes)
        else:
            t = py_type(val, "", classes)
        lines.append(f"    {field_name}: {t}")
    return "\n".join(lines)


def to_python(value: Any, name: Optional[str]) -> str:
    root = pascal(name or "Root")
    header = (
        "from dataclasses import dataclass\n"
        "from typing import Any, List, Optional\n"
    )
    if not isinstance(value, dict):
        return header + f"\n\n# Root value type: {py_type(value, root, [])}\n"
    classes: List[str] = []
    main = build_py_class(value, root, classes)
    body = "\n\n\n".join(classes + [main])
    return header + "\n\n" + body + "\n"


def diff_values(a: Any, b: Any, path: str, out: List[DiffItem]) -> None:
    if type(a) is not type(b) and not (
        isinstance(a, (int, float)) and isinstance(b, (int, float))
        and not isinstance(a, bool) and not isinstance(b, bool)
    ):
        out.append(DiffItem(path=path, before=a, after=b))
        return
    if isinstance(a, dict):
        for key in a:
            child = f"{path}.{key}" if path else str(key)
            if key not in b:
                out.append(DiffItem(path=child, before=a[key], after=None))
            else:
                diff_values(a[key], b[key], child, out)
        for key in b:
            if key not in a:
                child = f"{path}.{key}" if path else str(key)
                out.append(DiffItem(path=child, before=None, after=b[key]))
        return
    if isinstance(a, list):
        for idx in range(max(len(a), len(b))):
            child = f"{path}[{idx}]"
            if idx >= len(a):
                out.append(DiffItem(path=child, before=None, after=b[idx]))
            elif idx >= len(b):
                out.append(DiffItem(path=child, before=a[idx], after=None))
            else:
                diff_values(a[idx], b[idx], child, out)
        return
    if a != b:
        out.append(DiffItem(path=path or "$", before=a, after=b))


# ---------------------------------------------------------------- routes
@app.get("/")
def root():
    return {
        "service": SERVICE,
        "description": "Validate, format, minify and diff JSON; generate TypeScript interfaces and Python dataclasses from examples.",
        "endpoints": {
            "GET /": "Service info",
            "GET /health": "Health check",
            "POST /validate": "Check JSON text {text}",
            "POST /format": "Pretty-print {value, indent?}",
            "POST /minify": "Compact {value}",
            "POST /to-typescript": "TypeScript interface from example {value, name?}",
            "POST /to-python": "Python dataclass from example {value, name?}",
            "POST /diff": "Recursive diff {a, b}",
        },
    }


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.post("/validate")
def validate(payload: TextRequest):
    try:
        json.loads(payload.text)
        return ValidateResponse(valid=True)
    except json.JSONDecodeError as exc:
        return ValidateResponse(
            valid=False,
            error=f"{exc.msg} (line {exc.lineno}, column {exc.colno})",
        )


@app.post("/format")
def format_json(payload: FormatRequest):
    return FormatResponse(result=json.dumps(payload.value, indent=payload.indent, ensure_ascii=False))


@app.post("/minify")
def minify_json(payload: ValueRequest):
    return FormatResponse(result=json.dumps(payload.value, separators=(",", ":"), ensure_ascii=False))


@app.post("/to-typescript")
def gen_ts(payload: TypeGenRequest):
    return TypeGenResponse(result=to_typescript(payload.value, payload.name))


@app.post("/to-python")
def gen_py(payload: TypeGenRequest):
    return TypeGenResponse(result=to_python(payload.value, payload.name))


@app.post("/diff")
def diff(payload: DiffRequest):
    out: List[DiffItem] = []
    diff_values(payload.a, payload.b, "", out)
    return DiffResponse(differences=out, count=len(out))
