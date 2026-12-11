"""The dashboard serves the report: `report --serve` over HTTP.

Every request rescans the ExperimentBatch files; the page is the same
report data the CLI renders, headed by the coverage gate verdict.
"""

from __future__ import annotations

import http.client
import threading
from typing import TYPE_CHECKING

import pytest

from computronium.measure.cli import main, make_server

if TYPE_CHECKING:
    from pathlib import Path


def _get(port: int, path: str) -> tuple[int, str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.request("GET", path)
    response = conn.getresponse()
    body = response.read().decode()
    conn.close()
    return response.status, body


@pytest.mark.timeout(300)
def test_the_dashboard_serves_the_report_live(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    assert (
        main([
            "measure",
            "--task",
            "xor",
            "--seeds",
            "1",
            "--epochs",
            "1",
            "--workers",
            "1",
            "--device",
            "cpu",
            "--results-dir",
            str(results_dir),
        ])
        == 0
    )

    server = make_server(results_dir, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, body = _get(port, "/")
        assert status == 200
        assert "Coverage gate" in body
        assert "xor" in body

        status, body = _get(port, "/tests")
        assert status == 200
        assert "tests" in body
    finally:
        server.shutdown()
        server.server_close()
