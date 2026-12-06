"""Y16: the cloud model comparison (eval/y16-cloud-models/compare.py) without any model call: the spending
limit under concurrent calls, and the same rule for both models on which answers are judged."""
import asyncio
import importlib.util
import json
from pathlib import Path

from app.core.schemas import LLMResult
from app.llm.base import LLMCutOffEmpty

EVAL = Path(__file__).resolve().parents[2] / "eval" / "y16-cloud-models" / "compare.py"
spec = importlib.util.spec_from_file_location("y16_compare", EVAL)
y16 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(y16)


class FakeModel:
    """Answers after a short wait, so several calls are in flight at once; records what the budget held when
    each call was sent."""

    def __init__(self, budget, completion_tokens: int, cut_off_empty: frozenset = frozenset()) -> None:
        self.budget, self.completion_tokens, self.cut_off_empty = budget, completion_tokens, cut_off_empty
        self.sent, self.in_flight, self.most_in_flight, self.committed = 0, 0, 0, []

    async def complete(self, messages, *, max_tokens):
        n, self.sent = self.sent, self.sent + 1
        self.committed.append(self.budget.spent + self.budget.reserved)
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)
        await asyncio.sleep(0.01)
        self.in_flight -= 1
        if n in self.cut_off_empty:
            raise LLMCutOffEmpty("the limit was spent before any answer text")
        return LLMResult(text="A fictional answer.", model="fake", backend="cloud", prompt_tokens=100,
                         completion_tokens=self.completion_tokens, latency_ms=10)


def test_the_budget_holds_while_calls_run_in_parallel():
    # each call may cost 0.60 USD (6,000 output tokens at 100 USD per million): 1 USD fits one in flight
    budget = y16.Budget(1.0, 0.0, 100.0)
    model = FakeModel(budget, completion_tokens=6000)
    rows, texts = asyncio.run(y16.ask_all(model, ["q"] * 6, "system", 6000, budget, parallel=3))
    assert model.sent == 1 and model.most_in_flight == 1  # the others were refused before sending
    assert budget.spent <= 1.0 and budget.reserved == 0
    assert sum(r.get("error") == "budget" for r in rows) == 5 and len(texts) == 1
    assert all(c <= 1.0 for c in model.committed)

    # answers cheaper than the worst case free the rest of their reservation for the next calls
    budget = y16.Budget(1.0, 0.0, 100.0)
    model = FakeModel(budget, completion_tokens=1000)  # 0.10 USD each
    rows, _ = asyncio.run(y16.ask_all(model, ["q"] * 6, "system", 6000, budget, parallel=3))
    # each call waits for the one in flight, then fits: 0.10 spent + 0.60 held, ..., 0.40 + 0.60
    assert model.sent >= 4 and model.most_in_flight == 1 and budget.spent <= 1.0 and budget.reserved == 0
    assert all(c <= 1.0 + 1e-9 for c in model.committed)


def test_an_empty_answer_cut_off_at_the_limit_is_charged_in_full():
    budget = y16.Budget(None, 0.0, 100.0)
    model = FakeModel(budget, completion_tokens=500, cut_off_empty=frozenset({0}))
    rows, texts = asyncio.run(y16.ask_all(model, ["q"], "system", 6000, budget, parallel=1))
    assert rows[0]["cut_off"] and rows[0]["empty"] and rows[0]["cost_usd"] == 0.6
    assert budget.spent == 0.6 and not texts


def test_failures_leave_the_item_out_for_both_models():
    ids = ["h0", "h1", "h2", "h3"]
    answers = {"a": {"h0": "x", "h1": None, "h2": "x", "h3": "x"},  # a failed h1
               "b": {"h0": "y", "h1": "y", "h2": None}}              # b was cut off on h2, never answered h3
    task = {i: f"Student question {i}" for i in ids}
    pairs, excluded = y16.pair_up(ids, "a", "b", answers, task)
    assert [p["id"] for p in pairs] == ["h0"]
    assert excluded == [{"id": "h1", "excluded": ["a"]}, {"id": "h2", "excluded": ["b"]},
                        {"id": "h3", "excluded": ["b"]}]
    # the same items are judged whichever model is A
    swapped, _ = y16.pair_up(ids, "b", "a", answers, task)
    assert [p["id"] for p in swapped] == [p["id"] for p in pairs]


def test_cut_off_answers_and_drafts_count_as_not_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(y16, "RESULTS", tmp_path)
    monkeypatch.setattr(y16, "DRAFTS", tmp_path)
    rows = [{"meta": {}}, {"id": "h0", "ok": True, "cut_off": False},
            {"id": "h1", "ok": True, "cut_off": True},
            {"id": "h2", "ok": False, "error": "budget"}]
    y16.write_jsonl(tmp_path / "hard_m.jsonl", rows)
    y16.write_jsonl(tmp_path / "raw" / "hard_m.jsonl",
                    [{"id": "h0", "answer": "full"}, {"id": "h1", "answer": "ha"}])
    assert y16.hard_answers("m", tmp_path / "raw") == {"h0": "full", "h1": None, "h2": None}
    drafts = [{"kind": "faq", "model": "cloud", "ok": True, "raw": ["{}"], "calls": [{"cut_off": False}]},
              {"kind": "kcs", "model": "cloud", "ok": True, "raw": ["{"], "calls": [{"cut_off": True}]},
              {"kind": "quiz", "model": "cloud", "ok": False, "raw": [], "calls": []}]
    (tmp_path / "drafts_m.jsonl").write_text("".join(json.dumps(d) + "\n" for d in drafts), encoding="utf-8")
    assert y16.draft_answers("m") == {"faq": "{}", "kcs": None, "quiz": None}
