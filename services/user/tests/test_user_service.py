"""Integration tests for the User Service.

The tests start the service with `dotnet run` and a small fake Nutrition
Service. They need a separate PostgreSQL database in USER_TEST_DATABASE_URL.
Only the Python standard library is used.
"""
import json
import os
import socket
import subprocess
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SERVICE_TOKENS = {"nutrition": "nutrition-to-user-test", "progress": "progress-to-user-test"}
USER_TO_NUTRITION = "user-to-nutrition-test"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeNutrition(BaseHTTPRequestHandler):
    available = True
    calls = []

    def do_GET(self):
        FakeNutrition.calls.append((self.path, dict(self.headers)))
        if not FakeNutrition.available:
            self.send_response(500)
            self.end_headers()
            return
        ok = self.headers.get("X-Service-Token") == USER_TO_NUTRITION
        body = json.dumps({"date": self.path.split("date=")[-1], "meal_count": 3}).encode()
        self.send_response(200 if ok else 403)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def call(method, url, body=None, token=None, headers=None):
    request = urllib.request.Request(url, method=method, headers=dict(headers or {}))
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    if body is not None:
        request.data = json.dumps(body).encode()
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        return error.code, json.loads(raw) if raw else None


def response_correlation_id(url, headers=None):
    request = urllib.request.Request(url, headers=dict(headers or {}))
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.headers.get("X-Correlation-Id")
    except urllib.error.HTTPError as error:
        return error.headers.get("X-Correlation-Id")


class UserServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database = os.environ.get("USER_TEST_DATABASE_URL")
        if not database:
            raise unittest.SkipTest("USER_TEST_DATABASE_URL is not set")

        cls.nutrition = HTTPServer(("127.0.0.1", free_port()), FakeNutrition)
        threading.Thread(target=cls.nutrition.serve_forever, daemon=True).start()

        port = free_port()
        cls.base = f"http://127.0.0.1:{port}"
        env = {
            **os.environ,
            "ASPNETCORE_URLS": cls.base,
            "DATABASE_URL": database,
            # Nothing listens here: the service has to work without RabbitMQ.
            "RABBITMQ_URL": f"amqp://test:test@127.0.0.1:{free_port()}/%2F",
            "JWT_SECRET": "test-secret-that-is-at-least-32-bytes-long",
            "JWT_ISSUER": "fittrack-test",
            "JWT_AUDIENCE": "fittrack-test-api",
            "NUTRITION_SERVICE_URL": f"http://127.0.0.1:{cls.nutrition.server_port}",
            "USER_TO_NUTRITION_TOKEN": USER_TO_NUTRITION,
            "NUTRITION_TO_USER_TOKEN": SERVICE_TOKENS["nutrition"],
            "PROGRESS_TO_USER_TOKEN": SERVICE_TOKENS["progress"],
            "ADMIN_EMAIL": "admin@fittrack.test",
            "ADMIN_PASSWORD": "admin-password-123",
        }
        cls.process = subprocess.Popen(
            ["dotnet", "run", "--project", str(PROJECT), "--no-launch-profile"],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        )
        for _ in range(120):
            try:
                if call("GET", cls.base + "/health")[0] == 200:
                    return
            except OSError:
                pass
            time.sleep(1)
        cls.tearDownClass()
        raise RuntimeError("User Service did not start")

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=20)
        cls.nutrition.shutdown()

    def register(self, name="Test"):
        email = f"{uuid.uuid4().hex[:10]}@fittrack.test"
        status, body = call("POST", self.base + "/api/auth/register",
                            {"email": email, "password": "password-123", "displayName": name})
        self.assertEqual(status, 201, body)
        return email, body["accessToken"], body["user"]["id"]

    def test_register_and_login(self):
        email, token, _ = self.register()
        status, body = call("POST", self.base + "/api/auth/login", {"email": email.upper(), "password": "password-123"})
        self.assertEqual(status, 200)
        self.assertEqual(body["user"]["role"], "USER")
        self.assertEqual(body["tokenType"], "Bearer")

    def test_register_rejects_bad_input_and_duplicates(self):
        email, _, _ = self.register()
        bad = [
            {"email": "not-an-email", "password": "password-123", "displayName": "A"},
            {"email": "a@b.si", "password": "short", "displayName": "A"},
            {"email": "a@b.si", "password": "password-123", "displayName": " "},
        ]
        for body in bad:
            self.assertEqual(call("POST", self.base + "/api/auth/register", body)[0], 400)
        duplicate = {"email": email, "password": "password-123", "displayName": "Again"}
        self.assertEqual(call("POST", self.base + "/api/auth/register", duplicate)[0], 409)

    def test_wrong_password_and_missing_token(self):
        email, _, _ = self.register()
        self.assertEqual(call("POST", self.base + "/api/auth/login", {"email": email, "password": "wrong-pass"})[0], 401)
        self.assertEqual(call("GET", self.base + "/api/users/me")[0], 401)
        self.assertEqual(call("GET", self.base + "/api/users/me", token="not.a.jwt")[0], 401)

    def test_profile_get_put_patch(self):
        _, token, user_id = self.register("Ana")
        status, me = call("GET", self.base + "/api/users/me", token=token)
        self.assertEqual((status, me["id"], me["displayName"]), (200, user_id, "Ana"))

        status, me = call("PUT", self.base + "/api/users/me",
                          {"displayName": "Ana N.", "heightCm": 170, "birthDate": "2000-05-01"}, token=token)
        self.assertEqual((status, me["heightCm"], me["birthDate"]), (200, 170, "2000-05-01"))

        status, me = call("PATCH", self.base + "/api/users/me", {"heightCm": 171}, token=token)
        self.assertEqual((status, me["displayName"], me["heightCm"]), (200, "Ana N.", 171))

        self.assertEqual(call("PUT", self.base + "/api/users/me", {"displayName": "X", "heightCm": 20}, token=token)[0], 400)

    def test_preferences_put_get_delete(self):
        _, token, _ = self.register()
        url = self.base + "/api/users/me/preferences"
        self.assertEqual(call("GET", url, token=token)[1], {"units": "metric", "language": "sl", "reminderEmails": True})

        prefs = {"units": "imperial", "language": "en", "reminderEmails": False}
        self.assertEqual(call("PUT", url, prefs, token=token), (200, prefs))
        self.assertEqual(call("GET", url, token=token)[1], prefs)
        self.assertEqual(call("PUT", url, {**prefs, "units": "stones"}, token=token)[0], 400)

        self.assertEqual(call("DELETE", url, token=token)[0], 204)
        self.assertEqual(call("GET", url, token=token)[1]["units"], "metric")

    def test_delete_account_blocks_login_and_old_token(self):
        email, token, user_id = self.register()
        self.assertEqual(call("DELETE", self.base + "/api/users/me", token=token)[0], 204)
        self.assertEqual(call("POST", self.base + "/api/auth/login", {"email": email, "password": "password-123"})[0], 401)
        self.assertEqual(call("GET", self.base + "/api/users/me", token=token)[0], 401)
        headers = {"X-Service-Token": SERVICE_TOKENS["nutrition"]}
        self.assertEqual(call("GET", f"{self.base}/users/{user_id}", headers=headers)[0], 404)

    def test_internal_user_lookup(self):
        _, _, user_id = self.register()
        for caller in ("nutrition", "progress"):
            headers = {"X-Service-Token": SERVICE_TOKENS[caller]}
            self.assertEqual(call("GET", f"{self.base}/users/{user_id}", headers=headers), (200, {"id": user_id}))
        headers = {"X-Service-Token": SERVICE_TOKENS["nutrition"]}
        self.assertEqual(call("GET", f"{self.base}/users/{uuid.uuid4()}", headers=headers)[0], 404)
        self.assertEqual(call("GET", f"{self.base}/users/{user_id}", headers={"X-Service-Token": "wrong"})[0], 403)
        self.assertEqual(call("GET", f"{self.base}/users/{user_id}")[0], 403)

    def test_overview_calls_nutrition_and_handles_outage(self):
        _, token, user_id = self.register("Maja")
        FakeNutrition.calls.clear()
        status, body = call("GET", self.base + "/api/users/me/overview", token=token)
        self.assertEqual((status, body["mealsToday"], body["displayName"]), (200, 3, "Maja"))
        path, headers = FakeNutrition.calls[-1]
        self.assertTrue(path.startswith("/meals/summary?date="))
        self.assertEqual(headers.get("X-User-Id"), user_id)

        status, body = call("GET", self.base + "/api/users/me/overview?date=2026-12-02", token=token)
        self.assertEqual((status, body["date"]), (200, "2026-12-02"))
        self.assertTrue(FakeNutrition.calls[-1][0].endswith("date=2026-12-02"))
        self.assertEqual(call("GET", self.base + "/api/users/me/overview?date=nope", token=token)[0], 400)

        FakeNutrition.available = False
        try:
            self.assertEqual(call("GET", self.base + "/api/users/me/overview", token=token)[0], 503)
        finally:
            FakeNutrition.available = True

    def test_admin_seed_and_openapi(self):
        status, body = call("POST", self.base + "/api/auth/login",
                            {"email": "admin@fittrack.test", "password": "admin-password-123"})
        self.assertEqual((status, body["user"]["role"]), (200, "ADMIN"))
        status, spec = call("GET", self.base + "/openapi.json")
        self.assertEqual(status, 200)
        for path in ("/api/auth/register", "/api/auth/login", "/api/users/me", "/api/users/me/preferences", "/users/{userId}"):
            self.assertIn(path, spec["paths"])

    def test_correlation_id_is_created_when_missing_or_invalid(self):
        # The requests have no token: the ID must be there for rejected requests too.
        url = self.base + "/api/users/me"
        self.assertEqual(response_correlation_id(url, {"X-Correlation-Id": "moj-id-1"}), "moj-id-1")
        created = response_correlation_id(url)
        self.assertEqual(str(uuid.UUID(created)), created)
        for bad in ("a" * 65, "id with spaces", "id;drop"):
            uuid.UUID(response_correlation_id(url, {"X-Correlation-Id": bad}))

    def test_correlation_id_is_sent_to_nutrition(self):
        _, token, _ = self.register()
        status, _ = call("GET", self.base + "/api/users/me/overview", token=token,
                         headers={"X-Correlation-Id": "sled-user-1"})
        self.assertEqual(status, 200)
        self.assertEqual(FakeNutrition.calls[-1][1].get("X-Correlation-Id"), "sled-user-1")


if __name__ == "__main__":
    unittest.main()
