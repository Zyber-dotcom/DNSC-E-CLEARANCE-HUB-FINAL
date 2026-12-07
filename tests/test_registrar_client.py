"""Registrar client tests using a small fake server.
Run from the project root with:  python -m tests.test_registrar_client
"""
import json
import logging
import re
import socket
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from app.registrar_client import (
    RegistrarAuthError, RegistrarClient, RegistrarDataError, RegistrarNotFoundError,
    RegistrarRequestError, RegistrarUnavailableError,
)

logging.disable(logging.CRITICAL)  # the client logs a warning on every retry; keep test output clean

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def make_student(number, **changes):
    record = {
        "student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan",
        "middle_initial": "A", "program_code": "IT", "program_name": "BS Information Technology",
        "year_level": 2, "email": f"student{number}@dnsc.edu.ph", "status": "ENROLLED",
    }
    record.update(changes)
    return record


class FakeRegistrar(BaseHTTPRequestHandler):
    """A pretend Registrar. server.mode decides how it misbehaves."""

    def log_message(self, *args):
        pass  # keep the test output clean

    def reply(self, status, body, headers=None, raw=False):
        data = body if raw else json.dumps(body).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # the client already gave up waiting (that is what the timeout test wants)

    def do_GET(self):
        server = self.server
        server.hits += 1
        mode = server.mode

        if mode == "slow":
            time.sleep(1.0)
            return self.reply(200, {"data": [], "has_next": False, "total": 0})
        if mode == "bad_json":
            return self.reply(200, b"<html>this is not json</html>", raw=True)
        if mode == "always_503":
            return self.reply(503, {"error": "busy"}, {"Retry-After": "1"})
        if mode == "once_503" and server.hits == 1:
            return self.reply(503, {"error": "busy"}, {"Retry-After": "1"})
        if mode == "unauthorized":
            return self.reply(401, {"error": "bad key"})
        if mode == "bad_request":
            return self.reply(400, {"error": "nope, bad request"})
        if mode == "wrong_shape":
            return self.reply(200, {"hello": "world"})

        # Normal behaviour: serve students from server.students
        url = urlparse(self.path)
        match = re.fullmatch(r"/api/v1/students/(\d{4}-\d{5})", url.path)
        if match:
            found = [s for s in server.students if s["student_id"] == match.group(1)]
            return self.reply(200, found[0]) if found else self.reply(404, {"error": "student not found"})

        query = parse_qs(url.query)
        page = int(query.get("page", ["1"])[0])
        size = int(query.get("size", ["10"])[0])
        start = (page - 1) * size
        total = len(server.students) if server.reported_total is None else server.reported_total
        return self.reply(200, {"page": page, "size": size, "total": total,
                                "has_next": start + size < len(server.students),
                                "data": server.students[start:start + size]})


@contextmanager
def fake_registrar(mode="ok", students=None, reported_total=None):
    """Start the fake server on a free port. Gives back (server, client, waits)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeRegistrar)
    server.mode = mode
    server.students = students if students is not None else [make_student(n) for n in range(1, 6)]
    server.reported_total = reported_total
    server.hits = 0
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    waits = []  # the client calls waits.append(seconds) instead of really sleeping
    client = RegistrarClient(base_url=f"http://127.0.0.1:{server.server_port}/api/v1",
                             api_key="test-key", timeout=(1, 0.5), max_attempts=3, sleep=waits.append)
    try:
        yield server, client, waits
    finally:
        server.shutdown()
        server.server_close()


def error_raised(func, *args, **kwargs):
    """Return the class of the error that func raised, or None if it raised nothing."""
    try:
        func(*args, **kwargs)
    except Exception as error:
        return type(error)
    return None


# --- normal behaviour -----------------------------------------------------
with fake_registrar() as (server, client, waits):
    students = client.fetch_all_students(size=2)
    check("paging: 5 students over 3 pages are all collected",
          [s["student_id"] for s in students] == [f"2026-0000{n}" for n in range(1, 6)] and server.hits == 3)

with fake_registrar() as (server, client, waits):
    check("fetch_student returns the validated record", client.fetch_student("2026-00003")["email"] == "student3@dnsc.edu.ph")

with fake_registrar() as (server, client, waits):
    check("unknown student gives RegistrarNotFoundError without retrying",
          error_raised(client.fetch_student, "9999-99999") is RegistrarNotFoundError and server.hits == 1)

with fake_registrar() as (server, client, waits):
    check("bad ID format is refused before any request is sent",
          error_raised(client.fetch_student, "../admin") is ValueError and server.hits == 0)

# --- temporary failures are retried ---------------------------------------
with fake_registrar("always_503") as (server, client, waits):
    check("503 forever: 3 attempts, then RegistrarUnavailableError",
          error_raised(client.fetch_all_students) is RegistrarUnavailableError and server.hits == 3)
    check("client waited as the Retry-After header asked", waits == [1, 1])

with fake_registrar("once_503") as (server, client, waits):
    students = client.fetch_all_students()
    check("one 503 then success: the retry recovers", len(students) == 5 and server.hits == 2)

with fake_registrar("slow") as (server, client, waits):
    check("server too slow (timeout): retried, then RegistrarUnavailableError",
          error_raised(client.fetch_all_students) is RegistrarUnavailableError and server.hits == 3)

sock = socket.socket()
sock.bind(("127.0.0.1", 0))
closed_port = sock.getsockname()[1]
sock.close()  # nothing is listening on this port any more
waits = []
offline = RegistrarClient(base_url=f"http://127.0.0.1:{closed_port}/api/v1", api_key="k",
                          timeout=(1, 1), max_attempts=3, sleep=waits.append)
check("nothing listening: RegistrarUnavailableError after waiting 1s then 2s",
      error_raised(offline.fetch_all_students) is RegistrarUnavailableError and waits == [1, 2])

# --- permanent failures are NOT retried -----------------------------------
with fake_registrar("unauthorized") as (server, client, waits):
    check("401 gives RegistrarAuthError with a single request",
          error_raised(client.fetch_all_students) is RegistrarAuthError and server.hits == 1)

with fake_registrar("bad_request") as (server, client, waits):
    check("400 gives RegistrarRequestError with a single request",
          error_raised(client.fetch_all_students) is RegistrarRequestError and server.hits == 1)

# --- bad data ---------------------------------------------------------------
with fake_registrar("bad_json") as (server, client, waits):
    check("invalid JSON gives RegistrarDataError with a single request",
          error_raised(client.fetch_all_students) is RegistrarDataError and server.hits == 1)

with fake_registrar("wrong_shape") as (server, client, waits):
    check("JSON with the wrong shape gives RegistrarDataError",
          error_raised(client.fetch_all_students) is RegistrarDataError)

broken = make_student(2)
del broken["email"]
with fake_registrar(students=[make_student(1), broken]) as (server, client, waits):
    check("record missing a required field is rejected", error_raised(client.fetch_all_students) is RegistrarDataError)

with fake_registrar(students=[make_student(1, student_id="2026-1")]) as (server, client, waits):
    check("malformed student_id is rejected", error_raised(client.fetch_all_students) is RegistrarDataError)

with fake_registrar(students=[make_student(1, year_level="3")]) as (server, client, waits):
    check("year_level that is text instead of a number is rejected",
          error_raised(client.fetch_all_students) is RegistrarDataError)

with fake_registrar(students=[make_student(1), make_student(1)]) as (server, client, waits):
    check("duplicate student IDs are rejected", error_raised(client.fetch_all_students) is RegistrarDataError)

with fake_registrar(reported_total=99) as (server, client, waits):
    check("total that does not match what we received is rejected",
          error_raised(client.fetch_all_students) is RegistrarDataError)

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)