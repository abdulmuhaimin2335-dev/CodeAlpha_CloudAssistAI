"""Shared, stateless request contract. No raw body, header or exception logging."""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
import secrets
import time
import unicodedata
from typing import Callable

from cloudassist import Assistant
from .storage import Conflict, Receipt, Store, Unavailable

MAX_BODY = 4096
TTL = 7 * 86400
ROUTES = {"/health": "GET", "/chat": "POST", "/feedback": "POST"}
JSON_TYPE = re.compile(r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?', re.I)
ERRORS = {400: "invalid_request", 404: "not_found", 405: "method_not_allowed",
          409: "feedback_unavailable", 413: "body_too_large", 415: "unsupported_media_type",
          429: "rate_limited", 500: "internal_error", 503: "service_unavailable"}


@dataclass(frozen=True)
class Response:
    status: int
    data: dict

    def headers(self) -> dict[str, str]:
        return {"content-type": "application/json; charset=utf-8", "cache-control": "no-store",
                "x-content-type-options": "nosniff"}

    def body(self) -> str:
        return json.dumps(self.data, separators=(",", ":"), ensure_ascii=False)


def error(code: int) -> Response:
    return Response(code, {"error": ERRORS[code]})


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def parse(body: bytes, fields: set[str]) -> dict:
    data = json.loads(body.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(data, dict) or set(data) != fields or not all(isinstance(x, str) for x in data.values()):
        raise ValueError
    for value in data.values():
        if any(unicodedata.category(c) in {"Cc", "Cs", "Cf"} and c not in "\t\n\r" for c in value):
            raise ValueError
    return data


class Service:
    def __init__(self, engine: Assistant | None, store: Store | None,
                 clock: Callable[[], float] = time.time):
        self.engine, self.store, self.clock = engine, store, clock

    def handle(self, method: str, path: str, body: bytes = b"", media: str = "",
               query: bool = False) -> Response:
        try:
            if path not in ROUTES:
                return error(404)
            if method != ROUTES[path]:
                return error(405)
            if len(body) > MAX_BODY:
                return error(413)
            if query:
                return error(400)
            if path == "/health":
                if body:
                    return error(400)
                return Response(200, {"status": "ok"}) if self.engine is not None else error(503)
            if not JSON_TYPE.fullmatch(media.strip()):
                return error(415)
            try:
                if path == "/chat":
                    text = parse(body, {"message"})["message"].strip()
                    if not 1 <= len(text) <= 500:
                        return error(400)
                else:
                    fields = parse(body, {"responseId", "rating"})
                    if (not re.fullmatch("[a-f0-9]{32}", fields["responseId"])
                            or fields["rating"] not in {"up", "down"}):
                        return error(400)
            except (ValueError, RecursionError):
                return error(400)
            if path == "/chat":
                return self._chat(text)
            if self.store is None:
                return error(503)
            self.store.vote(fields["responseId"], fields["rating"], int(self.clock()))
            return Response(200, {"accepted": True})
        except Conflict:
            return error(409)
        except Unavailable:
            return error(503)
        except Exception:
            return error(500)

    def _chat(self, text: str) -> Response:
        if self.engine is None:
            return error(503)
        try:
            answer = self.engine.answer(text)
        except ValueError:  # Normalized length or character validation in the frozen engine
            return error(400)
        if answer.kind not in {"answer", "fallback", "clarify"}:
            return error(500)
        key = None
        if self.store is not None:
            now = int(self.clock())
            token = secrets.token_hex(16)
            day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
            try:
                self.store.create(Receipt(token, day, answer.kind, now + TTL))
                key = token
            except (Conflict, Unavailable):
                pass  # A metrics outage must not suppress a valid answer.
        return Response(200, {"reply": answer.reply, "kind": answer.kind,
                              "suggestions": [], "responseId": key})
