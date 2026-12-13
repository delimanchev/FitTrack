"""Integration tests for the Workout Service.

The tests start the service with `dotnet run` and small fake Exercise and
Progress services. They need a separate PostgreSQL database in
WORKOUT_TEST_DATABASE_URL. Only the Python standard library is used.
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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
JWT_SECRET = "test-secret-that-is-at-least-32-bytes-long"
ISSUER, AUDIENCE = "fittrack-test", "fittrack-test-api"
TOKENS = {"exercise": "workout-to-exercise-test", "progress": "workout-to-progress-test", "goals": "goals-to-workout-test"}
EXERCISES = {1: "Počep", 2: "Zgibi"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(sub):
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(json.dumps({
        "sub": sub, "role": "USER", "iss": ISSUER, "aud": AUDIENCE, "exp": int(time.time()) + 600,
    }).encode())
    signature = hmac.new(JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{b64(signature)}"


class Fake(BaseHTTPRequestHandler):
    exercise_up = True
    progress_mode = "weight"  # weight | none | down
    progress_calls = []
    correlation_ids = []
    progress_entered = None
    progress_release = None

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Fake.correlation_ids.append(self.headers.get("X-Correlation-Id"))
        token = self.headers.get("X-Service-Token")
        if self.path.startswith("/exercises/"):
            if token != TOKENS["exercise"]:
                return self.reply(403, {})
            if not Fake.exercise_up:
                return self.reply(500, {})
            exercise_id = int(self.path.rsplit("/", 1)[1])
            if exercise_id not in EXERCISES:
                return self.reply(404, {"detail": "Exercise not found"})
            return self.reply(200, {"id": exercise_id, "name": EXERCISES[exercise_id], "met": 5, "muscleGroupId": 3})
        if self.path == "/progress/latest":
            Fake.progress_calls.append(self.headers.get("X-User-Id"))
            if token != TOKENS["progress"]:
                return self.reply(403, {})
            if Fake.progress_entered is not None and not Fake.progress_entered.is_set():
                Fake.progress_entered.set()
                if not Fake.progress_release.wait(timeout=1.5):
                    return self.reply(500, {})
            if Fake.progress_mode == "weight":
                return self.reply(200, {"id": "7", "weightKg": 81.5, "measuredAt": "2026-11-30"})
            if Fake.progress_mode == "none":
                return self.reply(404, {"message": "No weight measurement found"})
            return self.reply(500, {})
        self.reply(404, {})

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


class WorkoutServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database = os.environ.get("WORKOUT_TEST_DATABASE_URL")
        if not database:
            raise unittest.SkipTest("WORKOUT_TEST_DATABASE_URL is not set")

        cls.fake = ThreadingHTTPServer(("127.0.0.1", free_port()), Fake)
        threading.Thread(target=cls.fake.serve_forever, daemon=True).start()
        fake_url = f"http://127.0.0.1:{cls.fake.server_port}"

        cls.base = f"http://127.0.0.1:{free_port()}"
        env = {
            **os.environ,
            "ASPNETCORE_URLS": cls.base,
            "DATABASE_URL": database,
            # Nothing listens here: the service has to work without RabbitMQ.
            "RABBITMQ_URL": f"amqp://test:test@127.0.0.1:{free_port()}/%2F",
            "JWT_SECRET": JWT_SECRET, "JWT_ISSUER": ISSUER, "JWT_AUDIENCE": AUDIENCE,
            "EXERCISE_SERVICE_URL": fake_url,
            "PROGRESS_SERVICE_URL": fake_url,
            "WORKOUT_TO_EXERCISE_TOKEN": TOKENS["exercise"],
            "WORKOUT_TO_PROGRESS_TOKEN": TOKENS["progress"],
            "GOALS_TO_WORKOUT_TOKEN": TOKENS["goals"],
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
        raise RuntimeError("Workout Service did not start")

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=20)
        cls.fake.shutdown()

    def setUp(self):
        Fake.exercise_up, Fake.progress_mode = True, "weight"
        Fake.progress_entered = Fake.progress_release = None
        self.sub = str(uuid.uuid4())
        self.token = make_token(self.sub)

    def new_workout(self, token=None, name="Noge"):
        status, workout = call("POST", self.base + "/api/workouts",
                               {"name": name, "plannedFor": "2026-12-02", "notes": "Lahek dan"}, token or self.token)
        self.assertEqual(status, 201, workout)
        return workout

    def completed(self, sub, start, end):
        headers = {"X-Service-Token": TOKENS["goals"], "X-User-Id": sub}
        return call("GET", f"{self.base}/workouts/completed?from={start}&to={end}", headers=headers)

    def test_workout_crud(self):
        workout = self.new_workout()
        url = f"{self.base}/api/workouts/{workout['id']}"
        self.assertEqual((workout["plannedFor"], workout["exercises"], workout["completedAt"]), ("2026-12-02", [], None))

        status, updated = call("PUT", url, {"name": "Noge in trup", "plannedFor": None, "notes": ""}, self.token)
        self.assertEqual((status, updated["name"], updated["plannedFor"]), (200, "Noge in trup", None))
        status, patched = call("PATCH", url, {"notes": "Težek dan"}, self.token)
        self.assertEqual((status, patched["name"], patched["notes"]), (200, "Noge in trup", "Težek dan"))

        status, items = call("GET", self.base + "/api/workouts", token=self.token)
        self.assertEqual((status, [w["id"] for w in items]), (200, [workout["id"]]))
        self.assertEqual(call("PUT", url, {"name": " "}, self.token)[0], 400)
        self.assertEqual(call("POST", self.base + "/api/workouts", {"notes": "brez imena"}, self.token)[0], 400)

        call("POST", url + "/exercises", {"exerciseId": 1, "sets": 3, "reps": 10}, self.token)
        self.assertEqual(call("DELETE", url, token=self.token)[0], 204)
        self.assertEqual(call("GET", url, token=self.token)[0], 404)

    def test_items_check_exercise(self):
        workout = self.new_workout()
        url = f"{self.base}/api/workouts/{workout['id']}/exercises"
        status, item = call("POST", url, {"exerciseId": 1, "sets": 3, "reps": 8, "loadKg": 60}, self.token)
        self.assertEqual((status, item["exerciseName"], item["loadKg"]), (201, "Počep", 60))

        status, item = call("PUT", f"{url}/{item['id']}", {"exerciseId": 2, "sets": 4, "reps": 6}, self.token)
        self.assertEqual((status, item["exerciseName"], item["loadKg"]), (200, "Zgibi", None))

        self.assertEqual(call("POST", url, {"exerciseId": 999, "sets": 3, "reps": 8}, self.token)[0], 404)
        self.assertEqual(call("PUT", f"{url}/{item['id']}", {"exerciseId": 999, "sets": 3, "reps": 8}, self.token)[0], 404)
        self.assertEqual(call("POST", url, {"exerciseId": 1, "sets": 0, "reps": 8}, self.token)[0], 400)

        status, detail = call("GET", f"{self.base}/api/workouts/{workout['id']}", token=self.token)
        self.assertEqual([(i["exerciseName"], i["sets"]) for i in detail["exercises"]], [("Zgibi", 4)])

        self.assertEqual(call("DELETE", f"{url}/{item['id']}", token=self.token)[0], 204)
        self.assertEqual(call("DELETE", f"{url}/{item['id']}", token=self.token)[0], 404)

    def test_exercise_outage_writes_nothing(self):
        workout = self.new_workout()
        Fake.exercise_up = False
        url = f"{self.base}/api/workouts/{workout['id']}/exercises"
        self.assertEqual(call("POST", url, {"exerciseId": 1, "sets": 3, "reps": 8}, self.token)[0], 503)
        Fake.exercise_up = True
        self.assertEqual(call("GET", f"{self.base}/api/workouts/{workout['id']}", token=self.token)[1]["exercises"], [])

    def test_complete_stores_weight_and_only_once(self):
        workout = self.new_workout()
        url = f"{self.base}/api/workouts/{workout['id']}"
        status, done = call("PATCH", url, {"completed": True}, self.token)
        self.assertEqual((status, done["weightKg"]), (200, 81.5))
        self.assertIsNotNone(done["completedAt"])
        self.assertEqual(Fake.progress_calls[-1], self.sub)
        self.assertEqual(call("PATCH", url, {"completed": True}, self.token)[0], 409)
        self.assertEqual(call("PATCH", url, {"completed": False}, self.token)[0], 400)

    def test_conflicting_completion_does_not_save_other_fields(self):
        workout = self.new_workout()
        url = f"{self.base}/api/workouts/{workout['id']}"
        Fake.progress_entered = threading.Event()
        Fake.progress_release = threading.Event()

        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(call, "PATCH", url, {"completed": True, "name": "Losing update"}, self.token)
            try:
                self.assertTrue(Fake.progress_entered.wait(timeout=2))
                status, winner = call("PATCH", url, {"completed": True, "name": "Winning update"}, self.token)
                self.assertEqual((status, winner["name"]), (200, "Winning update"))
            finally:
                Fake.progress_release.set()
            self.assertEqual(pending.result()[0], 409)

        status, stored = call("GET", url, token=self.token)
        self.assertEqual((status, stored["name"]), (200, "Winning update"))

    def test_complete_without_weight(self):
        Fake.progress_mode = "none"
        workout = self.new_workout()
        status, done = call("PATCH", f"{self.base}/api/workouts/{workout['id']}", {"completed": True}, self.token)
        self.assertEqual((status, done["weightKg"]), (200, None))
        self.assertIsNotNone(done["completedAt"])

    def test_progress_outage_writes_nothing(self):
        workout = self.new_workout()
        Fake.progress_mode = "down"
        url = f"{self.base}/api/workouts/{workout['id']}"
        self.assertEqual(call("PATCH", url, {"completed": True, "name": "Ne shrani"}, self.token)[0], 503)
        status, detail = call("GET", url, token=self.token)
        self.assertEqual((detail["completedAt"], detail["name"]), (None, "Noge"))

    def test_status_filter(self):
        planned = self.new_workout(name="A")
        done = self.new_workout(name="B")
        call("PATCH", f"{self.base}/api/workouts/{done['id']}", {"completed": True}, self.token)
        ids = lambda status: [w["id"] for w in call("GET", f"{self.base}/api/workouts?status={status}", token=self.token)[1]]
        self.assertEqual(ids("planned"), [planned["id"]])
        self.assertEqual(ids("completed"), [done["id"]])
        self.assertEqual(call("GET", self.base + "/api/workouts?status=other", token=self.token)[0], 400)

    def test_other_users_get_403(self):
        workout = self.new_workout()
        other = make_token(str(uuid.uuid4()))
        url = f"{self.base}/api/workouts/{workout['id']}"
        item = call("POST", url + "/exercises", {"exerciseId": 1, "sets": 3, "reps": 8}, self.token)[1]
        self.assertEqual(call("GET", url, token=other)[0], 403)
        self.assertEqual(call("PUT", url, {"name": "X"}, other)[0], 403)
        self.assertEqual(call("PATCH", url, {"completed": True}, other)[0], 403)
        self.assertEqual(call("DELETE", url, token=other)[0], 403)
        self.assertEqual(call("POST", url + "/exercises", {"exerciseId": 1, "sets": 3, "reps": 8}, other)[0], 403)
        self.assertEqual(call("DELETE", f"{url}/exercises/{item['id']}", token=other)[0], 403)
        self.assertEqual(call("GET", self.base + "/api/workouts", token=other)[1], [])
        self.assertEqual(call("GET", self.base + "/api/workouts")[0], 401)

    def test_completed_for_goals(self):
        workout = self.new_workout()
        call("PATCH", f"{self.base}/api/workouts/{workout['id']}", {"completed": True}, self.token)
        self.new_workout()  # planned, must not be counted

        today = datetime.now(timezone.utc).date()
        monday = today - timedelta(days=today.weekday())
        status, items = self.completed(self.sub, monday, monday + timedelta(days=7))
        self.assertEqual((status, [i["id"] for i in items]), (200, [workout["id"]]))

        # "to" is excluded: a range that ends today does not include today's workout.
        self.assertEqual(self.completed(self.sub, today - timedelta(days=7), today)[1], [])
        self.assertEqual(self.completed(str(uuid.uuid4()), monday, monday + timedelta(days=7))[1], [])
        self.assertEqual(self.completed(self.sub, today, today)[0], 400)

        headers = {"X-Service-Token": "wrong", "X-User-Id": self.sub}
        self.assertEqual(call("GET", f"{self.base}/workouts/completed?from={monday}&to={today}", headers=headers)[0], 403)
        headers = {"X-Service-Token": TOKENS["goals"]}
        self.assertEqual(call("GET", f"{self.base}/workouts/completed?from={monday}&to={today}", headers=headers)[0], 400)

    def test_openapi(self):
        status, spec = call("GET", self.base + "/openapi.json")
        self.assertEqual(status, 200)
        for path in ("/api/workouts", "/api/workouts/{id}", "/api/workouts/{id}/exercises",
                     "/api/workouts/{id}/exercises/{itemId}", "/workouts/completed"):
            self.assertIn(path, spec["paths"])

    def test_correlation_id_is_created_when_missing_or_invalid(self):
        # The requests have no token: the ID must be there for rejected requests too.
        url = self.base + "/api/workouts"
        self.assertEqual(response_correlation_id(url, {"X-Correlation-Id": "moj-id-1"}), "moj-id-1")
        created = response_correlation_id(url)
        self.assertEqual(str(uuid.UUID(created)), created)
        for bad in ("a" * 65, "id with spaces", "id;drop"):
            uuid.UUID(response_correlation_id(url, {"X-Correlation-Id": bad}))

    def test_correlation_id_is_sent_to_exercise_and_progress(self):
        workout = self.new_workout()
        url = f"{self.base}/api/workouts/{workout['id']}"
        headers = {"X-Correlation-Id": "sled-workout-1"}
        Fake.correlation_ids.clear()
        status, body = call("POST", url + "/exercises", {"exerciseId": next(iter(EXERCISES)), "sets": 3, "reps": 10},
                            self.token, headers)
        self.assertEqual(status, 201, body)
        status, body = call("PATCH", url, {"completed": True}, self.token, headers)
        self.assertEqual(status, 200, body)
        self.assertEqual(Fake.correlation_ids, ["sled-workout-1", "sled-workout-1"])


if __name__ == "__main__":
    unittest.main()
