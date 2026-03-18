import gevent
import os
import random
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import requests
from locust import HttpUser, SequentialTaskSet, between, task, events

ADMIN_EMAIL    = os.getenv("ADMIN_EMAIL",    "aaa@aaa.ru")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Aaa123!")
API_HOST       = os.getenv("API_HOST",       "http://localhost:8000")
LOAD_DB_TASKS  = int(os.getenv("LOAD_DB_TASKS",10))
TASK_COUNT     = int(os.getenv("TASK_COUNT", 10))
SHARED         = {}

def _seed_tasks(base: str, headers: dict):
    # 1) нагрузка БД фиктивными задачами
    for _ in range(LOAD_DB_TASKS):
        requests.post(
            f"{base}/api/tasks/",
            json={
                "workshop_recipient_id": 1,
                "product_id": 1781,
                "count_total": 1,
            },
            headers=headers,
        )
    # 2) создаём план на случайную дату
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    rand_date = today + timedelta(days=random.randint(0, 30))
    exec_date = rand_date.isoformat().split("T")[0]
    plan_payload = {
        "execution_date": exec_date,
        "daily_plan_number": 1,
    }
    resp = requests.post(f"{base}/api/plans/", json=plan_payload, headers=headers)
    if resp.status_code in (200, 201):
        plan = resp.json()
        requests.put(
            f"{base}/api/plans/{plan['id']}/status",
            json={"status": "work"},
            headers=headers,
        )
    else:
        plan = None

    # 3) создаём продукты + «рабочие» задачи
    products = []
    for i in range(TASK_COUNT):
        p = {
            "name":        f"Продукт-{i}-{uuid4().hex[:6]}",
            "measure":     "psc",
            "workshop_id": 3,
            "code":        f"МН100{i}{uuid4().hex[:4]}",
        }
        r = requests.post(f"{base}/api/products/", json=p, headers=headers)
        if r.status_code in (200, 201):
            products.append(r.json())
    if plan:
        SHARED["plan_id"] = plan["id"]
    for prod in products:
        task_payload = {
            "workshop_recipient_id": 3,
            "product_id": prod["id"],
            "count_total": 10,
        }
        if plan:
            task_payload["plan_id"] = plan["id"]
        requests.post(f"{base}/api/tasks/", json=task_payload, headers=headers)

@events.test_start.add_listener
def start_seed_in_background(environment, **_kwargs):
    base = environment.host or API_HOST
    auth = requests.post(
        f"{base}/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    auth.raise_for_status()
    token = auth.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    gevent.spawn(_seed_tasks, base, headers)

class TaskProcessor(SequentialTaskSet):
    def on_start(self):
        r = self.client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        token = r.json().get("access_token")
        self.client.headers.update({"Authorization": f"Bearer {token}"})
        self.plan_id = SHARED.get("plan_id")

    @task
    def pause_random(self):
        params = {}
        if self.plan_id:
            params["plan_id"] = self.plan_id
        r = self.client.get("/api/tasks", params=params)
        vals = r.json().get("values", [])
        if not vals:
            return
        t = random.choice(vals)
        if t["status"] == "work":
            self.client.put(
                f"/api/tasks/{t['id']}/status",
                json={"status": "paused"},
            )

class TaskUser(HttpUser):
    host = API_HOST
    tasks = [TaskProcessor]
    wait_time = between(1, 2)
