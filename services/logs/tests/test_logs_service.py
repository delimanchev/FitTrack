"""Integration tests for the Logs Service.

The tests start the service with `dotnet run`. They need a separate PostgreSQL
database (LOGS_TEST_DATABASE_URL) and a separate RabbitMQ with the management API
(LOGS_TEST_RABBITMQ_URL, LOGS_TEST_RABBITMQ_API). They empty both.
Only the Python standard library is used.
"""
import base64
import hashlib
import hmac
import json
import os
import socket
import subprocess
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

PROJECT = Path(__file__).resolve().parent.parent
JWT_SECRET = "test-secret-that-is-at-least-32-bytes-long"
ISSUER, AUDIENCE = "fittrack-test", "fittrack-test-api"
QUEUE = "/api/queues/%2F/fittrack.logging"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(role, expires_in=600):
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(json.dumps({
        "sub": str(uuid.uuid4()), "role": role, "iss": ISSUER, "aud": AUDIENCE, "exp": int(time.time()) + expires_in,
    }).encode())
    signature = hmac.new(JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{b64(signature)}"


def call(method, url, token=None, body=None, authorization=None):
    request = urllib.request.Request(url, method=method)
    if token:
        authorization = f"Bearer {token}"
    if authorization:
        request.add_header("Authorization", authorization)
    if body is not None:
        request.data = json.dumps(body).encode()
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw) if raw else None
        except ValueError:
            return error.code, None


def log(**changes):
    return {
        "timestamp": "2026-12-13T16:26:04.797Z", "type": "INFO", "url": "http://workout:8080/api/workouts",
        "correlationId": "sled-1", "application": "workout", "message": "GET 200 (3 ms)", **changes,
    }


def start_service(database, rabbit_url):
    base = f"http://127.0.0.1:{free_port()}"
    env = {
        **os.environ, "ASPNETCORE_URLS": base, "DATABASE_URL": database, "RABBITMQ_URL": rabbit_url,
        "JWT_SECRET": JWT_SECRET, "JWT_ISSUER": ISSUER, "JWT_AUDIENCE": AUDIENCE,
    }
    process = subprocess.Popen(
        ["dotnet", "run", "--project", str(PROJECT), "--no-launch-profile"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    for _ in range(120):
        try:
            if call("GET", base + "/health")[0] == 200:
                return process, base
        except OSError:
            pass
        time.sleep(1)
    process.terminate()
    raise RuntimeError("Logs Service did not start")


class LogsServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = os.environ.get("LOGS_TEST_DATABASE_URL")
        rabbit_url = os.environ.get("LOGS_TEST_RABBITMQ_URL")
        cls.rabbit_api = os.environ.get("LOGS_TEST_RABBITMQ_API")
        if not (cls.database and rabbit_url and cls.rabbit_api):
            raise unittest.SkipTest("LOGS_TEST_DATABASE_URL, LOGS_TEST_RABBITMQ_URL and LOGS_TEST_RABBITMQ_API are not set")

        credentials = urlsplit(rabbit_url).netloc.rsplit("@", 1)[0]
        cls.rabbit_auth = "Basic " + base64.b64encode(credentials.encode()).decode()
        cls.admin, cls.user = make_token("ADMIN"), make_token("USER")
        # The same names as in compose.yaml.
        cls.rabbit("PUT", "/api/exchanges/%2F/fittrack.logs", {"type": "direct", "durable": True})
        cls.rabbit("PUT", QUEUE, {"durable": True})
        cls.rabbit("POST", "/api/bindings/%2F/e/fittrack.logs/q/fittrack.logging", {"routing_key": "log"})
        cls.process, cls.base = start_service(cls.database, rabbit_url)

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=20)

    @classmethod
    def rabbit(cls, method, path, body=None):
        status, answer = call(method, cls.rabbit_api + path, body=body, authorization=cls.rabbit_auth)
        if status >= 300:
            raise RuntimeError(f"RabbitMQ {method} {path}: {status} {answer}")
        return answer

    def publish(self, payload):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        answer = self.rabbit("POST", "/api/exchanges/%2F/fittrack.logs/publish", {
            "properties": {"delivery_mode": 2}, "routing_key": "log", "payload": text, "payload_encoding": "string"})
        self.assertTrue(answer["routed"])

    def transfer(self):
        return call("POST", self.base + "/logs", self.admin)

    def logs(self, start, end):
        return call("GET", f"{self.base}/logs/{start}/{end}", self.admin)

    def setUp(self):
        self.rabbit("DELETE", QUEUE + "/contents")
        self.assertEqual(call("DELETE", self.base + "/logs", self.admin)[0], 204)

    def test_transfer_moves_all_logs_once(self):
        for number in range(3):
            self.publish(log(message=f"GET 200 ({number} ms)"))
        self.assertEqual(self.logs("2026-12-13", "2026-12-13"), (200, []))
        self.assertEqual(self.transfer(), (200, {"transferred": 3, "skipped": 0}))
        status, stored = self.logs("2026-12-13", "2026-12-13")
        self.assertEqual((status, len(stored)), (200, 3))
        stored[0].pop("id")
        stored[0]["timestamp"] = stored[0]["timestamp"][:23] + "Z"
        self.assertEqual(stored[0], log(message="GET 200 (0 ms)"))
        self.assertEqual(self.transfer(), (200, {"transferred": 0, "skipped": 0}))

    def test_transfer_of_more_than_one_batch(self):
        for _ in range(510):
            self.publish(log())
        self.assertEqual(self.transfer(), (200, {"transferred": 510, "skipped": 0}))
        self.assertEqual(len(self.logs("2026-12-13", "2026-12-13")[1]), 510)

    def test_invalid_messages_do_not_block_the_queue(self):
        for bad in ("not json", "null", "[]", log(type="DEBUG"), log(timestamp="yesterday"), log(url=None),
                    log(correlationId=" "), log(message="a\0b")):
            self.publish(bad)
        self.publish(log())
        self.assertEqual(self.transfer(), (200, {"transferred": 1, "skipped": 8}))
        self.assertEqual(self.transfer(), (200, {"transferred": 0, "skipped": 0}))

    def test_list_includes_both_days(self):
        for time_ in ("2026-12-11T23:59:59.999Z", "2026-12-12T00:00:00.000Z", "2026-12-13T23:59:59.999Z", "2026-12-14T00:00:00.000Z"):
            self.publish(log(timestamp=time_, message=time_))
        self.transfer()
        status, stored = self.logs("2026-12-12", "2026-12-13")
        self.assertEqual([item["message"] for item in stored], ["2026-12-12T00:00:00.000Z", "2026-12-13T23:59:59.999Z"])
        self.assertEqual(len(self.logs("0001-01-01", "9999-12-31")[1]), 4)

    def test_list_rejects_bad_dates(self):
        for start, end in (("13.12.2026", "2026-12-13"), ("2026-12-13", "2026-02-30"), ("2026-12-14", "2026-12-13")):
            self.assertEqual(self.logs(start, end)[0], 400)

    def test_delete_removes_stored_logs(self):
        self.publish(log())
        self.transfer()
        self.assertEqual(call("DELETE", self.base + "/logs", self.admin), (204, None))
        self.assertEqual(self.logs("2026-12-13", "2026-12-13"), (200, []))

    def test_only_admin_has_access(self):
        self.publish(log())
        for method, path in (("POST", "/logs"), ("GET", "/logs/2026-12-13/2026-12-13"), ("DELETE", "/logs")):
            self.assertEqual(call(method, self.base + path)[0], 401)
            self.assertEqual(call(method, self.base + path, make_token("ADMIN", expires_in=-120))[0], 401)
            self.assertEqual(call(method, self.base + path, self.user)[0], 403)
        self.assertEqual(self.transfer()[1]["transferred"], 1)

    def test_transfer_without_rabbitmq_returns_503(self):
        process, base = start_service(self.database, f"amqp://test:test@127.0.0.1:{free_port()}/%2F")
        try:
            self.assertEqual(call("POST", base + "/logs", self.admin)[0], 503)
            self.assertEqual(call("GET", base + "/logs/2026-12-13/2026-12-13", self.admin)[0], 200)
        finally:
            process.terminate()
            process.wait(timeout=20)

    def test_openapi(self):
        status, spec = call("GET", self.base + "/openapi.json")
        self.assertEqual(status, 200)
        self.assertEqual(set(spec["paths"]["/logs"]), {"post", "delete"})
        self.assertEqual(set(spec["paths"]["/logs/{datumOd}/{datumDo}"]), {"get"})


if __name__ == "__main__":
    unittest.main()
