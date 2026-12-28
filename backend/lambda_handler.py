"""AWS HTTP API payload v2.0 adapter. No AWS calls on import."""
from base64 import b64decode
from functools import cached_property, lru_cache
import os
import re
import time

from cloudassist import Assistant
from .api import MAX_BODY, Response, Service, error
from .storage import DynamoStore


@lru_cache(maxsize=1)
def engine():
    return Assistant()


@lru_cache(maxsize=1)
def store():
    table = os.environ.get("INTERACTIONS_TABLE", "")
    if not re.fullmatch("[A-Za-z0-9_.-]{3,255}", table):
        return None
    import boto3
    from botocore.config import Config

    client = boto3.client("dynamodb", config=Config(connect_timeout=.5, read_timeout=1,
                                                   retries={"total_max_attempts": 1}))
    return DynamoStore(client, table)


def dispatch(event: dict, service: Service) -> Response:
    try:
        if event["version"] != "2.0":
            return error(400)
        method = event["requestContext"]["http"]["method"]
        path = event["rawPath"]
        if not isinstance(path, str) or not isinstance(method, str):
            return error(400)
        if event["routeKey"] != f"{method} {path}":
            return error(404)
        headers = event.get("headers") or {}
        if not isinstance(headers, dict) or not all(isinstance(k,str) and isinstance(v,str)
                                                    for k,v in headers.items()):
            return error(400)
        lower = {k.lower(): v for k,v in headers.items()}
        if len(lower) != len(headers) or "content-encoding" in lower:
            return error(400)
        raw = event.get("body")
        if raw is None:
            raw = ""
        encoded = event.get("isBase64Encoded", False)
        if not isinstance(raw, str) or type(encoded) is not bool:
            return error(400)
        if len(raw) > 4*((MAX_BODY+2)//3):
            return error(413)
        body = b64decode(raw, validate=True) if encoded else raw.encode("utf8")
        return service.handle(method, path, body, lower.get("content-type", ""),
                              bool(event.get("rawQueryString") or event.get("queryStringParameters")))
    except (ValueError, TypeError, AttributeError, KeyError):
        return error(400)


class LambdaService(Service):
    """Resolve warm caches only when a validated request needs them."""

    def __init__(self):
        # Service normally receives concrete dependencies from the local server.
        # Here the request owns only its clock and lazy references, never a body.
        self.clock = time.time

    @cached_property
    def engine(self):
        try:
            return engine()
        except Exception:
            return None

    @cached_property
    def store(self):
        try:
            return store()
        except Exception:
            return None


def handler(event, context):
    try:
        result = dispatch(event, LambdaService())
    except Exception:
        result = error(500)
    return {"statusCode": result.status, "headers": result.headers(),
            "body": result.body(), "isBase64Encoded": False}
