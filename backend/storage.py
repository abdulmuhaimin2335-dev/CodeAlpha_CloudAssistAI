"""Anonymous metrics only. Neither adapter accepts a conversation object."""
from collections import OrderedDict
from dataclasses import asdict, dataclass
from threading import Lock
from typing import Protocol


class Conflict(Exception):
    """Unavailable, expired, already rated or colliding receipt."""


class Unavailable(Exception):
    """A dependency could not complete a write."""


@dataclass(frozen=True, slots=True)
class Receipt:
    responseId: str
    day: str
    kind: str
    expiresAt: int


class Store(Protocol):
    def create(self, receipt: Receipt) -> None: ...
    def vote(self, key: str, rating: str, now: int) -> None: ...


class MemoryStore:
    """Bound the local simulator. Restarting clears all receipts."""
    def __init__(self, limit: int = 4096):
        self.items = OrderedDict()
        self.limit = limit
        self.lock = Lock()

    def create(self, receipt: Receipt) -> None:
        with self.lock:
            if receipt.responseId in self.items:
                raise Conflict
            if len(self.items) >= self.limit:
                self.items.popitem(last=False)
            self.items[receipt.responseId] = asdict(receipt)

    def vote(self, key: str, rating: str, now: int) -> None:
        with self.lock:
            row = self.items.get(key)
            if not row or row["expiresAt"] <= now or "rating" in row:
                raise Conflict
            row["rating"] = rating


class DynamoStore:
    """Low-level SDK client. Only conditional PutItem and UpdateItem are required."""
    def __init__(self, client, table: str):
        self.client, self.table = client, table

    def _write(self, operation, **kwargs):
        try:
            operation(TableName=self.table, **kwargs)
        except self.client.exceptions.ConditionalCheckFailedException:
            raise Conflict from None
        except Exception:
            raise Unavailable from None

    def create(self, receipt: Receipt) -> None:
        self._write(self.client.put_item, Item={
            "responseId": {"S": receipt.responseId},
            "kind": {"S": receipt.kind},
            "day": {"S": receipt.day},
            "expiresAt": {"N": str(receipt.expiresAt)},
        }, ConditionExpression="attribute_not_exists(responseId)")

    def vote(self, key: str, rating: str, now: int) -> None:
        self._write(self.client.update_item, Key={"responseId": {"S": key}},
                    UpdateExpression="SET #rating = :value",
                    ConditionExpression=("attribute_exists(responseId) AND "
                                         "attribute_not_exists(#rating) AND expiresAt > :now"),
                    ExpressionAttributeNames={"#rating": "rating"},
                    ExpressionAttributeValues={":value": {"S": rating}, ":now": {"N": str(now)}})
