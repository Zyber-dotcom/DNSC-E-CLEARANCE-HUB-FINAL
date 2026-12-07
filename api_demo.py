"""Uses the Hub API the way a real client (the UI, or Postman) would.

Start the server first, in another terminal:   python run.py
Then run this:                                 python api_demo.py
"""
import os

import requests

from app import config  # noqa: F401  (loads the passwords from .env)

BASE = "http://127.0.0.1:5000/api"


def call(label, method, path, token=None, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = requests.request(method, BASE + path, headers=headers, timeout=10, **kwargs)
    except requests.ConnectionError:
        raise SystemExit("Cannot reach the server. Start it first, in another terminal:  python run.py")
    body = response.json() if response.content else None
    print(f"  {label:<46} HTTP {response.status_code}")
    return response.status_code, body


def login(username, password_name):
    status, body = call(f"login as {username}", "POST", "/login",
                        json={"username": username, "password": os.environ.get(password_name, "")})
    return body["token"] if status == 200 else None


print("1. Open endpoint and a failed login")
call("GET /health (no login needed)", "GET", "/health")
call("POST /login with a wrong password", "POST", "/login", json={"username": "navarro.mark", "password": "wrong-password"})

print("\n2. A student")
token = login("navarro.mark", "SEED_STUDENT_PASSWORD")
_, me = call("GET /me", "GET", "/me", token)
print(f"      -> {me['username']}, role {me['role']}, student {me['student_id']}")
_, mine = call("GET /clearance/2026-29417 (own record)", "GET", "/clearance/2026-29417", token)
print(f"      -> overall {mine['overall_status']}: " + ", ".join(f"{o['office_code']} {o['status']}" for o in mine["offices"]))
call("GET /clearance/2024-46072 (someone else)", "GET", "/clearance/2024-46072", token)
call("GET /clearance/2024-99999 (does not exist)", "GET", "/clearance/2024-99999", token)
call("GET /clearance (the full list)", "GET", "/clearance", token)
call("GET /clearance/2026-29417 without a token", "GET", "/clearance/2026-29417")

print("\n3. A student on hold sees every reason")
rhea = login("santos.rhea", "SEED_STUDENT_PASSWORD")
_, hold = call("GET /clearance/2024-46072 (own record)", "GET", "/clearance/2024-46072", rhea)
for item in hold["holds"]:
    print(f"      -> {item['office_code']}: {item['reason']}")

print("\n4. Library staff")
staff = login("staff_library", "SEED_STAFF_PASSWORD")
_, seen = call("GET /clearance/2024-46072 (any student)", "GET", "/clearance/2024-46072", staff)
for item in seen["holds"]:
    print(f"      -> {item['office_code']}: {item['reason']}")
_, listing = call("GET /clearance?hold_office=LIBRARY", "GET", "/clearance?hold_office=LIBRARY&size=3", staff)
print(f"      -> {listing['total']} students on hold at the Library; first {len(listing['items'])}: "
      + ", ".join(i["student_id"] for i in listing["items"]))
call("GET /clearance?hold_office=ACCOUNTING", "GET", "/clearance?hold_office=ACCOUNTING", staff)

print("\n5. Admin")
admin = login("admin1", "SEED_ADMIN_PASSWORD")
_, everyone = call("GET /clearance (everyone)", "GET", "/clearance?size=50", admin)
_, holds = call("GET /clearance?status=HOLD", "GET", "/clearance?status=HOLD", admin)
print(f"      -> {everyone['total']} students, {holds['total']} on hold")
call("GET /clearance?status=MAYBE (bad parameter)", "GET", "/clearance?status=MAYBE", admin)

print("\n6. Logout")
for who, tok in (("student", token), ("Rhea", rhea), ("staff", staff), ("admin", admin)):
    call(f"POST /logout ({who})", "POST", "/logout", tok)
call("GET /me with the logged-out student token", "GET", "/me", token)