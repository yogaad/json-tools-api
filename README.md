# json-tools-api

Everyday JSON utilities over HTTP: validate, pretty-print, minify,
recursively diff two values, generate a TypeScript interface or a
Python dataclass from an example value, flatten/unflatten nested
values, and list every key path. Deterministic — no LLM, no API key.

Built with FastAPI. The only runtime dependencies are `fastapi` and
`uvicorn`.

## Run locally

```bash
pip install -r requirements.txt
uvicorn app:app --port 8000
```

## Endpoints

| Method | Path            | Description                                  |
| ------ | --------------- | -------------------------------------------- |
| GET    | `/`             | Service info and endpoint list               |
| GET    | `/health`       | Health check → `{"status": "ok", ...}`       |
| POST   | `/validate`     | Check a JSON text                            |
| POST   | `/format`       | Pretty-print a JSON value                    |
| POST   | `/minify`       | Compact a JSON value                         |
| POST   | `/to-typescript`| TypeScript interface from an example value   |
| POST   | `/to-python`    | Python dataclass from an example value       |
| POST   | `/diff`         | Recursive path-by-path diff of two values    |
| POST   | `/flatten`      | Flatten a nested value into one-level paths  |
| POST   | `/unflatten`    | Rebuild a nested value from flattened paths  |
| POST   | `/paths`        | List every key path in a value               |

All errors use a consistent shape: `{"error": "..."}`.
CORS is wide open — this is a developer tool.

## Examples

### Validate

```bash
curl -X POST http://localhost:8000/validate \
  -H 'Content-Type: application/json' \
  -d '{"text": "{bad"}'
```

```json
{"valid": false, "error": "Expecting property name enclosed in double quotes (line 1, column 2)"}
```

A valid text returns `{"valid": true, "error": null}`.

### Format and minify

```bash
curl -X POST http://localhost:8000/format \
  -H 'Content-Type: application/json' \
  -d '{"value": {"b": 1, "a": [1, 2]}, "indent": 2}'
```

```json
{"result": "{\n  \"b\": 1,\n  \"a\": [\n    1,\n    2\n  ]\n}"}
```

`/minify` with the same value returns `{"result": "{\"b\":1,\"a\":[1,2]}"}`.
`indent` defaults to 2 (allowed 0–8).

### Generate types

```bash
curl -X POST http://localhost:8000/to-typescript \
  -H 'Content-Type: application/json' \
  -d '{"name": "User", "value": {"name": "Yoga", "age": 30, "admin": true, "tags": ["a"], "address": {"city": "Jakarta", "zip": "12345"}}}'
```

```json
{
  "result": "export interface UserAddress {\n  city: string;\n  zip: string;\n}\n\nexport interface User {\n  name: string;\n  age: number;\n  admin: boolean;\n  tags: string[];\n  address: UserAddress;\n}"
}
```

Rendered, that is:

```ts
export interface UserAddress {
  city: string;
  zip: string;
}

export interface User {
  name: string;
  age: number;
  admin: boolean;
  tags: string[];
  address: UserAddress;
}
```

`/to-python` with the same input generates matching `@dataclass` classes
(`UserAddress` first, then `User` with fields `name: str`, `age: int`,
`admin: bool`, `tags: List[str]`, `address: UserAddress`), including the
`dataclasses` / `typing` imports. Nested objects become nested types;
arrays take the type of their first element. `name` defaults to `Root`.

### Diff

```bash
curl -X POST http://localhost:8000/diff \
  -H 'Content-Type: application/json' \
  -d '{"a": {"name": "a", "age": 30}, "b": {"name": "b", "age": 31}}'
```

```json
{
  "differences": [
    {"path": "name", "before": "a", "after": "b"},
    {"path": "age", "before": 30, "after": 31}
  ],
  "count": 2
}
```

Paths use dot notation for objects (`address.city`) and brackets for
arrays (`items[1]`). Added keys report `before: null`, removed keys
report `after: null`. Identical values return `count: 0`.

### Flatten, unflatten, paths

```bash
curl -X POST http://localhost:8000/flatten \
  -H 'Content-Type: application/json' \
  -d '{"value": {"name": "Yoga", "tags": ["a", "b"], "address": {"city": "Bandung", "zip": "40115"}}}'
```

```json
{"result": {"name": "Yoga", "tags[0]": "a", "tags[1]": "b", "address.city": "Bandung", "address.zip": "40115"}}
```

`POST /unflatten` with exactly that flat object returns the original
nested value — flatten/unflatten round-trip losslessly (empty objects
and arrays are kept as leaf values). Both accept an optional
single-character `separator` (default `.`).

```bash
curl -X POST http://localhost:8000/paths \
  -H 'Content-Type: application/json' \
  -d '{"value": {"name": "Yoga", "tags": ["a", "b"], "address": {"city": "Bandung", "zip": "40115"}}}'
```

```json
{"paths": ["name", "tags", "tags[0]", "tags[1]", "address", "address.city", "address.zip"], "count": 7}
```

## Tests

```bash
pip install pytest httpx
pytest
```

## License

MIT — Yoga (yogaad)
