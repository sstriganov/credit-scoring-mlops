import asyncio
import json
import os
import re
import secrets
import time
import uuid
from contextlib import asynccontextmanager, suppress
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from scoring import metrics
from scoring.features import transform
from scoring.registry import Registry, allocation, assignment
from scoring.store import Store

Status = Annotated[int, Field(ge=-2, le=8)]
Bill = Annotated[int, Field(ge=-10000000, le=10000000)]
Payment = Annotated[int, Field(ge=0, le=10000000)]


class Application(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    client_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    limit_bal: int = Field(ge=1, le=10000000)
    status: list[Status] = Field(min_length=6, max_length=6)
    bill: list[Bill] = Field(min_length=6, max_length=6)
    paid: list[Payment] = Field(min_length=6, max_length=6)


def log(event, level="INFO", **data):
    print(json.dumps({"event": event, "level": level, **data}), flush=True)


def sync(registry, store):
    for action in ("model", "report"):
        try:
            if action == "model":
                registry.refresh(store)
            else:
                report = store.json("reports/latest.json", {})
                if report:
                    metrics.update(report)
        except Exception as error:
            log("refresh_failed", "ERROR", source=action, error=type(error).__name__)


async def refresh(registry, store):
    interval = max(5, int(os.getenv("REFRESH_SECONDS", "60")))
    while True:
        await asyncio.to_thread(sync, registry, store)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app):
    app.state.demo = os.getenv("LOCAL_DEMO") == "1"
    app.state.key = os.getenv("API_KEY", "")
    if not app.state.demo and not re.fullmatch("[A-Za-z0-9_-]{32,128}", app.state.key):
        raise RuntimeError("Укажите API_KEY из 32..128 букв, цифр, '-' и '_'")
    app.state.registry = Registry()
    app.state.percent = allocation()
    app.state.shadow = os.getenv("SHADOW", "true").lower() == "true"
    worker = asyncio.create_task(refresh(app.state.registry, Store()))
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


app = FastAPI(title="Credit scoring", version="2.0", lifespan=lifespan)


@app.middleware("http")
async def measure(request: Request, call_next):
    if request.url.path != "/api/predict":
        return await call_next(request)
    start = time.perf_counter()
    request_id = uuid.uuid4().hex
    try:
        response = await call_next(request)
    except Exception as exc:
        log("prediction_error", "ERROR", error=type(exc).__name__, request_id=request_id)
        response = Response(status_code=500)
    elapsed = time.perf_counter() - start
    metrics.REQUESTS.labels(str(response.status_code)).inc()
    metrics.DURATION.observe(elapsed)
    response.headers["X-Request-ID"] = request_id
    log(
        "predict",
        "ERROR" if response.status_code >= 500 else "INFO",
        request_id=request_id,
        status=response.status_code,
        latency_ms=round(elapsed * 1000, 3),
        **getattr(request.state, "summary", {}),
    )
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    return {"versions": {v: m.version for v, m in app.state.registry.active.items()}}


@app.get("/metrics", include_in_schema=False)
def prometheus():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/predict")
def score(item: Application, request: Request, x_api_key: str = Header(default="")):
    if not app.state.demo and not secrets.compare_digest(
        x_api_key.encode(), app.state.key.encode()
    ):
        raise HTTPException(401, "Нужен корректный ключ API")
    registry = app.state.registry
    models = registry.active
    variant = assignment(item.client_id, app.state.percent)
    x = transform([item.limit_bal, *item.status, *item.bill, *item.paid])
    probability = models[variant].score(x)
    decision = int(probability >= registry.threshold)
    version = models[variant].version
    metrics.DECISIONS.labels(variant, version, str(decision)).inc()
    metrics.PROBABILITY.labels(variant).observe(probability)
    if app.state.shadow:
        try:
            other = models["B" if variant == "A" else "A"].score(x)
            if int(other >= registry.threshold) != decision:
                metrics.DISAGREEMENTS.inc()
        except Exception as exc:
            log("shadow_error", "ERROR", error=type(exc).__name__)
    request.state.summary = {
        "variant": variant,
        "decision": decision,
        "version": version,
    }
    return {
        "variant": variant,
        "model_version": version,
        "probability": probability,
        "threshold": registry.threshold,
        "prediction": decision,
    }


if os.getenv("LOCAL_DEMO") == "1":
    app.mount("/", StaticFiles(directory="frontend/public", html=True))
