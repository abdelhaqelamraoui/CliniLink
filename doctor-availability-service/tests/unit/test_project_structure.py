from importlib import import_module

import pytest


@pytest.mark.parametrize(
    "package",
    [
        "app",
        "app.domain",
        "app.domain.entities",
        "app.domain.services",
        "app.domain.value_objects",
        "app.application",
        "app.application.ports",
        "app.application.services",
        "app.application.use_cases",
        "app.infrastructure",
        "app.infrastructure.integrations",
        "app.infrastructure.persistence",
        "app.presentation",
        "app.presentation.api",
    ],
)
def test_application_package_is_importable(package: str) -> None:
    imported_package = import_module(package)

    assert imported_package is not None
