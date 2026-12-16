import copy
import pickle

from apidly.errors import ApiError, ConflictError


def _same(a, b):
    assert type(a) is type(b)
    assert str(a) == str(b)
    for k in ("status", "code", "message", "request_id", "retry_after", "body", "fields", "docs_url", "alternatives", "details"):
        assert getattr(a, k) == getattr(b, k)


def _make(cls):
    return cls(
        409, "plan_unavailable", "No plan.", "req_1", 2.5, {"x": 1},
        [{"path": "a", "message": "b"}], "https://d", [{"planId": "p"}], {"unmet": ["gpu"]},
    )


def test_api_error_round_trips():
    for cls in (ApiError, ConflictError):
        e = _make(cls)
        _same(e, pickle.loads(pickle.dumps(e)))
        _same(e, copy.copy(e))
        _same(e, copy.deepcopy(e))


def test_minimal_error_round_trips():
    e = ApiError(500, "boom", "Broke")
    _same(e, pickle.loads(pickle.dumps(e)))
