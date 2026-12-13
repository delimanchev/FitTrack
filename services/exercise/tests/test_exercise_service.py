"""Integration tests for the Exercise Service.

The tests start the service with `dotnet run` and a small fake Progress
Service. They need a separate PostgreSQL database in EXERCISE_TEST_DATABASE_URL.
Only the Python standard library is used.
"""
import base64
import hashlib
import hmac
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
JWT_SECRET = "test-secret-that-is-at-least-32-bytes-long"
ISSUER, AUDIENCE = "fittrack-test", "fittrack-test-api"
EXERCISE_TO_PROGRESS = "exercise-to-progress-test"
WORKOUT_TO_EXERCISE = "workout-to-exercise-test"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(sub, role="USER", secret=JWT_SECRET, expires_in=600):
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(json.dumps({
        "sub": sub, "role": role, "iss": ISSUER, "aud": AUDIENCE, "exp": int(time.time()) + expires_in,
    }).encode())
    signature = hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{b64(signature)}"


class FakeProgress(BaseHTTPRequestHandler):
    mode = "weight"  # weight | none | down
    calls = []

    def do_GET(self):
        FakeProgress.calls.append((self.path, dict(self.headers)))
        if self.headers.get("X-Service-Token") != EXERCISE_TO_PROGRESS:
            status, body = 403, {"message": "Invalid service token"}
        elif FakeProgress.mode == "weight":
            status, body = 200, {"id": "1", "weightKg": 80, "measuredAt": "2026-11-30"}
        elif FakeProgress.mode == "none":
            status, body = 404, {"message": "No weight measurement found"}
        else:
            status, body = 500, {"message": "down"}
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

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
        try:
            return error.code, json.loads(raw) if raw else None
        except ValueError:
            return error.code, None


def response_correlation_id(url, headers=None):
    request = urllib.request.Request(url, headers=dict(headers or {}))
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.headers.get("X-Correlation-Id")
    except urllib.error.HTTPError as error:
        return error.headers.get("X-Correlation-Id")


class ExerciseServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database = os.environ.get("EXERCISE_TEST_DATABASE_URL")
        if not database:
            raise unittest.SkipTest("EXERCISE_TEST_DATABASE_URL is not set")

        cls.progress = HTTPServer(("127.0.0.1", free_port()), FakeProgress)
        threading.Thread(target=cls.progress.serve_forever, daemon=True).start()

        cls.base = f"http://127.0.0.1:{free_port()}"
        env = {
            **os.environ,
            "ASPNETCORE_URLS": cls.base,
            "DATABASE_URL": database,
            # Nothing listens here: the service has to work without RabbitMQ.
            "RABBITMQ_URL": f"amqp://test:test@127.0.0.1:{free_port()}/%2F",
            "JWT_SECRET": JWT_SECRET, "JWT_ISSUER": ISSUER, "JWT_AUDIENCE": AUDIENCE,
            "PROGRESS_SERVICE_URL": f"http://127.0.0.1:{cls.progress.server_port}",
            "EXERCISE_TO_PROGRESS_TOKEN": EXERCISE_TO_PROGRESS,
            "WORKOUT_TO_EXERCISE_TOKEN": WORKOUT_TO_EXERCISE,
        }
        cls.process = subprocess.Popen(
            ["dotnet", "run", "--project", str(PROJECT), "--no-launch-profile"],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        )
        for _ in range(120):
            try:
                if call("GET", cls.base + "/health")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(1)
        else:
            cls.tearDownClass()
            raise RuntimeError("Exercise Service did not start")
        cls.user = make_token(str(uuid.uuid4()))
        cls.admin = make_token(str(uuid.uuid4()), role="ADMIN")

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=20)
        cls.progress.shutdown()

    def new_group(self):
        status, group = call("POST", self.base + "/api/muscle-groups", {"name": f"Skupina {uuid.uuid4().hex[:8]}"}, self.admin)
        self.assertEqual(status, 201, group)
        return group

    def new_exercise(self, group_id, met=5):
        body = {"name": f"Vaja {uuid.uuid4().hex[:8]}", "description": "Opis", "muscleGroupId": group_id, "met": met}
        status, exercise = call("POST", self.base + "/api/exercises", body, self.admin)
        self.assertEqual(status, 201, exercise)
        return exercise

    def test_starter_catalog_and_filters(self):
        status, groups = call("GET", self.base + "/api/muscle-groups", token=self.user)
        self.assertEqual(status, 200)
        legs = next(g for g in groups if g["name"] == "Noge")

        status, items = call("GET", f"{self.base}/api/exercises?muscleGroupId={legs['id']}", token=self.user)
        self.assertEqual(status, 200)
        self.assertTrue(items)
        self.assertTrue(all(item["muscleGroupId"] == legs["id"] for item in items))

        status, items = call("GET", self.base + "/api/exercises?search=po%C4%8Dep", token=self.user)
        self.assertEqual([item["name"] for item in items], ["Počep"])

        self.assertEqual(len(call("GET", self.base + "/api/exercises?limit=2", token=self.user)[1]), 2)
        self.assertEqual(call("GET", self.base + "/api/exercises?limit=0", token=self.user)[0], 400)

    def test_requires_login(self):
        self.assertEqual(call("GET", self.base + "/api/exercises")[0], 401)
        expired = make_token(str(uuid.uuid4()), expires_in=-120)
        self.assertEqual(call("GET", self.base + "/api/exercises", token=expired)[0], 401)
        forged = make_token(str(uuid.uuid4()), secret="another-secret-that-is-32-bytes-long!!")
        self.assertEqual(call("GET", self.base + "/api/exercises", token=forged)[0], 401)

    def test_catalog_changes_need_admin(self):
        group = self.new_group()
        exercise = self.new_exercise(group["id"])
        body = {"name": "Nova", "muscleGroupId": group["id"], "met": 4}
        self.assertEqual(call("POST", self.base + "/api/exercises", body, self.user)[0], 403)
        self.assertEqual(call("PUT", f"{self.base}/api/exercises/{exercise['id']}", body, self.user)[0], 403)
        self.assertEqual(call("DELETE", f"{self.base}/api/exercises/{exercise['id']}", token=self.user)[0], 403)
        self.assertEqual(call("POST", self.base + "/api/muscle-groups", {"name": "X"}, self.user)[0], 403)
        self.assertEqual(call("DELETE", f"{self.base}/api/muscle-groups/{group['id']}", token=self.user)[0], 403)

    def test_exercise_crud(self):
        group = self.new_group()
        exercise = self.new_exercise(group["id"])
        url = f"{self.base}/api/exercises/{exercise['id']}"
        self.assertEqual(call("GET", url, token=self.user), (200, exercise))

        changed = {"name": exercise["name"] + " 2", "description": "Nov opis", "muscleGroupId": group["id"], "met": 6.5}
        status, updated = call("PUT", url, changed, self.admin)
        self.assertEqual((status, updated["met"], updated["description"]), (200, 6.5, "Nov opis"))

        bad = [
            {**changed, "met": 0}, {**changed, "name": ""}, {**changed, "muscleGroupId": None},
            {**changed, "muscleGroupId": 999999},
        ]
        for body in bad:
            self.assertEqual(call("PUT", url, body, self.admin)[0], 400, body)
        duplicate = {**changed, "name": "Počep"}
        self.assertEqual(call("PUT", url, duplicate, self.admin)[0], 409)

        self.assertEqual(call("DELETE", url, token=self.admin)[0], 204)
        self.assertEqual(call("GET", url, token=self.user)[0], 404)
        self.assertEqual(call("DELETE", url, token=self.admin)[0], 404)

    def test_muscle_group_crud_and_conflict(self):
        group = self.new_group()
        url = f"{self.base}/api/muscle-groups/{group['id']}"
        status, renamed = call("PUT", url, {"name": group["name"] + " B"}, self.admin)
        self.assertEqual((status, renamed["name"]), (200, group["name"] + " B"))
        self.assertEqual(call("PUT", url, {"name": "Noge"}, self.admin)[0], 409)
        self.assertEqual(call("POST", self.base + "/api/muscle-groups", {"name": "Noge"}, self.admin)[0], 409)

        exercise = self.new_exercise(group["id"])
        self.assertEqual(call("DELETE", url, token=self.admin)[0], 409)
        call("DELETE", f"{self.base}/api/exercises/{exercise['id']}", token=self.admin)
        self.assertEqual(call("DELETE", url, token=self.admin)[0], 204)
        self.assertEqual(call("PUT", url, {"name": "Y"}, self.admin)[0], 404)

    def test_energy_estimate_uses_progress(self):
        exercise = self.new_exercise(self.new_group()["id"], met=8)
        url = f"{self.base}/api/exercises/{exercise['id']}/energy-estimate?minutes=30"
        sub = str(uuid.uuid4())
        FakeProgress.mode = "weight"
        status, estimate = call("GET", url, token=make_token(sub))
        self.assertEqual((status, estimate["kcal"], estimate["weightKg"]), (200, 320, 80))
        path, headers = FakeProgress.calls[-1]
        self.assertEqual((path, headers.get("X-User-Id")), ("/progress/latest", sub))

        FakeProgress.mode = "none"
        self.assertEqual(call("GET", url, token=self.user)[0], 404)
        FakeProgress.mode = "down"
        self.assertEqual(call("GET", url, token=self.user)[0], 503)
        FakeProgress.mode = "weight"
        self.assertEqual(call("GET", url.replace("30", "0"), token=self.user)[0], 400)

    def test_energy_estimate_when_progress_is_unreachable(self):
        exercise = self.new_exercise(self.new_group()["id"])
        self.progress.shutdown()
        self.progress.server_close()
        try:
            url = f"{self.base}/api/exercises/{exercise['id']}/energy-estimate?minutes=10"
            self.assertEqual(call("GET", url, token=self.user)[0], 503)
        finally:
            type(self).progress = HTTPServer(("127.0.0.1", self.progress.server_port), FakeProgress)
            threading.Thread(target=self.progress.serve_forever, daemon=True).start()

    def test_internal_lookup_for_workout(self):
        exercise = self.new_exercise(self.new_group()["id"], met=7)
        url = f"{self.base}/exercises/{exercise['id']}"
        status, body = call("GET", url, headers={"X-Service-Token": WORKOUT_TO_EXERCISE})
        self.assertEqual((status, body["name"], body["met"]), (200, exercise["name"], 7))
        self.assertEqual(call("GET", f"{self.base}/exercises/999999", headers={"X-Service-Token": WORKOUT_TO_EXERCISE})[0], 404)
        self.assertEqual(call("GET", url, headers={"X-Service-Token": "wrong"})[0], 403)

    def test_openapi(self):
        status, spec = call("GET", self.base + "/openapi.json")
        self.assertEqual(status, 200)
        for path in ("/api/exercises", "/api/exercises/{id}", "/api/muscle-groups", "/api/muscle-groups/{groupId}",
                     "/api/exercises/{id}/energy-estimate", "/exercises/{exerciseId}"):
            self.assertIn(path, spec["paths"])

    def test_correlation_id_is_created_when_missing_or_invalid(self):
        # The requests have no token: the ID must be there for rejected requests too.
        url = self.base + "/api/exercises"
        self.assertEqual(response_correlation_id(url, {"X-Correlation-Id": "moj-id-1"}), "moj-id-1")
        created = response_correlation_id(url)
        self.assertEqual(str(uuid.UUID(created)), created)
        for bad in ("a" * 65, "id with spaces", "id;drop"):
            uuid.UUID(response_correlation_id(url, {"X-Correlation-Id": bad}))

    def test_correlation_id_is_sent_to_progress(self):
        FakeProgress.mode = "weight"
        exercise_id = call("GET", self.base + "/api/exercises", token=self.user)[1][0]["id"]
        status, _ = call("GET", f"{self.base}/api/exercises/{exercise_id}/energy-estimate?minutes=30",
                         token=self.user, headers={"X-Correlation-Id": "sled-exercise-1"})
        self.assertEqual(status, 200)
        self.assertEqual(FakeProgress.calls[-1][1].get("X-Correlation-Id"), "sled-exercise-1")


if __name__ == "__main__":
    unittest.main()
