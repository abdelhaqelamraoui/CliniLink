import re

import httpx


def count(text: str, method: str, service: str, status: str) -> float:
    pattern = rf'gateway_requests_total{{method="{method}",service="{service}",status="{status}"}} (\S+)'
    found = re.search(pattern, text)
    return float(found.group(1)) if found else 0.0


async def test_metrics_count_requests_per_service_and_status(client: httpx.AsyncClient) -> None:
    before = (await client.get("/metrics")).text
    await client.get("/api/v1/doctors")  # public route, answered by the fake network
    await client.get("/api/v1/no-such-service")
    await client.post("/api/v1/resources", json={})  # needs a token: 401, still counted for its service
    response = await client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    after = response.text
    assert count(after, "GET", "doctor-availability-service", "200") == count(
        before, "GET", "doctor-availability-service", "200") + 1
    assert count(after, "GET", "none", "404") == count(before, "GET", "none", "404") + 1
    assert count(after, "POST", "queue-resource-service", "401") == count(
        before, "POST", "queue-resource-service", "401") + 1
    assert "gateway_request_duration_seconds_bucket" in after
