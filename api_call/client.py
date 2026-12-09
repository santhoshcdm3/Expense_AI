"""HTTP client used by router.py to call the FastAPI app in db/API.py."""

import os
import requests


class ExpenseAPIClient:
    def __init__(self, base_url=None, timeout=60):
        self.base_url = (
            base_url
            or os.getenv("EXPENSE_API_URL", "http://127.0.0.1:8000")
        ).rstrip("/")
        self.timeout = timeout

    def _request(self, method, endpoint, payload=None):
        url = f"{self.base_url}{endpoint}"
        response = requests.request(
            method=method,
            url=url,
            json=payload,
            headers={"Accept": "application/json"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def add_expense(self, payload):
        return self._request("POST", "/add-exp", payload)

    def fetch_expenses(self):
        return self._request("GET", "/fetch-exp-day3")

    def fetch_splits(self):
        return self._request("GET", "/fetch-expspt-day3")

    def sync_oracle_mongodb(self):
        return self._request("POST", "/sync-oracle-mongodb")

    def health(self):
        return self._request("GET", "/health")
