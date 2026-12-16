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

def test_fake_chat_answer():
    ans = ai.maybe_llm_answer("What does m.py do?", "ctx", allowed_paths={"m.py"}, provider=ai.FakeProvider())
    assert ans and "FakeProvider" in ans
