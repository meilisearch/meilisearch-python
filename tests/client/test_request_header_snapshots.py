import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest
import requests

import meilisearch
from meilisearch._httprequests import HttpRequests
from meilisearch.config import Config
from meilisearch.errors import MeilisearchApiError

BASE_URL = "http://meili.invalid"
TASK_RESPONSE = {
    "taskUid": 1,
    "indexUid": "books",
    "status": "enqueued",
    "type": "documentAdditionOrUpdate",
    "enqueuedAt": "2026-12-09T00:00:00.000000Z",
}
CONTENT_TYPES = {
    "json": "application/json",
    "csv": "text/csv",
    "ndjson": "application/x-ndjson",
}


# These HTTP transport unit tests create no server state. Override the repository's
# integration cleanup fixtures only in this module.
@pytest.fixture
def clear_indexes():
    """No remote indexes are created by these unit tests."""


@pytest.fixture
def clear_webhooks():
    """No remote webhooks are created by these unit tests."""


@pytest.fixture
def clear_all_tasks():
    """No remote tasks are created by these unit tests."""


class RecordingAdapter(requests.adapters.BaseAdapter):
    def __init__(self):
        self.requests = []
        self.status = 200
        self.body = TASK_RESPONSE

    def send(self, request, **kwargs):
        assert request.url.startswith(BASE_URL + "/")
        self.requests.append(request)
        response = requests.Response()
        response.status_code = self.status
        response.url = request.url
        response.request = request
        response.headers["Content-Type"] = "application/json"
        response.raw = io.BytesIO(json.dumps(self.body).encode())
        return response

    def close(self):
        """The adapter owns no sockets or external resources."""


@pytest.fixture
def transport(monkeypatch):
    adapter = RecordingAdapter()
    native_init = requests.Session.__init__

    def offline_session(session):
        native_init(session)
        session.trust_env = False
        session.mount(BASE_URL + "/", adapter)

    def reject_network(*args, **kwargs):
        pytest.fail("Unexpected request outside the offline adapter")

    monkeypatch.setattr(requests.Session, "__init__", offline_session)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", reject_network)
    return adapter


def upload(index, encoding, identifier):
    if encoding == "json":
        return index.add_documents([{"id": identifier}])
    if encoding == "csv":
        return index.add_documents_csv(f"id\n{identifier}\n".encode())
    return index.add_documents_ndjson(json.dumps({"id": identifier}).encode() + b"\n")


def run_concurrent(monkeypatch, first, second):
    native_request = requests.Session.request
    first_ready = threading.Event()
    second_done = threading.Event()
    role = threading.local()

    def scheduled_request(session, *args, **kwargs):
        if role.first:
            first_ready.set()
            assert second_done.wait(5)
        return native_request(session, *args, **kwargs)

    def invoke(operation, is_first):
        role.first = is_first
        try:
            return operation()
        finally:
            if not is_first:
                second_done.set()

    monkeypatch.setattr(requests.Session, "request", scheduled_request)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first_result = pool.submit(invoke, first, True)
        assert first_ready.wait(5)
        second_result = pool.submit(invoke, second, False)
        return first_result.result(timeout=10), second_result.result(timeout=10)


@pytest.mark.parametrize("raw_encoding", ["csv", "ndjson"])
@pytest.mark.parametrize("raw_first", [False, True])
def test_concurrent_public_uploads_keep_content_type(
    transport, monkeypatch, raw_encoding, raw_first
):
    # Issue: https://github.com/meilisearch/meilisearch-python/issues/1314
    custom_headers = {"X-Caller": "retained"}
    before = custom_headers.copy()
    index = meilisearch.Client(BASE_URL, "local-test-key", custom_headers=custom_headers).index(
        "books"
    )
    first_encoding, second_encoding = (
        (raw_encoding, "json") if raw_first else ("json", raw_encoding)
    )
    first, second = run_concurrent(
        monkeypatch,
        lambda: upload(index, first_encoding, "first"),
        lambda: upload(index, second_encoding, "second"),
    )
    assert first.task_uid == second.task_uid == 1
    by_id = {}
    for request in transport.requests:
        body = request.body.decode() if isinstance(request.body, bytes) else request.body
        by_id["first" if "first" in body else "second"] = request
    assert by_id["first"].headers["Content-Type"] == CONTENT_TYPES[first_encoding]
    assert by_id["second"].headers["Content-Type"] == CONTENT_TYPES[second_encoding]
    assert all(request.headers["X-Caller"] == "retained" for request in transport.requests)
    assert custom_headers == before


@pytest.mark.parametrize("csv_first", [False, True])
def test_concurrent_streams_keep_content_type(transport, monkeypatch, csv_first):
    http = HttpRequests(Config(BASE_URL, "local-test-key"))
    first_type, second_type = (
        ("text/csv", "application/json")
        if csv_first
        else (
            "application/json",
            "text/csv",
        )
    )
    first_body = b"id\nfirst\n" if csv_first else {"id": "first"}
    second_body = {"id": "second"} if csv_first else b"id\nsecond\n"
    original_first, original_second = deepcopy(first_body), deepcopy(second_body)
    first, second = run_concurrent(
        monkeypatch,
        lambda: http.post_stream("unit", first_body, first_type),
        lambda: http.post_stream("unit", second_body, second_type),
    )
    try:
        by_id = {}
        for request in transport.requests:
            body = request.body.decode() if isinstance(request.body, bytes) else request.body
            by_id["first" if "first" in body else "second"] = request
        assert by_id["first"].headers["Content-Type"] == first_type
        assert by_id["second"].headers["Content-Type"] == second_type
        assert first_body == original_first
        assert second_body == original_second
    finally:
        first.close()
        second.close()


def test_sequential_uploads_preserve_caller_data_and_headers(transport):
    custom_headers = {"X-Caller": "retained", "Content-Type": "application/custom"}
    documents = [{"id": "json", "details": {"title": "book"}}]
    original_headers, original_documents = custom_headers.copy(), deepcopy(documents)
    index = meilisearch.Client(BASE_URL, "local-test-key", custom_headers=custom_headers).index(
        "books"
    )
    index.add_documents(documents)
    upload(index, "csv", "csv")
    upload(index, "ndjson", "ndjson")
    assert [request.headers["Content-Type"] for request in transport.requests] == list(
        CONTENT_TYPES.values()
    )
    assert custom_headers == original_headers
    assert documents == original_documents


@pytest.mark.parametrize("streamed", [False, True])
def test_omitted_content_type_clears_visible_headers(transport, streamed):
    http = HttpRequests(Config(BASE_URL, "local-test-key"))
    http.headers["Content-Type"] = "application/json"
    if streamed:
        response = http.post_stream("unit", {}, content_type=None)
        response.close()
    else:
        http.get("unit")
    assert "Content-Type" not in transport.requests[0].headers
    assert "Content-Type" not in http.headers


@pytest.mark.parametrize("streamed", [False, True])
def test_request_error_type_is_preserved(transport, streamed):
    transport.status = 400
    transport.body = {
        "message": "fixture error",
        "code": "invalid_query",
        "type": "invalid_request",
    }
    http = HttpRequests(Config(BASE_URL, "local-test-key"))
    with pytest.raises(MeilisearchApiError):
        if streamed:
            http.post_stream("unit", {"q": "book"})
        else:
            http.post("unit", {"q": "book"})
