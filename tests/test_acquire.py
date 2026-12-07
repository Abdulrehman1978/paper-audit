"""Acquisition tests. All payloads below are SYNTHETIC; their structure follows the public
Crossref and OpenAlex documentation. Nothing here touches the network except tests marked `live`.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from paperaudit.acquire.http import (
    HttpClient,
    HttpError,
    NotRecorded,
    UrllibTransport,
    public_url,
)
from paperaudit.acquire.metadata import (
    CROSSREF,
    OPENALEX,
    CrossrefClient,
    MissingCredential,
    OpenAlexClient,
    merge,
    normalize_doi,
    normalize_orcid,
    parse_crossref,
    parse_openalex,
)

DOI = "10.5555/synthetic.0001"

CROSSREF_MSG = {
    "DOI": "10.5555/SYNTHETIC.0001",
    "title": ["A synthetic article"],
    "container-title": ["Journal of Synthetic Tests"],
    "issued": {"date-parts": [[2001, 7]]},
    "is-referenced-by-count": 3,
    "author": [
        {"given": "Ada", "family": "Example", "sequence": "first",
         "ORCID": "http://orcid.org/0000-0000-0000-000X",
         "affiliation": [{"name": "Synthetic University"}]},
        {"given": "Bo", "family": "Sample", "sequence": "additional", "affiliation": []},
    ],
    "reference": [
        {"key": "ref1", "DOI": "10.5555/Synthetic.0002"},
        {"key": "ref2", "unstructured": "A. Nother, Synthetic Letters 1, 1 (2000)."},
        {"key": "ref3", "DOI": "not-a-doi"},
    ],
}

OPENALEX_WORK = {
    "id": "https://openalex.org/W0000000001",
    "doi": "https://doi.org/10.5555/synthetic.0001",
    "title": "A synthetic article",
    "publication_year": 2001,
    "primary_location": {"source": {"display_name": "Journal of Synthetic Tests"}},
    "authorships": [
        {"author_position": "first",
         "author": {"id": "https://openalex.org/A0000000001", "display_name": "Ada Example",
                    "orcid": "https://orcid.org/0000-0000-0000-000X"},
         "institutions": [{"id": "https://openalex.org/I1", "display_name": "Synthetic University"}],
         "raw_affiliation_strings": ["Synthetic University, Nowhere"]},
        {"author_position": "last",
         "author": {"id": "https://openalex.org/A0000000002", "display_name": "Bo Sample",
                    "orcid": None},
         "institutions": [], "raw_affiliation_strings": []},
    ],
    "referenced_works": ["https://openalex.org/W0000000002"],
    "cited_by_count": 4,
    "is_retracted": False,
}


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []

    def get(self, url, headers):
        self.urls.append(url)
        status, payload = self.responses.pop(0)
        return status, json.dumps(payload).encode(), {}


# ── identifiers ──

@pytest.mark.parametrize("raw", [
    DOI, "doi:10.5555/synthetic.0001", "https://doi.org/10.5555/SYNTHETIC.0001",
    "http://dx.doi.org/10.5555/synthetic.0001", " 10.5555%2Fsynthetic.0001 ",
])
def test_normalize_doi(raw):
    assert normalize_doi(raw) == DOI


@pytest.mark.parametrize("bad", ["", "10.5/x", "synthetic.0001", "https://example.org/x"])
def test_normalize_doi_rejects(bad):
    with pytest.raises(ValueError):
        normalize_doi(bad)


def test_normalize_orcid():
    assert normalize_orcid("http://orcid.org/0000-0000-0000-000X") == "0000-0000-0000-000X"
    assert normalize_orcid("https://orcid.org/0000-0001-2345-6789") == "0000-0001-2345-6789"
    assert normalize_orcid(None) is None and normalize_orcid("n/a") is None


# ── HTTP layer ──

def test_public_url_strips_secrets():
    u = public_url("https://api.example.org/works/x", {"api_key": "SECRET", "mailto": "a@b.c",
                                                        "select": "id"})
    assert "SECRET" not in u and "a@b.c" not in u and "select=id" in u


def test_offline_miss_raises(tmp_path):
    with pytest.raises(NotRecorded):
        HttpClient(tmp_path, mode="offline").get("https://api.example.org/x")


def test_cache_hit_avoids_second_request_and_hides_secrets(tmp_path):
    t = FakeTransport([(200, {"ok": 1})])
    http = HttpClient(tmp_path, mode="online", transport=t)
    params = {"api_key": "SECRET-KEY", "mailto": "me@example.org"}
    assert http.get_json("https://api.example.org/x", params) == {"ok": 1}
    assert http.get_json("https://api.example.org/x", params) == {"ok": 1}
    assert len(t.urls) == 1 and "SECRET-KEY" in t.urls[0]     # key is sent …
    stored = "".join(p.read_text() for p in tmp_path.rglob("*.json"))
    assert "SECRET-KEY" not in stored and "me@example.org" not in stored   # … but never stored


def test_404_cached_500_not(tmp_path):
    t = FakeTransport([(404, {}), (500, {}), (200, {"ok": 1})])
    http = HttpClient(tmp_path, mode="online", transport=t)
    assert http.get_json("https://api.example.org/missing") is None
    assert http.get_json("https://api.example.org/missing") is None
    with pytest.raises(HttpError):
        http.get_json("https://api.example.org/flaky")
    assert http.get_json("https://api.example.org/flaky") == {"ok": 1}
    assert len(t.urls) == 3


def test_refresh_mode_refetches(tmp_path):
    t = FakeTransport([(200, {"v": 1}), (200, {"v": 2})])
    HttpClient(tmp_path, mode="online", transport=t).get_json("https://api.example.org/x")
    assert HttpClient(tmp_path, mode="refresh", transport=t).get_json(
        "https://api.example.org/x") == {"v": 2}
    assert HttpClient(tmp_path, mode="offline").get_json("https://api.example.org/x") == {"v": 2}


def test_transport_retries_on_429_then_succeeds():
    calls = []

    def handle_get(self):
        calls.append(self.path)
        if len(calls) == 1:
            self.send_response(429)
            self.send_header("Retry-After", "0")
            self.end_headers()
            return
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # stdlib requires the method name do_GET; built with type() to keep linters quiet
    handler = type("Handler", (BaseHTTPRequestHandler,),
                   {"do_GET": handle_get, "log_message": lambda self, *a: None})

    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, body, _ = UrllibTransport(min_interval=0).get(
            f"http://127.0.0.1:{server.server_port}/x", {"User-Agent": "test"})
    finally:
        server.shutdown()
    assert status == 200 and json.loads(body) == {"ok": True} and len(calls) == 2


# ── parsing ──

def test_parse_crossref():
    w = parse_crossref(CROSSREF_MSG)
    assert w.doi == DOI and w.title == "A synthetic article" and w.year == 2001
    assert w.container == "Journal of Synthetic Tests"
    assert [a.name for a in w.authors] == ["Ada Example", "Bo Sample"]
    assert w.authors[0].orcid == "0000-0000-0000-000X"
    assert w.authors[0].affiliations == ["Synthetic University"]
    assert [r.doi for r in w.references] == ["10.5555/synthetic.0002", None, None]
    assert w.references[1].unstructured.startswith("A. Nother")


def test_parse_crossref_minimal_record():
    w = parse_crossref({"DOI": DOI})
    assert w.title is None and w.authors == [] and w.year is None


def test_parse_openalex():
    w = parse_openalex(OPENALEX_WORK)
    assert w.doi == DOI and w.openalex_id.endswith("W0000000001")
    assert w.authors[0].position == "first" and w.authors[0].institutions == ["Synthetic University"]
    assert w.authors[1].orcid is None
    assert w.is_retracted is False and w.cited_by_count == 4


# ── clients through the cache ──

def _recorded_http(tmp_path):
    http = HttpClient(tmp_path, mode="offline")
    http.record(CROSSREF + "10.5555%2Fsynthetic.0001", None, {"message": CROSSREF_MSG})
    http.record(OPENALEX + "doi:10.5555/synthetic.0001", {"api_key": "K"}, OPENALEX_WORK)
    return http


def test_crossref_client_offline(tmp_path):
    w = CrossrefClient(_recorded_http(tmp_path)).work("https://doi.org/10.5555/synthetic.0001")
    assert w.title == "A synthetic article" and w.sources == ["crossref"]
    assert w.source_urls == [CROSSREF + "10.5555%2Fsynthetic.0001"]


def test_openalex_requires_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    with pytest.raises(MissingCredential):
        OpenAlexClient(_recorded_http(tmp_path)).work(DOI)


def test_openalex_client_offline(tmp_path):
    w = OpenAlexClient(_recorded_http(tmp_path), api_key="K").work(DOI)
    assert w.openalex_id.endswith("W0000000001")
    assert all("K" not in u.split("?")[-1] for u in w.source_urls)


def test_unknown_doi_returns_none(tmp_path):
    http = HttpClient(tmp_path, mode="offline")
    http.record(CROSSREF + "10.5555%2Fmissing", None, {}, status=404)
    assert CrossrefClient(http).work("10.5555/missing") is None


# ── merge ──

def test_merge_attaches_ids_when_people_agree():
    m = merge(parse_crossref(CROSSREF_MSG), parse_openalex(OPENALEX_WORK))
    assert m.sources == ["crossref", "openalex"]
    assert m.authors[0].openalex_id.endswith("A0000000001")
    assert m.authors[1].openalex_id.endswith("A0000000002")
    assert m.cited_by_count == 3            # Crossref value kept
    assert m.is_retracted is False


def test_merge_refuses_to_attach_mismatched_people():
    oa = json.loads(json.dumps(OPENALEX_WORK))
    oa["authorships"].reverse()             # same length, different order
    oa["authorships"][0]["author"]["orcid"] = None
    oa["authorships"][1]["author"]["orcid"] = None
    m = merge(parse_crossref(CROSSREF_MSG), parse_openalex(oa))
    assert m.authors[0].openalex_id is None and m.authors[1].openalex_id is None


def test_merge_doi_mismatch_raises():
    oa = dict(OPENALEX_WORK, doi="https://doi.org/10.5555/other")
    with pytest.raises(ValueError):
        merge(parse_crossref(CROSSREF_MSG), parse_openalex(oa))


# ── live (network) ──

@pytest.mark.live
def test_live_crossref(tmp_path):
    """Checks a public Crossref record whose title was read from api.crossref.org."""
    w = CrossrefClient(HttpClient(tmp_path, mode="online")).work("10.1087/095315104323159658")
    assert w is not None and w.title == "CrossRef and the research experience"
