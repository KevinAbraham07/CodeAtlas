import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.analysis import ai
from app.analysis.parsers import parse_python
from app.core import Settings

SRC = '"""Creates products for the store."""\nclass Product:\n    pass\n\ndef create_product():\n    return Product()\n'

def test_deterministic_uses_docstring():
    res = parse_python(SRC)
    prof, method = ai.maybe_llm_profile("m.py", "python", SRC, res.symbols, [], provider=None)
    # provider=None means "use configured"; configured is none in tests -> but force deterministic path:
    assert method.startswith("deterministic")
    assert prof.purpose.startswith("Creates products")

def test_fake_provider_profile_and_evidence():
    res = parse_python(SRC)
    prof, method = ai.maybe_llm_profile("m.py", "python", SRC, res.symbols, [], provider=ai.FakeProvider())
    assert method == f"llm:fake:fake-1:{ai.PROMPT_VERSION}"
    assert prof.evidence and prof.evidence[0].source_symbol == "Product"
    # line ranges clamped to the real symbol span
    assert prof.evidence[0].line_start == 2

def test_validate_profile_drops_hallucinated_evidence():
    res = parse_python(SRC)
    prof = ai.FileProfileOut(purpose="A sufficiently long purpose.", contribution="c", architectural_role="Model",
        evidence=[ai.Evidence(claim="Nope", source_symbol="does_not_exist", line_start=1, line_end=1),
                  ai.Evidence(claim="Real", source_symbol="Product", line_start=999, line_end=999)])
    out = ai.validate_profile(prof, res.symbols)
    assert [e.source_symbol for e in out.evidence] == ["Product"]
    assert out.evidence[0].line_start == 2

def test_validate_profile_truncates_long_role():
    prof = ai.FileProfileOut(purpose="A sufficiently long purpose.", contribution="c",
        architectural_role="word " * 40, evidence=[])
    out = ai.validate_profile(prof, [])
    assert len(out.architectural_role) <= 100

def test_answer_path_validation():
    allowed = {"src/models.py", "app.py"}
    assert ai.answer_paths_valid("See src/models.py and models.py", allowed)
    assert not ai.answer_paths_valid("See src/ghost.py for details", allowed)

def test_cosine_dim_mismatch():
    assert ai.cosine([1.0, 0.0], [1.0]) == 0.0

class FakeResp:
    def __init__(self, status, payload=None):
        self.status_code = status; self._payload = payload or {}; self.headers = {}
    def json(self): return self._payload
    def raise_for_status(self):
        if self.status_code >= 400: raise RuntimeError(f"http {self.status_code}")

def test_groq_provider_retries_on_429(monkeypatch):
    calls = {"n": 0}
    def fake_post(url, headers, payload, timeout):
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert payload["model"] == "openai/gpt-oss-20b"
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert payload["reasoning_effort"] == "low"
        calls["n"] += 1
        if calls["n"] == 1: return FakeResp(429)
        return FakeResp(200, {"choices": [{"message": {"content": '{"purpose":"p","contribution":"c","responsibilities":[],"architectural_role":"Module","evidence":[]}'}}]})
    monkeypatch.setattr(ai, "_http_post", fake_post)
    monkeypatch.setattr(ai, "_sleep", lambda s: None)
    prov = ai.OpenAICompatibleProvider("groq", Settings.GROQ_BASE_URL, "test-key", "openai/gpt-oss-20b", reasoning_effort="low")
    data = prov.complete_json("sys", "user", "file_profile", ai.PROFILE_SCHEMA)
    assert data["purpose"] == "p" and calls["n"] == 2

def test_groq_without_key_is_unconfigured(monkeypatch):
    monkeypatch.setattr(Settings, "AI_PROVIDER", "groq")
    monkeypatch.setattr(Settings, "GROQ_API_KEY", "")
    assert ai.get_provider() is None
    assert ai.provider_status()["configured"] is False

def test_embedding_provider_auto_prefers_gemini(monkeypatch):
    monkeypatch.setattr(Settings, "AI_EMBEDDING_PROVIDER", "auto")
    monkeypatch.setattr(Settings, "GEMINI_API_KEY", "gx")
    monkeypatch.setattr(Settings, "OPENAI_API_KEY", "ox")
    assert ai._embedding_provider() == "gemini"
    assert ai.embedding_model_name().startswith("gemini:")
    monkeypatch.setattr(Settings, "GEMINI_API_KEY", "")
    assert ai._embedding_provider() == "openai"
    monkeypatch.setattr(Settings, "OPENAI_API_KEY", "")
    assert ai._embedding_provider() == "local"

def test_gemini_embed_batch_normalized(monkeypatch):
    seen = {}
    def fake_post(url, headers, payload, timeout):
        seen["url"] = url; seen["payload"] = payload
        return FakeResp(200, {"embeddings": [{"values": [2.0, 0.0, 0.0, 0.0]}, {"values": [0.0, 3.0, 4.0, 0.0]}]})
    monkeypatch.setattr(ai, "_http_post", fake_post)
    monkeypatch.setattr(Settings, "GEMINI_API_KEY", "gx")
    monkeypatch.setattr(Settings, "AI_EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setattr(Settings, "GEMINI_EMBED_DIM", 4)
    vecs = ai.embed_texts(["alpha", "beta"], task_type="RETRIEVAL_DOCUMENT")
    assert vecs[0] == [1.0, 0.0, 0.0, 0.0]
    assert abs(sum(x * x for x in vecs[1]) - 1.0) < 1e-5
    req = seen["payload"]["requests"][0]
    assert req["outputDimensionality"] == 4
    assert req["taskType"] == "RETRIEVAL_DOCUMENT"
    assert "batchEmbedContents" in seen["url"]

def test_fit_dim_pads_and_truncates():
    assert ai._fit_dim([3.0, 4.0], 4) == [3.0, 4.0, 0.0, 0.0]
    out = ai._fit_dim([1.0, 0.0, 0.0, 99.0], 2)
    assert len(out) == 2 and abs(sum(x * x for x in out) - 1.0) < 1e-9
    assert ai._fit_dim([1.0], None) == [1.0]

def test_local_only_embeddings_skip_provider(monkeypatch):
    monkeypatch.setattr(Settings, "GEMINI_API_KEY", "gx")
    vec = ai.embed_texts(["hello world"], local_only=True)[0]
    assert len(vec) == 256  # local hashing fallback

def test_usage_accounting():
    before = ai.usage_snapshot()
    ai.record_usage(123)
    d = ai.usage_delta(before)
    assert d == {"calls": 1, "tokens": 123}

def test_report_overview_fake_and_disabled():
    stats = {"potential_hotspots": [{"path": "src/models.py"}]}
    overview, notes, method = ai.maybe_llm_report_overview(stats, provider=ai.FakeProvider())
    assert overview and method.startswith("llm:fake:")
    overview2, _, method2 = ai.maybe_llm_report_overview(stats, provider=ai.FakeProvider(), llm_enabled=False)
    assert overview2 is None and "disabled" in method2

def test_answer_disabled_by_consent():
    assert ai.maybe_llm_answer("q", "ctx", provider=ai.FakeProvider(), llm_enabled=False) is None

def test_fake_chat_answer():
    ans = ai.maybe_llm_answer("What does m.py do?", "ctx", allowed_paths={"m.py"}, provider=ai.FakeProvider())
    assert ans and "FakeProvider" in ans
