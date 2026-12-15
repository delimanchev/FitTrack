"""End-to-end check of the whole system through the gateway.

Start the stack first:
    docker compose --env-file .env.example up --build -d
Then run from the repository root:
    python tests/e2e_compose.py

Covers the public REST matrix of all six services, all eight service-to-service
calls, blocked internal routes, other users' data, outages of a dependency
(services are stopped and started with docker compose) and data after a restart.
It also transfers the collected logs, checks that all six services were recorded,
and tests the Logs service API. Only the Python standard library is used.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8080")
FRONTEND = os.environ.get("FRONTEND_URL", "http://localhost:5173")
LOGS = os.environ.get("LOGS_URL", f"http://localhost:{os.environ.get('LOGS_PORT', '8081')}")
COMPOSE = ["docker", "compose", "--env-file", os.environ.get("ENV_FILE", ".env.example")]
ADMIN = (os.environ.get("ADMIN_EMAIL", "admin@fittrack.local"), os.environ.get("ADMIN_PASSWORD", "change-me-admin"))

passed, failed = 0, []
public_calls = set()


def call(method, path, body=None, token=None, base=GATEWAY, extra_headers=None, include_headers=False):
    request = urllib.request.Request(base + path, method=method)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    for name, value in (extra_headers or {}).items():
        request.add_header(name, value)
    if body is not None:
        request.data = json.dumps(body).encode()
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            if base == GATEWAY and path.startswith("/api/"):
                public_calls.add((method, urlsplit(path).path, str(response.status)))
            raw = response.read()
            try:
                data = json.loads(raw) if raw else None
            except ValueError:
                data = raw.decode(errors="replace")
            result = (response.status, data)
            return (*result, response.headers) if include_headers else result
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            data = json.loads(raw) if raw else None
        except ValueError:
            data = None
        result = (error.code, data)
        return (*result, error.headers) if include_headers else result


def check(name, condition, detail=""):
    global passed
    if condition:
        passed += 1
        print(f"  ok   {name}")
    else:
        failed.append(name)
        print(f"  FAIL {name} {detail}")


def expect(name, result, status):
    check(name, result[0] == status, f"(got {result[0]}: {result[1]})")
    return result[1]


def compose(*args):
    return subprocess.run([*COMPOSE, *args], check=True, capture_output=True).stdout


def service_get(url):
    # Fetch from inside Compose so individual services need no published ports.
    code = """
import sys, urllib.error, urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=10) as response:
        sys.stdout.buffer.write(response.read())
except urllib.error.HTTPError as error:
    print(error.code)
"""
    return json.loads(compose("exec", "-T", "nutrition", "python", "-c", code, url))


def check_openapi():
    print("OpenAPI: compare successful REST calls with all six service contracts")
    ports = {"user": 8080, "exercise": 8080, "workout": 8080,
             "nutrition": 8000, "progress": 8000, "goals": 8000}
    documented = set()
    for service, port in ports.items():
        spec = service_get(f"http://{service}:{port}/openapi.json")
        check(f"{service} exposes OpenAPI", str(spec.get("openapi", "")).startswith("3."))
        matched = {method: set() for method in ("GET", "POST", "PUT", "DELETE")}
        for template, operations in spec["paths"].items():
            if not template.startswith("/api/"):
                continue
            pattern = re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(template))
            for method, path, status in public_calls:
                operation = operations.get(method.lower(), {})
                if re.fullmatch(pattern, path) and status in operation.get("responses", {}):
                    documented.add((method, path, status))
                    if method in matched:
                        matched[method].add(template)
        counts = ", ".join(f"{method} {len(paths)}" for method, paths in matched.items())
        check(f"{service} has at least two tested and documented routes per method ({counts})",
              all(len(paths) >= 2 for paths in matched.values()))
    missing = sorted(public_calls - documented)
    check("all successful public calls match a documented path, method and status", not missing, missing)


def check_logs(admin, correlation_id):
    print("RabbitMQ logs and Logs service")
    log_day = datetime.now(timezone.utc).date().isoformat()
    end = time.monotonic() + 60
    stored = []
    transfer_status = 200
    while time.monotonic() < end:
        transfer_status, _ = call("POST", "/logs", token=admin, base=LOGS)
        if transfer_status == 503:  # RabbitMQ is still starting after the restart
            time.sleep(1)
            continue
        if transfer_status != 200:
            break
        read_status, stored = call("GET", f"/logs/{log_day}/{log_day}", token=admin, base=LOGS)
        if read_status != 200:
            stored = []
            break
        applications = {entry.get("application") for entry in stored}
        if {"user", "exercise", "workout", "nutrition", "progress", "goals"}.issubset(applications):
            break
        time.sleep(1)

    check("POST /logs transfers queued messages", transfer_status == 200)
    check("GET /logs returns logs from all six services",
          {"user", "exercise", "workout", "nutrition", "progress", "goals"}.issubset(
              {entry.get("application") for entry in stored}
          ))
    correlated = {entry.get("application") for entry in stored if entry.get("correlationId") == correlation_id}
    check("Goals and Workout logs share the same correlation ID",
          {"goals", "workout"}.issubset(correlated), correlated)

    delete_status, _ = call("DELETE", "/logs", token=admin, base=LOGS)
    check("DELETE /logs clears the database", delete_status == 204)
    read_status, after_delete = call("GET", f"/logs/{log_day}/{log_day}", token=admin, base=LOGS)
    check("GET /logs is empty after deletion", read_status == 200 and after_delete == [])


def wait_until(predicate, seconds=60):
    for _ in range(seconds):
        try:
            if predicate():
                return True
        except OSError:
            pass
        time.sleep(1)
    return False


def all_up(token):
    """Every service answers through the gateway (services restart in any order)."""
    paths = ("/api/users/me", "/api/exercises?limit=1", "/api/workouts", "/api/meals",
             "/api/progress", "/api/goals")
    return all(call("GET", path, token=token)[0] == 200 for path in paths)


def register(name):
    email = f"{name.lower()}-{uuid.uuid4().hex[:8]}@fittrack.test"
    body = expect(f"register {name}", call("POST", "/api/auth/register",
                  {"email": email, "password": "geslo-1234", "displayName": name}), 201)
    return email, body["accessToken"], body["user"]["id"]


def main():
    today = date.today().isoformat()
    print("Gateway and frontend")
    if not wait_until(lambda: call("GET", "/api/users/me", base=FRONTEND)[0] == 401):
        raise RuntimeError("Frontend, gateway and User did not become ready")
    expect("gateway health", call("GET", "/health"), 200)
    check("frontend serves the app", call("GET", "/", base=FRONTEND)[0] == 200)
    expect("frontend forwards /api to gateway", call("GET", "/api/users/me", base=FRONTEND), 401)

    print("User")
    email, ana, ana_id = register("Ana")
    if not wait_until(lambda: all_up(ana)):
        raise RuntimeError("One or more services did not become ready")
    _, bor, _ = register("Bor")
    expect("POST login", call("POST", "/api/auth/login", {"email": email, "password": "geslo-1234"}), 200)
    expect("login with wrong password", call("POST", "/api/auth/login", {"email": email, "password": "napacno-geslo"}), 401)
    expect("register with bad email", call("POST", "/api/auth/register", {"email": "x", "password": "geslo-1234", "displayName": "X"}), 400)
    expect("GET /api/users/me", call("GET", "/api/users/me", token=ana), 200)
    expect("GET without token", call("GET", "/api/users/me"), 401)
    expect("PUT /api/users/me", call("PUT", "/api/users/me", {"displayName": "Ana N.", "heightCm": 168, "birthDate": None}, ana), 200)
    expect("PATCH /api/users/me", call("PATCH", "/api/users/me", {"heightCm": 169}, ana), 200)
    expect("GET preferences", call("GET", "/api/users/me/preferences", token=ana), 200)
    expect("PUT preferences", call("PUT", "/api/users/me/preferences", {"units": "metric", "language": "en", "reminderEmails": False}, ana), 200)
    expect("DELETE preferences", call("DELETE", "/api/users/me/preferences", token=ana), 204)

    print("Exercise")
    admin = expect("admin login", call("POST", "/api/auth/login", {"email": ADMIN[0], "password": ADMIN[1]}), 200)["accessToken"]
    groups = expect("GET /api/muscle-groups", call("GET", "/api/muscle-groups", token=ana), 200)
    exercises = expect("GET /api/exercises", call("GET", "/api/exercises?search=po%C4%8Dep", token=ana), 200)
    squat = exercises[0]
    expect("GET /api/exercises/{id}", call("GET", f"/api/exercises/{squat['id']}", token=ana), 200)
    expect("POST exercise as USER", call("POST", "/api/exercises", {"name": "X", "muscleGroupId": groups[0]["id"], "met": 3}, ana), 403)
    group = expect("POST /api/muscle-groups", call("POST", "/api/muscle-groups", {"name": f"E2E {uuid.uuid4().hex[:6]}"}, admin), 201)
    expect("PUT /api/muscle-groups/{id}", call("PUT", f"/api/muscle-groups/{group['id']}", {"name": group["name"] + "!"}, admin), 200)
    new = expect("POST /api/exercises", call("POST", "/api/exercises",
                 {"name": f"E2E vaja {uuid.uuid4().hex[:6]}", "muscleGroupId": group["id"], "met": 6}, admin), 201)
    expect("PUT /api/exercises/{id}", call("PUT", f"/api/exercises/{new['id']}",
           {"name": new["name"], "description": "e2e", "muscleGroupId": group["id"], "met": 6.5}, admin), 200)
    expect("DELETE used muscle group", call("DELETE", f"/api/muscle-groups/{group['id']}", token=admin), 409)
    expect("DELETE /api/exercises/{id}", call("DELETE", f"/api/exercises/{new['id']}", token=admin), 204)
    expect("DELETE /api/muscle-groups/{id}", call("DELETE", f"/api/muscle-groups/{group['id']}", token=admin), 204)
    expect("Exercise -> Progress without weight", call("GET", f"/api/exercises/{squat['id']}/energy-estimate?minutes=30", token=ana), 404)

    print("Progress (Progress -> User)")
    weight = expect("POST /api/progress", call("POST", "/api/progress", {"weightKg": 70, "measuredAt": today}, ana), 201)
    expect("invalid weight", call("POST", "/api/progress", {"weightKg": -5, "measuredAt": today}, ana), 400)
    expect("GET weight history", call("GET", "/api/progress", token=ana), 200)
    expect("GET /api/progress/latest", call("GET", "/api/progress/latest", token=ana), 200)
    expect("PUT weight", call("PUT", f"/api/progress/{weight['id']}", {"weightKg": 70, "measuredAt": today}, ana), 200)
    body = {"area": "Pas", "circumferenceCm": 82, "measuredAt": today}
    measurement = expect("POST body measurement", call("POST", "/api/progress/body-measurements", body, ana), 201)
    measurement_path = f"/api/progress/body-measurements/{measurement['id']}"
    expect("PUT body measurement", call("PUT", measurement_path, {**body, "circumferenceCm": 81}, ana), 200)
    expect("DELETE body measurement", call("DELETE", measurement_path, token=ana), 204)
    estimate = expect("Exercise -> Progress", call("GET", f"/api/exercises/{squat['id']}/energy-estimate?minutes=30", token=ana), 200)
    check("energy estimate uses latest weight", estimate and estimate.get("weightKg") == 70, estimate)

    print("Workout (Workout -> Exercise, Workout -> Progress)")
    workout = expect("POST /api/workouts", call("POST", "/api/workouts", {"name": "Noge", "plannedFor": today, "notes": ""}, ana), 201)
    wid = workout["id"]
    item = expect("Workout -> Exercise (POST item)", call("POST", f"/api/workouts/{wid}/exercises",
                  {"exerciseId": squat["id"], "sets": 3, "reps": 8, "loadKg": 60}, ana), 201)
    expect("unknown exercise", call("POST", f"/api/workouts/{wid}/exercises", {"exerciseId": 999999, "sets": 3, "reps": 8}, ana), 404)
    expect("PUT item", call("PUT", f"/api/workouts/{wid}/exercises/{item['id']}", {"exerciseId": squat["id"], "sets": 4, "reps": 6}, ana), 200)
    expect("PUT /api/workouts/{id}", call("PUT", f"/api/workouts/{wid}", {"name": "Noge in trup", "plannedFor": today, "notes": "e2e"}, ana), 200)
    expect("GET /api/workouts", call("GET", "/api/workouts", token=ana), 200)
    expect("other user's workout", call("GET", f"/api/workouts/{wid}", token=bor), 403)
    done = expect("Workout -> Progress (complete)", call("PATCH", f"/api/workouts/{wid}", {"completed": True}, ana), 200)
    check("completed workout stores weight", done and done.get("weightKg") == 70, done)
    expect("complete again", call("PATCH", f"/api/workouts/{wid}", {"completed": True}, ana), 409)
    detail = expect("GET /api/workouts/{id}", call("GET", f"/api/workouts/{wid}", token=ana), 200)
    check("detail includes items", detail and len(detail["exercises"]) == 1)
    extra = expect("POST second workout", call("POST", "/api/workouts", {"name": "Za brisanje"}, ana), 201)
    extra_item = call("POST", f"/api/workouts/{extra['id']}/exercises", {"exerciseId": squat["id"], "sets": 1, "reps": 1}, ana)[1]
    expect("DELETE item", call("DELETE", f"/api/workouts/{extra['id']}/exercises/{extra_item['id']}", token=ana), 204)
    expect("DELETE /api/workouts/{id}", call("DELETE", f"/api/workouts/{extra['id']}", token=ana), 204)

    print("Goals (Goals -> Progress, Goals -> Workout)")
    weight_goal = expect("POST weight goal", call("POST", "/api/goals", {"goalType": "weight", "target": 65, "startWeightKg": 75}, ana), 201)
    status = expect("Goals -> Progress", call("GET", f"/api/goals/{weight_goal['id']}/status", token=ana), 200)
    check("weight goal percent", status and status.get("percent") == 50, status)
    weekly = expect("POST weekly goal", call("POST", "/api/goals", {"goalType": "weekly_workouts", "target": 4}, ana), 201)
    goal_trace = f"e2e-{uuid.uuid4()}"
    trace_result = call(
        "GET", f"/api/goals/{weekly['id']}/status", token=ana,
        extra_headers={"X-Correlation-Id": goal_trace}, include_headers=True,
    )
    status = expect("Goals -> Workout", trace_result, 200)
    check("goal status returns its correlation ID", trace_result[2].get("X-Correlation-Id") == goal_trace)
    check("weekly goal counts completed workout", status and status.get("completed") == 1, status)
    expect("GET goals", call("GET", "/api/goals", token=ana), 200)
    goal_path = f"/api/goals/{weekly['id']}"
    expect("PUT goal", call("PUT", goal_path, {"goalType": "weekly_workouts", "target": 5}, ana), 200)
    reminder = expect("POST reminder", call("POST", f"{goal_path}/reminders",
                      {"dayOfWeek": 1, "time": "17:00"}, ana), 201)
    reminder_path = f"{goal_path}/reminders/{reminder['id']}"
    expect("PUT reminder", call("PUT", reminder_path, {"dayOfWeek": 2, "time": "18:00"}, ana), 200)
    expect("DELETE reminder", call("DELETE", reminder_path, token=ana), 204)
    expect("DELETE goal", call("DELETE", goal_path, token=ana), 204)

    print("Nutrition (Nutrition -> User, User -> Nutrition)")
    meal = expect("Nutrition -> User (POST meal)", call("POST", "/api/meals", {"name": "Kosilo", "meal_date": today,
                  "items": [{"name": "Riž", "quantity": 2, "calories": 130, "protein": 3, "carbs": 28, "fat": 1}]}, ana), 201)
    overview = expect("User -> Nutrition (overview)", call("GET", f"/api/users/me/overview?date={today}", token=ana), 200)
    check("overview counts today's meal", overview and overview.get("mealsToday") == 1, overview)
    meal_path = f"/api/meals/{meal['id']}"
    expect("GET meals by date", call("GET", f"/api/meals?date={today}", token=ana), 200)
    expect("GET meal details", call("GET", meal_path, token=ana), 200)
    expect("other user's meal", call("GET", meal_path, token=bor), 403)
    expect("PUT meal", call("PUT", meal_path, {"name": "Kosilo po treningu", "meal_date": today}, ana), 200)
    food = {"name": "Jabolko", "quantity": 1, "calories": 52, "protein": 0.3, "carbs": 14, "fat": 0.2}
    meal_item = expect("POST meal item", call("POST", f"{meal_path}/items", food, ana), 201)
    meal_item_path = f"{meal_path}/items/{meal_item['id']}"
    expect("PUT meal item", call("PUT", meal_item_path, {**food, "quantity": 2}, ana), 200)
    expect("DELETE meal item", call("DELETE", meal_item_path, token=ana), 204)

    print("Internal routes are not public")
    for path in ("/users/" + ana_id, f"/exercises/{squat['id']}", "/progress/latest",
                 f"/meals/summary?date={today}", f"/workouts/completed?from={today}&to={today}"):
        expect(f"gateway hides {path.split('?')[0]}", call("GET", path, token=ana), 404)
    check("User rejects a direct internal request without service credentials",
          service_get(f"http://user:8080/users/{ana_id}") == 403)

    print("Dependency outages")
    compose("stop", "nutrition")
    expect("overview with Nutrition down", call("GET", "/api/users/me/overview", token=ana), 503)
    compose("start", "nutrition")
    compose("stop", "progress")
    open_workout = call("POST", "/api/workouts", {"name": "Brez Progress"}, ana)[1]
    expect("complete with Progress down", call("PATCH", f"/api/workouts/{open_workout['id']}", {"completed": True}, ana), 503)
    still_open = call("GET", f"/api/workouts/{open_workout['id']}", token=ana)[1]
    check("nothing written when Progress is down", still_open["completedAt"] is None)
    expect("energy estimate with Progress down", call("GET", f"/api/exercises/{squat['id']}/energy-estimate?minutes=10", token=ana), 503)
    expect("goal status with Progress down", call("GET", f"/api/goals/{weight_goal['id']}/status", token=ana), 503)
    compose("start", "progress")
    compose("stop", "exercise")
    expect("add item with Exercise down", call("POST", f"/api/workouts/{open_workout['id']}/exercises",
           {"exerciseId": squat["id"], "sets": 1, "reps": 1}, ana), 503)
    compose("start", "exercise")
    compose("stop", "user")
    expect("meal with User down", call("POST", "/api/meals", {"name": "Večerja", "meal_date": today, "items": []}, ana), 503)
    expect("record weight with User down", call("POST", "/api/progress", {"weightKg": 71, "measuredAt": today}, ana), 503)
    compose("start", "user")
    wait_until(lambda: all_up(ana))

    print("Data survives a restart")
    compose("restart")
    check("services back after restart", wait_until(lambda: all_up(ana), 120))
    expect("login after restart", call("POST", "/api/auth/login", {"email": email, "password": "geslo-1234"}), 200)
    check("workout kept", call("GET", f"/api/workouts/{wid}", token=ana)[1].get("completedAt") is not None)
    check("weight kept", call("GET", "/api/progress/latest", token=ana)[1].get("weightKg") == 70)
    check("weight goal kept", call("GET", f"/api/goals/{weight_goal['id']}/status", token=ana)[1].get("percent") == 50)
    check("meal kept", call("GET", meal_path, token=ana)[1].get("name") == "Kosilo po treningu")
    expect("DELETE meal", call("DELETE", meal_path, token=ana), 204)

    print("Account deletion")
    expect("DELETE /api/users/me", call("DELETE", "/api/users/me", token=bor), 204)
    expect("deleted user's old token", call("GET", "/api/users/me", token=bor), 401)
    expect("deleted user cannot log meals", call("POST", "/api/meals", {"name": "X", "meal_date": today, "items": []}, bor), 404)
    expect("DELETE weight", call("DELETE", f"/api/progress/{weight['id']}", token=ana), 204)
    check_openapi()
    check_logs(admin, goal_trace)

    print(f"\n{passed} passed, {len(failed)} failed")
    if failed:
        print("Failed: " + ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
