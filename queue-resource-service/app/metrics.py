"""Prometheus metrics (report section 10.4), served at GET /metrics.

- HTTP: request rate, latency (p95 from the histogram) and error rate per route
- Events: processed messages per outcome, and the lag between the appointment change
  (occurred_at) and the queue being updated
- Real-time: time to push a snapshot, and connected WebSocket clients (NFR9)"""
import time

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, Info, generate_latest

from app import __version__

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5)
LAG_BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300)

SERVICE_INFO = Info("queue_service", "Service version")
SERVICE_INFO.info({"version": __version__})

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "HTTP request duration", ["method", "route"],
                         buckets=LATENCY_BUCKETS)

EVENTS = Counter("queue_events_total", "Appointment events received, by outcome", ["outcome"])
EVENT_LAG = Histogram("queue_event_lag_seconds",
                      "Time from the appointment change (occurred_at) to the queue update being committed",
                      buckets=LAG_BUCKETS)
PUSH_DURATION = Histogram("queue_push_duration_seconds", "Time to build and publish changed queue snapshots",
                          buckets=LATENCY_BUCKETS)
WS_CLIENTS = Gauge("queue_websocket_clients", "Connected WebSocket clients")
CALL_NEXT = Counter("queue_call_next_total", "Call-next requests, by result", ["result"])
BROKER_CONNECTED = Gauge("queue_broker_connected", "1 when the RabbitMQ consumer is connected")


async def track_http(request: Request, call_next):
    if request.url.path == "/metrics":
        return await call_next(request)
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # Route template (/api/v1/queues/doctors/{doctor_id}) keeps label cardinality bounded.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        HTTP_REQUESTS.labels(request.method, route, str(status)).inc()
        HTTP_LATENCY.labels(request.method, route).observe(time.perf_counter() - start)


router = APIRouter(tags=["health"])


@router.get("/metrics", summary="Prometheus metrics", include_in_schema=False)
async def metrics() -> Response:
    from app.consumer import consumer

    BROKER_CONNECTED.set(1 if consumer.connected else 0)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
