# Architecture and request lifecycle

[System diagram](../README.md#architecture) · [Security boundaries](../SECURITY.md) · [Test evidence](VERIFICATION.md)

## One request, two paths to the cloud

1. CloudFront serves built React files from the `site/` prefix of a private S3 bucket. Origin Access Control signs requests. The browser never needs S3 credentials. The Lambda archive lives outside the site prefix.
2. A chat submission goes from the browser directly to a regional API Gateway HTTP API. The API integrates with a published Lambda version. Both the website FAQ and the reply templates read the same [policy values](../cloudassist/data/policies.json).
3. The [adapter](../backend/lambda_handler.py) validates the HTTP API v2 event, headers, route and encoding. The [service](../backend/api.py) checks media type, JSON shape and content before resolving the model or database client. Invalid requests avoid expensive SDK initialization.
4. The model loads once per warm Python process. It retrieves a policy, requests clarification or returns a scope reminder. It processes only the current message. The transcript stays in the open browser tab.
5. The backend attempts one conditional receipt write. On a storage outage, a valid reply can carry `responseId: null`. The UI omits rating controls for that reply. A vote updates a single unexpired receipt only if no rating exists.

The local server binds to `127.0.0.1:8787`. Vite strips `/api` and proxies to the same service code. Local receipts are held in memory, capped at 4,096 entries and lost on restart. The packaged Lambda uses the AWS runtime SDK with a scoped execution role.

## HTTP contract

Use UTF-8 JSON with `Content-Type: application/json` for POST requests. Query strings and extra JSON fields are rejected. The service caps request bodies at 4,096 bytes. Chat accepts 1–500 characters after trimming, subject to normalization and character checks.

| Route | Request | Expected behavior |
| --- | --- | --- |
| `GET /health` | No body | 200 with `{"status":"ok"}` when the model loads. This does not test a receipt write. |
| `POST /chat` | `{"message":"How much is shipping?"}` | 200 with `kind`, `reply`, `suggestions` and `responseId`. Kinds are `answer`, `clarify` and `fallback`. |
| `POST /feedback` | `responseId` from chat and `rating` of `up` or `down` | 200 with `{"accepted":true}`. Missing, expired or already rated receipts share a 409 response. |

Invalid JSON, blank messages or bad fields return 400. Oversized bodies return 413 and unsupported media types return 415. Throttling can return 429. A dependency outage may return 503. API Gateway may reject a request before Lambda sees it. The UI offers manual retries for transient errors and never automatically replays a vote.

## Receipt data

| Field | Meaning |
| --- | --- |
| `responseId` | Random 128-bit value encoded as 32 lowercase hexadecimal characters, used as the partition key |
| `kind` | Answer, clarification or fallback |
| `day` | UTC date of the interaction |
| `expiresAt` | Unix timestamp seven days after creation |
| `rating` | Optional up/down rating added once by conditional update |

This design can measure responses and ratings. It cannot identify unique people, reconstruct conversations or establish why a user downvoted an answer. There is no automatic training on submitted text or feedback.
