"""Client for the Registrar REST API (R5): paging, retries, and error handling."""
import logging
import re
import time

import requests

from . import config

log = logging.getLogger(__name__)

STUDENT_ID_PATTERN = re.compile(r"[0-9]{4}-[0-9]{5}")
REQUIRED_FIELDS = ("student_id", "last_name", "first_name", "program_code",
                   "program_name", "year_level", "email", "status")
MAX_PAGES = 100          # safety limit so a faulty server can never trap us in a loop
MAX_RETRY_WAIT = 10      # never wait longer than this many seconds between attempts


class RegistrarError(Exception):
    """Base class: every Registrar problem is a kind of RegistrarError."""


class RegistrarAuthError(RegistrarError):
    """401: the API key is missing or wrong."""


class RegistrarNotFoundError(RegistrarError):
    """404: the student does not exist."""


class RegistrarRequestError(RegistrarError):
    """400: the Registrar says our request was invalid."""


class RegistrarUnavailableError(RegistrarError):
    """Timeout, no connection, or a 5xx error that kept happening after retries."""


class RegistrarDataError(RegistrarError):
    """The Registrar answered, but the data is not valid JSON or has the wrong shape."""


class RegistrarClient:
    def __init__(self, base_url=None, api_key=None, timeout=(3, 10), max_attempts=3, sleep=time.sleep):
        self.base_url = (base_url or config.REGISTRAR_API_URL).rstrip("/")
        self.api_key = config.REGISTRAR_API_KEY if api_key is None else api_key
        self.timeout = timeout            # (seconds to connect, seconds to wait for a reply)
        self.max_attempts = max_attempts
        self.sleep = sleep

    # ----- public methods -------------------------------------------------

    def fetch_student(self, student_id):
        """Return one student record. Raises RegistrarNotFoundError if unknown."""
        if not isinstance(student_id, str) or not STUDENT_ID_PATTERN.fullmatch(student_id):
            raise ValueError("Student ID must look like 2026-12345")
        return self._validate_student(self._get_json(f"/students/{student_id}"))

    def fetch_all_students(self, size=20):
        """Walk through every page and return the complete, validated student list."""
        students = []
        page = 1
        while True:
            body = self._get_json("/students", {"page": page, "size": size})
            if not isinstance(body, dict) or not isinstance(body.get("data"), list) or "has_next" not in body:
                raise RegistrarDataError("Student list response has the wrong shape")
            students.extend(self._validate_student(record) for record in body["data"])
            if not body["has_next"]:
                break
            page += 1
            if page > MAX_PAGES:
                raise RegistrarDataError("Too many pages; stopping to be safe")

        ids = [s["student_id"] for s in students]
        if len(set(ids)) != len(ids):
            raise RegistrarDataError("Registrar returned duplicate student IDs")
        if body.get("total") != len(students):
            raise RegistrarDataError(f"Registrar said total={body.get('total')} but we received {len(students)}")
        return students

    # ----- internal helpers -----------------------------------------------

    def _get_json(self, path, params=None):
        """GET one URL with retries. Returns parsed JSON or raises a RegistrarError."""
        url = f"{self.base_url}{path}"
        problem = "unknown problem"

        for attempt in range(1, self.max_attempts + 1):
            wait = attempt  # default wait: 1 second, then 2, then 3 ...
            try:
                response = requests.get(url, params=params, timeout=self.timeout,
                                        headers={"X-API-Key": self.api_key})
            except requests.Timeout:
                problem = "the request timed out"
            except requests.ConnectionError:
                problem = "could not connect to the Registrar"
            else:
                status = response.status_code
                if status == 200:
                    return self._parse_json(response)
                if status == 401:
                    raise RegistrarAuthError("Registrar rejected the API key (401)")
                if status == 404:
                    raise RegistrarNotFoundError("Registrar says this record does not exist (404)")
                if status == 400:
                    raise RegistrarRequestError(f"Registrar rejected the request (400): {self._error_text(response)}")
                if status >= 500:
                    problem = f"the Registrar returned {status}"
                    wait = self._retry_after(response, default=wait)
                else:
                    raise RegistrarError(f"Unexpected response status {status}")

            if attempt < self.max_attempts:
                log.warning("Registrar attempt %d/%d failed (%s); retrying in %ss",
                            attempt, self.max_attempts, problem, wait)
                self.sleep(wait)

        raise RegistrarUnavailableError(f"Registrar unavailable: {problem} (after {self.max_attempts} attempts)")

    @staticmethod
    def _parse_json(response):
        try:
            return response.json()
        except ValueError:
            raise RegistrarDataError("Registrar response was not valid JSON") from None

    @staticmethod
    def _error_text(response):
        try:
            return str(response.json().get("error", "no details"))
        except (ValueError, AttributeError):
            return "no details"

    @staticmethod
    def _retry_after(response, default):
        """Use the Retry-After header if it is a sensible number, otherwise the default."""
        value = response.headers.get("Retry-After", "")
        if value.isdigit():
            return min(int(value), MAX_RETRY_WAIT)
        return default

    @staticmethod
    def _validate_student(record):
        if not isinstance(record, dict):
            raise RegistrarDataError("Student record is not a JSON object")
        missing = [name for name in REQUIRED_FIELDS if name not in record]
        if missing:
            raise RegistrarDataError(f"Student record is missing fields: {', '.join(missing)}")
        if not isinstance(record["student_id"], str) or not STUDENT_ID_PATTERN.fullmatch(record["student_id"]):
            raise RegistrarDataError(f"Student record has a bad student_id: {record['student_id']!r}")
        if not isinstance(record["year_level"], int):
            raise RegistrarDataError("Student record has a non-integer year_level")
        return record