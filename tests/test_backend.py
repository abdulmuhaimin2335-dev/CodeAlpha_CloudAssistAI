"""Offline API, storage, Lambda proxy and real loopback contract tests."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cloudassist import Assistant
from backend import lambda_handler as gateway
from backend.api import Service, TTL
from backend.benchmark import request, running
from backend.storage import MemoryStore, Conflict, DynamoStore, Unavailable

JSON = "application/json"
SENTINEL = "private-canary-8841"


def encode(data):
    return json.dumps(data, ensure_ascii=False).encode()


def event(path="/chat", method="POST", body=None):
    return {"version":"2.0", "routeKey": f"{method} {path}", "rawPath":path,
            "requestContext":{"http":{"method":method}},
            "headers":{"content-type": JSON}, "body":body, "isBase64Encoded":False}


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bot = Assistant()

    def setUp(self):
        self.now = 1704067200
        self.db = MemoryStore()
        self.api = Service(self.bot, self.db, lambda: self.now)

    def chat(self, message="What is your return policy?"):
        return self.api.handle("POST", "/chat", encode({"message":message}), JSON)

    def vote(self, key, rating="up"):
        return self.api.handle("POST", "/feedback", encode({"responseId":key, "rating":rating}), JSON)

    def test_routes(self):
        self.assertEqual(self.api.handle("GET","/health").data, {"status":"ok"})
        self.assertFalse(self.db.items)
        self.assertEqual(self.api.handle("GET","/health",b"{}").status,400)
        self.assertEqual(self.api.handle("GET","/health",query=True).status,400)
        self.assertEqual(self.api.handle("GET","/admin").status,404)
        self.assertEqual(self.api.handle("GET","/chat").status,405)
        self.assertEqual(self.api.handle("GET","/feedback").status,405)
        self.assertEqual(self.api.handle("POST","/feedback",b"{}","text/plain").status,415)
        self.assertEqual(self.api.handle("POST","/chat",b"x"*4097,JSON).status,413)
        self.assertEqual(self.api.handle("POST","/chat",b" "*4096,JSON).status,400)
        self.assertEqual(self.api.handle("POST","/chat",b'{"message":"Hi"}',
                                         "Application/JSON; charset=UTF-8").status,200)

    def test_invalid_chat_json(self):
        bodies = [b"", b"\xff", b"null", b"42", b"NaN", b'"text"', b"[]", b"{}",
                  b'{"message":"one","message":"two"}', b'{"message":"\\ud800"}',
                  b'{"message":"one","role":"admin"}', b"["*1700 + b"]"*1700]
        for raw in bodies:
            self.assertEqual(self.api.handle("POST","/chat",raw,JSON).status,400)
        for bad in (True, 42, None, {}, [], "", " ", "\x00", "a"*501, "ß"*251, "a\u200bb"):
            self.assertEqual(self.chat(bad).status,400)
        self.assertFalse(self.db.items)
        self.assertEqual(self.chat("  "+"x"*500+"   ").status,200)

    def test_safe_replies(self):
        for text,kind in (("How much is shipping?","answer"),("My parcel","clarify"),
                          ("Where is my food delivery?","fallback")):
            reply = self.chat(text)
            self.assertEqual(reply.status,200)
            self.assertEqual(set(reply.data),{"kind","reply","suggestions","responseId"})
            self.assertEqual(reply.data["kind"],kind)
            self.assertEqual(reply.data["suggestions"],[])
            self.assertIn(reply.data["reply"],self.bot.replies.values())
            self.assertEqual(reply.headers()["cache-control"],"no-store")
            self.assertRegex(reply.data["responseId"],r"^[a-f0-9]{32}$")
        self.assertEqual(len(self.db.items),3)

    def test_minimal_storage_and_no_echo(self):
        record = self.chat(SENTINEL)
        key = record.data["responseId"]
        self.assertNotIn(SENTINEL,record.body())
        self.assertEqual(self.db.items[key],dict(responseId=key,kind=record.data["kind"],
                                                day="2024-01-01",expiresAt=self.now+604800))
        self.assertEqual(self.vote(key,"down").data,{"accepted":True})
        self.assertEqual(self.db.items[key]["rating"],"down")
        self.assertNotIn(SENTINEL,str(self.db.items))

    def test_errors_are_indistinguishable(self):
        key = self.chat().data["responseId"]
        self.now += TTL
        expired = self.vote(key)
        self.assertEqual(expired.status,409)
        self.assertEqual(self.vote("0"*32),expired)
        fresh = self.chat().data["responseId"]
        self.assertEqual(self.vote(fresh).status,200)
        self.assertEqual(self.vote(fresh,"down"),expired)
        self.assertEqual(self.db.items[fresh]["rating"],"up")

    def test_invalid_vote(self):
        key = self.chat().data["responseId"]
        for bad in ("Up","",1,True,None,{},[], "up "):
            self.assertEqual(self.vote(key,bad).status,400)
        for bad in ("","e"*31, "A"*32, "a"*33, "0"*32+"\n",None):
            self.assertEqual(self.vote(bad).status,400)
        for bad in (b"{}", b'{"responseId":"x","rating":"up","rating":"down"}',
                    encode({"responseId":key,"rating":"up","message":SENTINEL})):
            self.assertEqual(self.api.handle("POST","/feedback",bad,JSON).status,400)
        self.assertNotIn("rating",self.db.items[key])

    def test_one_concurrent_winner(self):
        key = self.chat().data["responseId"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            codes = list(pool.map(lambda _:self.vote(key).status,range(16)))
        self.assertEqual(codes.count(200),1)
        self.assertEqual(codes.count(409),15)

    def test_collision_and_capacity(self):
        self.api.store = MemoryStore(1)
        with patch("backend.api.secrets.token_hex",return_value="1"*32):
            first = self.chat().data["responseId"]
            self.assertIsNone(self.chat().data["responseId"])
        self.chat()
        self.assertEqual(self.vote(first).status,409)

    def test_outages(self):
        self.api.engine = None
        self.assertEqual(self.api.handle("GET","/health").status,503)
        self.assertEqual(self.chat().status,503)
        self.api.engine = self.bot
        self.api.store = None
        self.assertIsNone(self.chat().data["responseId"])
        self.assertEqual(self.vote("a"*32).status,503)
        self.api.engine = Mock()
        self.api.engine.answer.side_effect = RuntimeError(SENTINEL)
        result = self.chat()
        self.assertEqual(result.status,500)
        self.assertNotIn(SENTINEL,result.body())

    def test_dynamo_requests(self):
        client = Mock()
        client.exceptions = SimpleNamespace(ConditionalCheckFailedException=Conflict)
        self.api.store = DynamoStore(client,"offline")
        key = self.chat(SENTINEL).data["responseId"]
        fields = client.put_item.call_args.kwargs
        self.assertEqual(fields["ConditionExpression"],"attribute_not_exists(responseId)")
        self.assertEqual(set(fields["Item"]),{"responseId","day","expiresAt","kind"})
        self.assertEqual(fields["Item"]["expiresAt"],{"N":str(self.now+TTL)})
        self.assertNotIn(SENTINEL,str(fields))
        self.assertEqual(self.vote(key).status,200)
        update = client.update_item.call_args.kwargs
        self.assertEqual(update["Key"],{"responseId":{"S":key}})
        self.assertEqual(update["ConditionExpression"],"attribute_exists(responseId) AND "
                         "attribute_not_exists(#rating) AND expiresAt > :now")
        self.assertEqual(update["ExpressionAttributeValues"][":now"],{"N":str(self.now)})
        self.assertEqual(update["UpdateExpression"],"SET #rating = :value")
        client.update_item.side_effect = Conflict()
        self.assertEqual(self.vote(key).status,409)
        client.put_item.side_effect = RuntimeError(SENTINEL)
        client.update_item.side_effect = RuntimeError(SENTINEL)
        self.assertIsNone(self.chat().data["responseId"])
        self.assertEqual(self.vote(key).status,503)
        self.assertFalse(client.get_item.called or client.scan.called)

    def test_lambda_event(self):
        body = encode({"message":"How much is shipping?"})
        data = event(body=b64encode(body).decode())
        data["isBase64Encoded"] = True
        self.assertEqual(gateway.dispatch(data,self.api).status,200)
        for kwargs,status in (({"body":"??"},400),({"version":"1.0"},400),
                              ({"routeKey":"$default"},404),({"rawQueryString":"id=1"},400),
                              ({"body":b64encode(b"x"*4097).decode()},413),
                              ({"body":"A"*6000},413),({"isBase64Encoded":1},400),
                              ({"headers":{"Content-Type":JSON,"content-type":JSON}},400)):
            self.assertEqual(gateway.dispatch(data|kwargs,self.api).status,status)
        self.assertEqual(gateway.dispatch(None,self.api).status,400)

    def test_lambda_end_to_end(self):
        with patch.object(gateway,"engine",return_value=self.bot), patch.object(
                gateway,"store",return_value=self.db) as storage:
            health = gateway.handler(event("/health","GET"),None)
            self.assertEqual(health["statusCode"],200)
            storage.assert_not_called()
            out = gateway.handler(event(body=json.dumps({"message":SENTINEL})),None)
            self.assertEqual(out["statusCode"],200)
            self.assertNotIn(SENTINEL,str(out))
            key = json.loads(out["body"])["responseId"]
            vote = event("/feedback",body=json.dumps({"responseId":key,"rating":"down"}))
            self.assertEqual(gateway.handler(vote,None)["statusCode"],200)
            self.assertEqual(gateway.handler(vote,None)["statusCode"],409)
            storage.side_effect = RuntimeError(SENTINEL)
            self.assertEqual(gateway.handler(vote,None)["statusCode"],503)

    def test_real_http_and_privacy(self):
        logs = StringIO()
        with redirect_stdout(logs), redirect_stderr(logs), running() as server:
            h = {"Content-Type":JSON}
            port = server.server_port
            self.assertEqual(request(port,"/health",method="GET")[0],200)
            status,headers,data = request(port,"/chat",encode({"message":SENTINEL}),h)
            self.assertEqual(status,200)
            self.assertEqual(headers["cache-control"],"no-store")
            self.assertNotIn("Access-Control-Allow-Origin",headers)
            self.assertEqual(request(port,"/chat",b"{}",h|{"Host":"example.com"})[0],400)
            self.assertEqual(request(port,"/chat",b"{}",h|{"Origin":"https://example.com"})[0],400)
            self.assertEqual(request(port,"/chat",b"x"*4097,h)[0],413)
            self.assertEqual(request(port,"/chat?"+SENTINEL,b"{}",h)[0],400)
            self.assertEqual(request(port,"/"+SENTINEL,b"{}",h)[0],404)
            vote = encode({"responseId":data["responseId"],"rating":"up"})
            self.assertEqual(request(port,"/feedback",vote,h)[0],200)
            self.assertEqual(request(port,"/feedback",vote,h)[0],409)
            self.assertNotIn(SENTINEL,str(server.service.store.items))
            with patch("backend.local.monotonic",return_value=1000):
                server.buckets.clear()
                self.assertEqual([request(port,"/health",method="GET")[0] for _ in range(3)],
                                 [200,200,429])
                self.assertTrue(server.allowed("/health",1001))
        self.assertEqual(logs.getvalue(),"")
