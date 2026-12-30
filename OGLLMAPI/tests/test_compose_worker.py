import re
from pathlib import Path


def test_worker_service_has_non_http_healthcheck():
    compose = Path(__file__).resolve().parents[1] / "docker-compose.yml"
    source = compose.read_text()
    match = re.search(r"(?ms)^  worker:\n(?P<body>.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)", source)

    assert match, "docker-compose.yml must define a worker service"
    worker_body = match.group("body")

    assert "healthcheck:" in worker_body
    assert "app.scheduler_worker" in worker_body
    assert "/livez" not in worker_body
