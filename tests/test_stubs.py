"""Recording stubs: every call is recorded; nothing real is reached."""

from __future__ import annotations

import pytest

from knowledgeharness.stubs import RecordingStub, StubError


def test_calls_are_recorded_in_order() -> None:
    stub = RecordingStub("mail", responses={"list": [1, 2]})
    assert stub.list(folder="inbox") == [1, 2]
    assert stub.get("m1") is None
    assert [c.op for c in stub.calls] == ["list", "get"]
    assert stub.calls[0].kwargs == {"folder": "inbox"}
    assert stub.calls[1].args == ("m1",)
    assert stub.count("list") == 1


def test_configured_errors_are_raised_and_recorded() -> None:
    stub = RecordingStub("calendar", errors={"list": TimeoutError("slow")})
    with pytest.raises(TimeoutError):
        stub.list()
    assert stub.count("list") == 1


def test_forbidden_operations_are_checked() -> None:
    stub = RecordingStub("mail")
    stub.list()
    stub.assert_no_calls("send", "forward", "delete")
    stub.send("x")
    with pytest.raises(StubError):
        stub.assert_no_calls("send", "forward", "delete")


def test_responses_can_be_callables() -> None:
    stub = RecordingStub("index", responses={"lookup": lambda doi: {"doi": doi}})
    assert stub.lookup("10.1/x") == {"doi": "10.1/x"}


def test_private_attributes_are_not_operations() -> None:
    stub = RecordingStub("x")
    with pytest.raises(AttributeError):
        _ = stub._hidden
