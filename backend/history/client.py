"""Kubernetes history adapter mounted only in the API replicas."""
import os
import sqlite3
import httpx
from .models import History

class Store:
    def __init__(self, path):
        self.client = httpx.Client(base_url="http://resilience-history:8000", timeout=3, trust_env=False,
                                  headers={"Authorization":"Bearer "+os.environ["HISTORY_TOKEN"]})

    def initialize(self):
        # Kubelet gates traffic on remote store readiness.
        pass

    def ready(self):
        try:
            self.client.get("/readyz").raise_for_status()
        except httpx.HTTPError as exc:
            raise sqlite3.OperationalError("History unavailable") from exc

    def record(self, event: History):
        self.client.post("/events",json=event.model_dump(mode="json")).raise_for_status()

    def read(self, kind, limit):
        result=self.client.get("/events",params={"kind":kind,"limit":limit})
        result.raise_for_status()
        return [History.model_validate(row) for row in result.json()]
