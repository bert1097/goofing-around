from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import pytest

from edgar_catalyst.client import EdgarClient

FIXTURES = Path(__file__).parent / "fixtures" / "edgar"
CIK = 1999001
ARCHIVE = FIXTURES / "www.sec.gov" / "Archives" / "edgar" / "data" / str(CIK)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any attempt to open a socket fails the test."""

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def offline_client() -> EdgarClient:
    return EdgarClient(offline=True, fixture_dir=FIXTURES)


def form4_bytes(accession: str, name: str = "form4.xml") -> bytes:
    return (ARCHIVE / accession.replace("-", "") / name).read_bytes()


def filing_html(accession: str, name: str) -> str:
    return (ARCHIVE / accession.replace("-", "") / name).read_text(encoding="utf-8")
