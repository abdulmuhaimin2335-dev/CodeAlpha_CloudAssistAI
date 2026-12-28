"""Offline HTTP benchmark. Fixed ephemeral loopback target, no external URL option."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from math import ceil
from statistics import median
from threading import Thread
from time import perf_counter_ns

from .local import LocalServer


@contextmanager
def running(throttle=True):
    with LocalServer(0, throttle=throttle) as server:
        thread = Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def request(port, path, body=None, headers=None, method="POST"):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, body, headers or {})
        result = connection.getresponse()
        return result.status, result.headers, json.loads(result.read())
    finally:
        connection.close()


def benchmark():
    start = perf_counter_ns()
    with running(throttle=False) as server:
        startup = (perf_counter_ns()-start)/1e6
        times, failures = [], 0
        messages = ["What is your return policy?", "How much is shipping?",
                    "Where is my food delivery?", "My parcel", "Z"*500]
        for i in range(210):
            body = json.dumps({"message": messages[i % len(messages)]}).encode()
            start = perf_counter_ns()
            code, headers, data = request(server.server_port, "/chat", body,
                                          {"Content-Type":"application/json"})
            duration = (perf_counter_ns()-start)/1e6
            failures += int(code != 200 or not data.get("reply") or not data.get("responseId"))
            if i >= 10:
                times.append(duration)
        times.sort()
        return dict(calls=len(times), warmups=10, errors=failures, startup_ms=startup,
                    median_ms=median(times), p95_ms=times[ceil(.95*len(times))-1],
                    p99_ms=times[ceil(.99*len(times))-1], maximum_ms=max(times))


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
