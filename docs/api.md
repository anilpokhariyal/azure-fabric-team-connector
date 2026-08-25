# API documentation

## `POST /api/token`

Get a **user** Fabric/Power BI access token for `/api/chat` (Eventhouse needs user identity, not SPN).

Auth: function key (`x-functions-key` or `?code=`).

### Mode 1 — device-code login (Postman / curl)

1. Start (empty body):

```bash
curl -s -X POST "https://$HOST/api/token?code=$FUNCTION_KEY" \
  -H 'Content-Type: application/json' -d '{}'
```

Response includes `user_code`, `verification_uri`, and `flow`. Open the URI, enter the code, sign in.

2. Poll until `status` is `ready` (HTTP 202 while pending):

```bash
curl -s -X POST "https://$HOST/api/token?code=$FUNCTION_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"flow": <paste flow object from step 1>}'
```

3. Use `access_token` on `/api/chat` as `Authorization: Bearer …`.

Entra app (`MICROSOFT_APP_ID`) must allow **public client flows**, with Power BI/Fabric delegated permissions consented.

### Mode 2 — OBO exchange

If you already have a user assertion (e.g. Teams token):

```http
POST /api/token
Authorization: Bearer <user-assertion>
```

Returns `{ "status":"ready", "access_token":"..." }` for Fabric/Power BI.

---

## `POST /api/chat`

Ask the published Fabric Data Agent a natural-language question.

### Auth

Azure Functions **function key** (default):

- Header: `x-functions-key: <key>`
- Or query: `?code=<key>`

Plus **user** Fabric token (required for Eventhouse):

- Header: `Authorization: Bearer <access_token from /api/token>`

### Request

```http
POST /api/chat HTTP/1.1
Host: <function-host>
Content-Type: application/json
x-functions-key: <key>
Authorization: Bearer <user-fabric-token>
x-ms-correlation-id: optional-client-correlation-id

{
  "question": "Show me total sales last month"
}
```

| Field | Rules |
|-------|--------|
| `question` | Required string; trimmed; non-empty; max length from `CHAT_MAX_QUESTION_LENGTH` (default 2000) |

### Success `200`

```json
{
  "success": true,
  "answer": "Total sales last month were $1,234,567.",
  "request_id": "uuid",
  "correlation_id": "uuid",
  "execution_ms": 1842
}
```

### Errors

| Status | `code` | When |
|--------|--------|------|
| 400 | `validation_error` | Empty body, bad JSON, empty/too-long question |
| 401 | `auth_error` | Token acquisition failure |
| 429 | `rate_limit` | Client exceeded RPM |
| 502 | `fabric_agent_error` | Agent / MCP failure |
| 504 | `fabric_agent_error` | Timeout |
| 500 | `internal_error` | Unexpected |

```json
{
  "success": false,
  "error": "question exceeds max length of 2000 characters",
  "code": "validation_error",
  "request_id": "uuid",
  "correlation_id": "uuid"
}
```

### `OPTIONS /api/chat`

CORS preflight → `204` with allow headers.

### curl example

```bash
TOKEN=...   # from /api/token
curl -s -X POST "https://$HOST/api/chat?code=$FUNCTION_KEY" \
  -H 'Content-Type: application/json' \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"question":"Show me total sales last month"}'
```
