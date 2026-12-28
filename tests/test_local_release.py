"""Offline integration gates. Known training examples are wiring checks only."""
import json
from unittest import TestCase
from unittest.mock import patch

from backend.api import Service
from backend.benchmark import running, request
from backend.lambda_handler import dispatch
from backend.storage import MemoryStore
from cloudassist.assistant import load

HEADERS = {"Content-Type": "application/json"}
FACTS = {
    "delivery_time": ("3–7 business days after dispatch", "India"),
    "shipping_cost": ("₹79", "₹1,500"),
    "shipping_regions": ("India only",),
    "delayed_delivery": ("3–7 business days after dispatch",),
    "return_eligibility": ("Unused", "14 days of delivery"),
    "start_return": ("14 days of delivery",),
    "exchange": ("14-day",),
    "refund_time": ("5–7 business days after refund approval",),
    "payment_methods": ("cards and UPI in INR", "Cash on delivery isn’t available"),
    "business_hours": ("Monday–Friday", "9 am–6 pm IST"),
    "contact": ("help@foldwell.example", "fictional, unmonitored"),
}


class LocalRelease(TestCase):
    def test_transport_parity_and_policy(self):
        cases = {label: rows[0] for label, rows in load("training.json").items()}
        self.assertEqual(len(cases), 22)
        cases.update(clarify="My parcel", fallback="Where is my food delivery?")
        with running(throttle=False) as server:
            adapter = Service(server.service.engine, MemoryStore(), lambda: 100000)
            for label, message in cases.items():
                with self.subTest(label=label):
                    body = json.dumps({"message": message})
                    status, headers, data = request(server.server_port, "/chat", body, HEADERS)
                    event = dict(version="2.0", rawPath="/chat", routeKey="POST /chat",
                                 requestContext={"http": {"method": "POST"}}, headers=HEADERS, body=body)
                    other = dispatch(event, adapter)
                    self.assertEqual((status, other.status), (200, 200))
                    for name, value in other.headers().items():
                        self.assertEqual(headers[name], value)
                    for reply in (data, other.data):
                        self.assertRegex(reply.pop("responseId"), "^[0-9a-f]{32}$")
                        self.assertEqual(set(reply), {"kind", "reply", "suggestions"})
                    self.assertEqual(data, other.data)
                    self.assertEqual(data["suggestions"], [])
                    self.assertEqual(data["kind"], label if label in ("clarify", "fallback") else "answer")
                    self.assertEqual(data["reply"], server.service.engine.replies[label])
                    for phrase in FACTS.get(label, ()):
                        self.assertIn(phrase, data["reply"])
            self.assertEqual(len(adapter.store.items), len(cases))
            for row in adapter.store.items.values():
                self.assertEqual(set(row), {"day", "kind", "responseId", "expiresAt"})
                self.assertEqual(row["expiresAt"], 100000 + 604800)

    def test_independent_limits_and_refill(self):
        with running() as server, patch("backend.local.monotonic", return_value=100.0) as now:
            def chat():
                return request(server.server_port, "/chat", b'{"message":"Hello"}', HEADERS)

            def vote(receipt):
                body = json.dumps({"responseId": receipt, "rating": "up"})
                return request(server.server_port, "/feedback", body, HEADERS)[0]

            def health():
                return request(server.server_port, "/health", method="GET")[0]

            responses = [chat() for _ in range(5)]
            self.assertEqual([r[0] for r in responses], [200]*4 + [429])
            self.assertEqual(responses[-1][2], {"error": "rate_limited"})
            self.assertEqual(len(server.service.store.items), 4)
            keys = [r[2]["responseId"] for r in responses[:4]]
            self.assertEqual([vote(k) for k in keys[:3]], [200, 200, 429])
            self.assertNotIn("rating", server.service.store.items[keys[2]])
            self.assertEqual([health() for _ in range(3)], [200, 200, 429])
            now.return_value += .5
            self.assertEqual([chat()[0], vote(keys[2]), health()], [200, 429, 429])
            now.return_value += .5
            self.assertEqual([vote(keys[2]), health()], [200, 200])
            now.return_value += 1
            self.assertEqual(vote(keys[2]), 409)
