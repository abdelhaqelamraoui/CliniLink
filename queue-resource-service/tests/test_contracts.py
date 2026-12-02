"""The committed contracts must match the code (report section 6: contract changes are reviewed)."""
import tomllib
from pathlib import Path

import yaml

from app import __version__
from app.events import _ACTIONS, AppointmentPayload, EventEnvelope, event_action

ROOT = Path(__file__).resolve().parent.parent
ASYNCAPI = yaml.safe_load((ROOT / "contracts" / "asyncapi.yaml").read_text())


def test_openapi_file_is_up_to_date():
    from scripts.export_openapi import render

    committed = (ROOT / "contracts" / "openapi.yaml").read_text()
    assert committed == render(), "contracts/openapi.yaml is stale: run scripts/export_openapi.py (see README)"


def test_versions_agree():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["version"] == __version__ == ASYNCAPI["info"]["version"]


def test_openapi_documents_auth_and_problem_details():
    from app.main import app

    spec = app.openapi()
    assert spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    call_next = spec["paths"]["/api/v1/queues/{queue_id}/call-next"]["post"]
    assert {"200", "400", "401", "403", "404", "409", "503"} <= set(call_next["responses"])
    assert "422" not in call_next["responses"]
    assert call_next["responses"]["409"]["content"] == {
        "application/problem+json": {"schema": {"$ref": "#/components/schemas/ProblemDetails"}}}
    assert call_next["security"] == [{"HTTPBearer": []}]


def test_asyncapi_lists_exactly_the_routing_keys_the_consumer_handles():
    names = {m["name"] for m in ASYNCAPI["components"]["messages"].values()}
    assert names == {f"appointment.{k}" for k in _ACTIONS}


def test_asyncapi_examples_are_accepted_by_the_consumer():
    for msg in ASYNCAPI["components"]["messages"].values():
        for example in msg.get("examples", []):
            env = EventEnvelope.model_validate(example["payload"])
            assert event_action(msg["name"], env.event_type) is not None
            if msg["payload"]["$ref"].endswith("EnvelopeWithAppointment"):
                AppointmentPayload.model_validate(env.payload)
