"""End-to-end check of the whole system through the gateway.

Start the stack first:
    docker compose --env-file .env.example up --build -d
Then run from the repository root:
    python tests/e2e_compose.py

Covers the public REST matrix of all six services, all eight service-to-service
calls, blocked internal routes, other users' data, outages of a dependency
(services are stopped and started with docker compose) and data after a restart.
Only the Python standard library is used.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8080")
FRONTEND = os.environ.get("FRONTEND_URL", "http://localhost:5173")
COMPOSE = ["docker", "compose", "--env-file", os.environ.get("ENV_FILE", ".env.example")]
ADMIN = (os.environ.get("ADMIN_EMAIL", "admin@fittrack.local"), os.environ.get("ADMIN_PASSWORD", "change-me-admin"))

passed, failed = 0, []


def call(method, path, body=None, token=None, base=GATEWAY):
    request = urllib.request.Request(base + path, method=method)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    if body is not None:
        request.data = json.dumps(body).encode()
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read()
            try:
                return response.status, json.loads(raw) if raw else None
            except ValueError:
                return response.status, raw.decode(errors="replace")
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw) if raw else None
        except ValueError:
            return error.code, None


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
    subprocess.run([*COMPOSE, *args], check=True, capture_output=True)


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
    expect("GET /api/progress/latest", call("GET", "/api/progress/latest", token=ana), 200)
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
    status = expect("Goals -> Workout", call("GET", f"/api/goals/{weekly['id']}/status", token=ana), 200)
    check("weekly goal counts completed workout", status and status.get("completed") == 1, status)

    print("Nutrition (Nutrition -> User, User -> Nutrition)")
    meal = expect("Nutrition -> User (POST meal)", call("POST", "/api/meals", {"name": "Kosilo", "meal_date": today,
                  "items": [{"name": "Riž", "quantity": 2, "calories": 130, "protein": 3, "carbs": 28, "fat": 1}]}, ana), 201)
    overview = expect("User -> Nutrition (overview)", call("GET", f"/api/users/me/overview?date={today}", token=ana), 200)
    check("overview counts today's meal", overview and overview.get("mealsToday") == 1, overview)
    expect("other user's meal", call("GET", f"/api/meals/{meal['id']}", token=bor), 403)

    print("Internal routes are not public")
    for path in ("/users/" + ana_id, f"/exercises/{squat['id']}", "/progress/latest",
                 f"/meals/summary?date={today}", f"/workouts/completed?from={today}&to={today}"):
        expect(f"gateway hides {path.split('?')[0]}", call("GET", path, token=ana), 404)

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
    compose("start", "progress")
    compose("stop", "exercise")
    expect("add item with Exercise down", call("POST", f"/api/workouts/{open_workout['id']}/exercises",
           {"exerciseId": squat["id"], "sets": 1, "reps": 1}, ana), 503)
    compose("start", "exercise")
    compose("stop", "user")
    expect("meal with User down", call("POST", "/api/meals", {"name": "Večerja", "meal_date": today, "items": []}, ana), 503)
    compose("start", "user")
    wait_until(lambda: all_up(ana))

    print("Data survives a restart")
    compose("restart")
    check("services back after restart", wait_until(lambda: all_up(ana), 120))
    expect("login after restart", call("POST", "/api/auth/login", {"email": email, "password": "geslo-1234"}), 200)
    check("workout kept", call("GET", f"/api/workouts/{wid}", token=ana)[1].get("completedAt") is not None)
    check("weight kept", call("GET", "/api/progress/latest", token=ana)[1].get("weightKg") == 70)

    print("Account deletion")
    expect("DELETE /api/users/me", call("DELETE", "/api/users/me", token=bor), 204)
    expect("deleted user's old token", call("GET", "/api/users/me", token=bor), 401)
    expect("deleted user cannot log meals", call("POST", "/api/meals", {"name": "X", "meal_date": today, "items": []}, bor), 404)
    expect("DELETE weight", call("DELETE", f"/api/progress/{weight['id']}", token=ana), 204)

    print(f"\n{passed} passed, {len(failed)} failed")
    if failed:
        print("Failed: " + ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
