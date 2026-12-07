"""Tries the Registrar client against the running mock server, including the error cases."""
import logging
from collections import Counter

from app.registrar_client import RegistrarClient, RegistrarError

logging.basicConfig(level=logging.WARNING, format="    [%(levelname)s] %(message)s")


def attempt(label, action):
    """Run one scenario and print the result or the error it raised."""
    print(f"\n{label}")
    try:
        print("  OK:", action())
    except (RegistrarError, ValueError) as error:
        print(f"  {type(error).__name__}: {error}")


client = RegistrarClient()


def all_students():
    students = client.fetch_all_students()
    counts = Counter(s["status"] for s in students)
    return f"{len(students)} students; by status: {dict(counts)}"


def one_student():
    s = client.fetch_student("2023-59928")
    return f"{s['last_name']}, {s['first_name']} ({s['program_code']}, year {s['year_level']})"


attempt("1. Fetch every student (all pages)", all_students)
attempt("2. Fetch one student by ID", one_student)
attempt("3. Unknown student ID (expect 404)", lambda: client.fetch_student("9999-99999"))
attempt("4. Wrong API key (expect 401)", lambda: RegistrarClient(api_key="wrong-key").fetch_all_students())
attempt("5. Page size 21 (expect 400)", lambda: client.fetch_all_students(size=21))
attempt("6. Bad ID format (stopped before any request)", lambda: client.fetch_student("abc"))
attempt("7. Registrar not running (expect retries, then unavailable)",
        lambda: RegistrarClient(base_url="http://127.0.0.1:9/api/v1").fetch_all_students())


def hammer():
    """Send 12 quick requests. The mock answers every 10th request with a 503."""
    for _ in range(12):
        client.fetch_student("2023-59928")
    return "all 12 requests eventually succeeded"


attempt("8. Many requests in a row (the mock sends one 503; expect a retry)", hammer)