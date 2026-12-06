"""Mocked fault/validation tests. These are not live model evidence."""
import json
from pathlib import Path
import sys
import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pilot
import phase00_support as support


def permitted():
    result = {k: "true" for k in support.CONFIG_KEYS if k.startswith("PG_") or k == "GROQ_FREE_PLAN_CONFIRMED"}
    result.update(PG_OFFLINE="false", GROQ_API_KEY="test-only-secret")
    return result


@pytest.mark.parametrize("key", [k for k in support.CONFIG_KEYS if k != "OLLAMA_BASE_URL"])
def test_each_cloud_gate_fails_closed(key):
    values = permitted()
    values[key] = "true" if key == "PG_OFFLINE" else ""
    assert support.cloud_blockers(values)


def test_cloud_gate_before_any_network(monkeypatch, tmp_path):
    monkeypatch.setattr(pilot, "client", lambda *a, **kw: pytest.fail("Network must not open"))
    report = pilot.run("auditor", "hybrid", tmp_path / "result.json", {})
    assert report["status"] == "blocked" and report["runs"] == []
    assert "missing_groq_key" in report["blockers"]


@pytest.mark.parametrize("url", ["https://example.com", "http://localhost.evil.test", "http://user:secret@localhost:11434", "http://localhost:11434/path", "http://localhost:11434?key=secret"])
def test_ollama_remote_or_credential_endpoints_rejected(url):
    with pytest.raises(ValueError):
        support.local_url({"OLLAMA_BASE_URL": url})


GOOD = {
    "extractor": {"obligations": [{"source_id": "P1", "deadline_minutes": 30}, {"source_id": "C1", "deadline_minutes": 60}], "explanation": "The deadlines differ."},
    "auditor": {"finding": "conflicting", "source_ids": ["P1", "C1"], "explanation": "60 exceeds 30."},
    "critic": {"independent_finding": "conflicting", "judgment": "challenged", "source_ids": ["P1", "C1"], "explanation": "60 exceeds 30."},
    "repair_writer": {"clause": "The provider shall supply a replacement bus within 30 minutes of breakdown.", "source_ids": ["P1", "C1", "D1"], "explanation": "Implements the recorded decision."},
    "explainer": {"answer": "P1 requires 30 minutes but C1 allows 60 minutes.", "source_ids": ["P1", "C1"], "explanation": "The contract allows longer."}}


@pytest.mark.parametrize("role", pilot.ROLES)
def test_schema_and_fixture_checks(role):
    assert pilot.validate_output(role, json.dumps(GOOD[role]))["valid"]
    bad = dict(GOOD[role], unexpected="anything")
    assert not pilot.validate_output(role, json.dumps(bad))["valid"]
    assert not pilot.validate_output(role, "not json")["valid"]


def test_wrong_evidence_or_facts_fail():
    assert not pilot.validate_output("auditor", json.dumps(dict(GOOD["auditor"], source_ids=["P1", "unknown"])))["valid"]
    assert not pilot.validate_output("critic", json.dumps(dict(GOOD["critic"], judgment="confirmed")))["valid"]
    assert not pilot.validate_output("extractor", json.dumps(dict(GOOD["extractor"], obligations=[{"source_id": "P1", "deadline_minutes": 60}])))["valid"]
    assert not pilot.validate_output("repair_writer", json.dumps(dict(GOOD["repair_writer"], clause="Revised Replacement Bus Clause", explanation="Change 60 minutes to 30 minutes.")))["valid"]


def setup_fake(monkeypatch, tmp_path, *, installed=True, busy=False, model_name="qwen2.5:3b", role="extractor"):
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    state = {"generated": 0, "unloaded": False}
    model = {"name": model_name, "digest": "fake-digest", "size_vram": 0, "size": 1000}
    def handler(request):
        path = request.url.path
        if path == "/api/tags":
            body = {"models": [model] if installed else []}
        elif path == "/api/show":
            body = {"license": "Test-only license fixture"}
        elif path == "/api/ps":
            body = {"models": [model] if state["generated"] or busy else []}
        elif path == "/api/generate":
            state["unloaded"] = True
            body = {}
        else:
            pytest.fail("Unexpected endpoint " + path)
        return httpx.Response(200, json=body)
    monkeypatch.setattr(pilot, "client", lambda **kw: httpx.Client(transport=httpx.MockTransport(handler)))
    async def post(*args):
        assert args[1]["model"] == model_name
        state["generated"] += 1
        return httpx.Response(200, request=httpx.Request("POST", args[0]), json={"model": model["name"], "message": {"content": json.dumps(GOOD[role]), "thinking": "do not persist"}, "load_duration": 1000000000, "eval_duration": 2000000000, "done_reason": "stop"})
    monkeypatch.setattr(pilot, "bounded_post", post)
    return state


def test_four_measured_attempts_and_no_reasoning(monkeypatch, tmp_path):
    state = setup_fake(monkeypatch, tmp_path)
    output = tmp_path / "run.json"
    report = pilot.run("extractor", "hybrid", output, {})
    assert report["status"] == "passed"
    assert [r["condition"] for r in report["runs"]] == ["cold", "warm", "warm", "warm"]
    assert report["runs"][0]["timings_seconds"]["eval_duration"] == 2
    assert state["unloaded"]
    assert "do not persist" not in output.read_text()


@pytest.mark.parametrize("installed,busy,reason", [(False, False, "model_not_installed"), (True, True, "cold_run_requires_no_loaded_models_no_user_model_evicted")])
def test_missing_or_busy_model_is_blocked(monkeypatch, tmp_path, installed, busy, reason):
    state = setup_fake(monkeypatch, tmp_path, installed=installed, busy=busy)
    report = pilot.run("extractor", "hybrid", tmp_path / "run.json", {})
    assert report["blockers"] == [reason]
    assert state == {"generated": 0, "unloaded": False}


def test_timeout_stops_remaining_calls(monkeypatch, tmp_path):
    setup_fake(monkeypatch, tmp_path)
    async def timeout(*args):
        raise TimeoutError("secret must not be printed")
    monkeypatch.setattr(pilot, "bounded_post", timeout)
    output = tmp_path / "run.json"
    report = pilot.run("extractor", "hybrid", output, {})
    assert report["status"] == "blocked" and len(report["runs"]) == 1
    assert report["runs"][0]["status"] == "failed_request"
    assert "secret must not be printed" not in output.read_text()


def test_no_silent_model_substitution(monkeypatch, tmp_path):
    config = support.model_config()
    config["roles"]["extractor"]["hybrid"]["model"] = "some-other-model"
    monkeypatch.setattr(pilot, "model_config", lambda: config)
    monkeypatch.setattr(pilot, "client", lambda **kw: pytest.fail("Network opened"))
    report = pilot.run("extractor", "hybrid", tmp_path / "run.json", {})
    assert report["blockers"] == ["provider_or_model_not_allowlisted"]


def test_lock_prevents_parallel_pilots(tmp_path):
    with pilot.pilot_lock(tmp_path / "pilot.lock"):
        with pytest.raises(RuntimeError, match="another_pilot"):
            with pilot.pilot_lock(tmp_path / "pilot.lock"):
                pytest.fail("Parallel pilot lock admitted")


@pytest.mark.parametrize("status", [200, 429])
def test_cloud_adapter_redacts_and_stops_on_quota(monkeypatch, tmp_path, status):
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    monkeypatch.setattr(pilot.time, "sleep", lambda _: None)
    values = permitted()
    model = "openai/gpt-oss-120b"
    seen = []
    def catalog(request):
        assert request.url.host == "api.groq.com"
        return httpx.Response(200, json={"data": [{"id": model}]})
    monkeypatch.setattr(pilot, "client", lambda **kw: httpx.Client(transport=httpx.MockTransport(catalog)))
    async def post(url, payload, headers, timeout):
        seen.append(payload)
        body = {"model": model, "choices": [{"message": {"content": json.dumps(dict(GOOD["auditor"], explanation=values["GROQ_API_KEY"])), "reasoning": "private-reasoning"}, "finish_reason": "stop"}]}
        return httpx.Response(status, request=httpx.Request("POST", url), json=body, headers={"retry-after": "30"})
    monkeypatch.setattr(pilot, "bounded_post", post)
    output = tmp_path / "run.json"
    report = pilot.run("auditor", "hybrid", output, values)
    assert values["GROQ_API_KEY"] not in output.read_text()
    assert "private-reasoning" not in output.read_text()
    if status == 200:
        assert report["status"] == "passed" and len(seen) == 4
        assert report["runs"][0]["condition"] == "first_request"
    else:
        assert report["status"] == "blocked" and len(seen) == 1
        assert report["runs"][0]["retry_after_seconds"] == 30


def test_context_budgets_fit_all_fixture_requests():
    for role, budget in support.model_config()["roles"].items():
        assert len(json.dumps(pilot.messages(role)).encode()) + budget["output_tokens"] + 256 <= budget["context_tokens"]


def test_explicit_llama_candidate_does_not_mutate_mapping(monkeypatch, tmp_path):
    before = (support.ROOT / 'config/models.yaml').read_bytes()
    state = setup_fake(monkeypatch, tmp_path, model_name='llama3.2:3b', role='explainer')
    report = pilot.run('explainer', 'hybrid', tmp_path / 'candidate.json', {}, candidate_model='llama3.2:3b')
    assert report['status'] == 'passed' and state['generated'] == 4 and state['unloaded']
    assert report['configured_model'] == support.model_config()['roles']['explainer']['hybrid']['model']
    assert report['requested_model'] == 'llama3.2:3b' and report['candidate_override']
    assert all(run['actual_model'] == 'llama3.2:3b' for run in report['runs'])
    assert (support.ROOT / 'config/models.yaml').read_bytes() == before


@pytest.mark.parametrize('role,model', [('auditor','llama3.2:3b'), ('extractor','llama3.2:3b'), ('explainer','arbitrary-model')])
def test_candidate_override_cannot_bypass_other_roles_or_allowlists(monkeypatch, tmp_path, role, model):
    monkeypatch.setattr(pilot, 'client', lambda **kw: pytest.fail('Network opened'))
    report = pilot.run(role, 'hybrid', tmp_path / 'candidate.json', {}, candidate_model=model)
    assert report['blockers'] == ['candidate_only_allowed_for_local_llama_explainer']


def test_explainer_suite_budget_and_case_specific_validation():
    import explainer_cases
    answers = ['P1 requires 15 minutes; C1 allows 45 minutes.',
               'P1 allows 90 minutes; C1 requires 30 minutes, a stricter deadline.',
               'P1 and C1 both require the same 30 minutes.',
               'P1 requires 30 minutes; C1 has no arrival deadline specified.',
               'P1 requires 12 hours; C1 allows 24 hours.']
    budget = support.model_config()['roles']['explainer']
    for case, answer in zip(explainer_cases.CASES, answers):
        assert len(json.dumps(explainer_cases.messages(case, pilot.schema('explainer'))).encode()) + budget['output_tokens'] + 256 <= budget['context_tokens']
        valid = dict(GOOD['explainer'], answer=answer)
        assert explainer_cases.validate(case, json.dumps(valid), pilot.schema('explainer'))['valid']
        assert not explainer_cases.validate(case, json.dumps(dict(valid, answer=answer + ' Or 999 minutes.')), pilot.schema('explainer'))['valid']
        assert not explainer_cases.validate(case, json.dumps(dict(valid, source_ids=['C1'])), pilot.schema('explainer'))['valid']
    missing = explainer_cases.CASES[3]
    assert not explainer_cases.validate(missing, json.dumps(dict(GOOD['explainer'], answer='P1 and C1 both require 30 minutes.')), pilot.schema('explainer'))['valid']


def test_suite_executes_nine_cases_and_preserves_per_case_inputs(monkeypatch, tmp_path):
    state = setup_fake(monkeypatch, tmp_path, model_name='llama3.2:3b', role='explainer')
    report = pilot.run('explainer', 'hybrid', tmp_path / 'suite.json', {}, candidate_model='llama3.2:3b', explainer_suite=True)
    assert state['generated'] == 9 and state['unloaded']
    assert [run['case_id'] for run in report['runs'][:4]] == ['bus-original'] * 4
    assert len({run['case_id'] for run in report['runs']}) == 6
    assert len({run['input_sha256'] for run in report['runs']}) == 6
    # Repeating the baseline answer on changed cases must not be credited as success.
    assert report['status'] == 'failed_validation'


@pytest.mark.parametrize('phrase', ['no specified deadline', 'no explicit deadline', 'no stated deadline', 'deadline not specified'])
def test_missing_deadline_accepts_equivalent_abstention_phrases(phrase):
    import explainer_cases
    value = dict(GOOD['explainer'], answer='P1 requires 30 minutes; C1 has ' + phrase + '.')
    assert explainer_cases.validate(explainer_cases.CASES[3], json.dumps(value), pilot.schema('explainer'))['valid']
