"""Regression checks at the actual API Gateway v2 / Lambda handler boundary."""
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from backend import lambda_handler as gateway
from backend.storage import MemoryStore


def event(body, path="/chat"):
    return {"version":"2.0","routeKey":"POST " + path,"rawPath":path,
            "rawQueryString":"","requestContext":{"stage":"$default","http":{"method":"POST"}},
            "headers":{"content-type":"application/json","origin":"https://example.invalid"},
            "isBase64Encoded":False,"body":body}


class Validation(unittest.TestCase):
    def invoke(self, request, status):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = gateway.handler(request, None)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(result["statusCode"],status)
        self.assertIs(result["isBase64Encoded"],False)
        self.assertEqual(result["headers"]["cache-control"],"no-store")
        self.assertEqual(result["headers"]["content-type"],"application/json; charset=utf-8")
        self.assertEqual(result["headers"]["x-content-type-options"],"nosniff")
        self.assertIsInstance(result["body"],str)
        return json.loads(result["body"])

    def test_bad_inputs_never_start_dependencies(self):
        requests = [event(json.dumps({"message":text})) for text in ("", " ", "\t\n  ", "\u2003", "z"*501)]
        requests.extend([event('{"message":'),event('{"message":null}'),event('{"rating":"up"}',"/feedback"),
                         event(b64encode(b'{"message":" "}').decode()) | {"isBase64Encoded":True},
                         event('{}') | {"version":"1.0"}])
        with patch.object(gateway, "engine") as engine, patch.object(gateway, "store") as store:
            for request in requests:
                self.assertEqual(self.invoke(request,400),{"error":"invalid_request"})
            self.assertEqual(engine.call_count,0)
            self.assertEqual(store.call_count,0)

    def test_exact_smoke_payload_survives_an_unavailable_initialization_budget(self):
        # A runtime deadline can terminate a handler outside its Exception guard.
        class Deadline(BaseException):
            pass
        with patch.object(gateway,"store",side_effect=Deadline):
            self.assertEqual(self.invoke(event('{"message": " "}'),400), {"error":"invalid_request"})

    def test_answers_fallback_and_vote_contract(self):
        db = MemoryStore()
        with patch.object(gateway,"store",return_value=db):
            answer = self.invoke(event('{"message":"How much is shipping?"}'),200)
            self.assertEqual(answer["kind"],"answer")
            self.assertIn("₹1,500",answer["reply"])
            self.assertRegex(answer["responseId"],r"^[a-f0-9]{32}$")
            question = "Where is my food delivery?"
            reply = self.invoke(event(json.dumps({"message":question})),200)
            self.assertEqual(reply["kind"],"fallback")
            self.assertNotIn(question, str(db.items))
            vote = event(json.dumps({"responseId":answer["responseId"],"rating":"up"}),"/feedback")
            with patch.object(gateway,"engine") as engine:
                self.assertEqual(self.invoke(vote,200),{"accepted":True})
                self.assertEqual(self.invoke(vote,409),{"error":"feedback_unavailable"})
                engine.assert_not_called()

    def test_store_failure_never_leaks_details(self):
        with patch.object(gateway,"store",side_effect=RuntimeError("private-test-canary")):
            answer = self.invoke(event('{"message":"How much is shipping?"}'),200)
            self.assertIsNone(answer["responseId"])
            self.assertNotIn("private-test-canary",str(answer))
            vote = event(json.dumps({"responseId":"a"*32,"rating":"up"}),"/feedback")
            self.assertEqual(self.invoke(vote,503),{"error":"service_unavailable"})
