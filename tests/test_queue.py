import time
from unittest.mock import MagicMock
from src.pipeline.queue import RateLimitedQueue

def test_queue_respects_rate_limit():
    call_times = []
    def mock_fn(x):
        call_times.append(time.monotonic())
        return f"result-{x}"

    q = RateLimitedQueue(requests_per_minute=120)
    results = q.process_batch([1, 2, 3], mock_fn)
    assert len(results) == 3
    assert results == ["result-1", "result-2", "result-3"]
    if len(call_times) >= 2:
        gap = call_times[1] - call_times[0]
        assert gap >= 0.4

def test_queue_handles_errors():
    def flaky_fn(x):
        if x == 2:
            raise ValueError("Boom")
        return f"ok-{x}"

    q = RateLimitedQueue(requests_per_minute=600)
    results = q.process_batch([1, 2, 3], flaky_fn)
    assert results[0] == "ok-1"
    assert results[1] is None
    assert results[2] == "ok-3"

def test_queue_empty_batch():
    q = RateLimitedQueue(requests_per_minute=60)
    results = q.process_batch([], lambda x: x)
    assert results == []
