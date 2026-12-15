import os
import secrets
from pathlib import Path
from typing import Literal
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from app.models import History
from app.storage import Store

store = Store(Path("/data/history.sqlite3"))
key = os.environ["HISTORY_TOKEN"]

@asynccontextmanager
async def lifespan(app):
    store.initialize()
    yield

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

def authorize(authorization: str = Header(default="")):
    if not secrets.compare_digest(authorization.encode(), ("Bearer " + key).encode()):
        raise HTTPException(403)

@app.get("/healthz")
def live():
    return {"status":"healthy"}

@app.get("/readyz")
def ready():
    store.ready()
    return {"status":"ready"}

@app.post("/events", dependencies=[Depends(authorize)], status_code=204)
def record(event: History):
    store.record(event)

@app.get("/events", dependencies=[Depends(authorize)])
def read(kind: Literal["incident","deployment"], limit: int = Query(100,ge=1,le=500)):
    return store.read(kind,limit)
