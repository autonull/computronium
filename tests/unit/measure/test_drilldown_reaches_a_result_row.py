"""Drilldown reaches a result row: state → evidence → the full record.

From the state map an entry's evidence link opens the result's own
page: system, conditions, metrics, curve and error.
"""

from __future__ import annotations

import html as html_module
import http.client
import re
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
def test_drilldown_from_state_reaches_one_result_row(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    assert (
        main([
            "measure",
            "--task",
            "xor",
            "--seeds",
            "1",
            "--epochs",
            "2",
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
        status, body = _get(port, "/state?task=xor")
        assert status == 200
        match = re.search(r'href="(/result[^"]+)"', body)
        assert match is not None, "state page names no evidence row"

        status, detail = _get(port, html_module.unescape(match.group(1)))
        assert status == 200
        assert "val_acc" in detail
        assert "ok" in detail
    finally:
        server.shutdown()
        server.server_close()
