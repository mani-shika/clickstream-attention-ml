import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.core.database import Database
from app.core.models import PAGE_SECTIONS
from app.core.ratelimit import RateLimiter
from app.main import Settings, create_app
from app.ml.pipeline import AnalyticsPipeline
from app.rag.analyst import ClickstreamRAGAnalyst
from app.rag.documents import build_documents

DROP_OFF_QUESTION = "Which page section has the highest drop-off risk?"


class RecordingLLM:
    def __init__(self, reply="Checkout loses the most sessions [1]."):
        self.reply = reply
        self.prompts: list[str] = []

    def runnable(self):
        return RunnableLambda(self._respond)

    def _respond(self, prompt_value):
        self.prompts.append(prompt_value.to_string())
        return AIMessage(content=self.reply)


def failing_llm(message="quota exceeded"):
    def raise_error(_):
        raise RuntimeError(message)

    return RunnableLambda(raise_error)


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp("rag")
    pipeline = AnalyticsPipeline(Database(root / "rag.db"), root / "models")
    pipeline.simulate(300, seed=21)
    return pipeline.snapshot()


@pytest.fixture()
def indexed(snapshot):
    analyst = ClickstreamRAGAnalyst(llm=RecordingLLM().runnable())
    analyst.rebuild(snapshot)
    return analyst


def make_client(tmp_path, llm=None, **overrides):
    settings = Settings(
        database_path=tmp_path / "api.db",
        model_dir=tmp_path / "models",
        allowed_origins=("http://localhost:5173",),
        seed_on_startup=False,
        **overrides,
    )
    return TestClient(create_app(settings, llm=llm))


class TestDocuments:
    def test_covers_every_required_knowledge_source(self, snapshot):
        kinds = {doc.metadata["kind"] for doc in build_documents(snapshot)}
        assert {"kpi", "section", "section_ranking", "funnel"} <= kinds
        assert {"persona", "persona_comparison", "persona_quality"} <= kinds
        assert {"model", "importance"} <= kinds
        assert {"guideline", "definition"} <= kinds

    def test_has_one_document_per_section_and_persona(self, snapshot):
        titles = {doc.metadata["title"] for doc in build_documents(snapshot)}
        assert {f"Section: {name}" for name in PAGE_SECTIONS} <= titles
        personas = {row["persona"] for row in snapshot["segments"]["segments"]}
        assert personas
        assert {f"Persona: {name}" for name in personas} <= titles

    def test_documents_carry_exact_metrics(self, snapshot):
        documents = {doc.metadata["title"]: doc.page_content for doc in build_documents(snapshot)}
        kpis = snapshot["overview"]["kpis"]
        assert str(kpis["total_sessions"]) in documents["Overall KPIs"]
        assert f"{kpis['conversion_rate'] * 100:.1f}%" in documents["Overall KPIs"]

        model = snapshot["model_metrics"]["conversion_model"]
        assert str(model["roc_auc"]) in documents["Conversion model performance"]
        assert model["feature_importances"][0]["feature"] in documents["Top conversion drivers"]

        silhouette = snapshot["segments"]["silhouette_score"]
        assert str(silhouette) in documents["Clustering quality"]

    def test_drop_off_ranking_names_the_worst_section(self, snapshot):
        worst = max(snapshot["overview"]["section_attention"], key=lambda r: r["drop_off_rate"])
        ranking = next(
            doc for doc in build_documents(snapshot) if doc.metadata["title"] == "Section drop-off ranking"
        )
        assert f"highest drop-off risk is in the {worst['section']} section" in ranking.page_content

    def test_index_never_contains_raw_events(self, snapshot):
        for doc in build_documents(snapshot):
            assert "sim_" not in doc.page_content
            assert doc.metadata["kind"] != "event"

    def test_model_documents_are_skipped_when_untrained(self, snapshot):
        untrained = {**snapshot, "model_metrics": {"trained": False}}
        kinds = {doc.metadata["kind"] for doc in build_documents(untrained)}
        assert "model" not in kinds
        assert "importance" not in kinds


class TestAnalyst:
    def test_rebuild_reports_document_count(self, snapshot):
        analyst = ClickstreamRAGAnalyst()
        assert analyst.document_count == 0
        count = analyst.rebuild(snapshot)
        assert count == analyst.document_count == len(build_documents(snapshot))

    def test_retrieval_surfaces_relevant_summaries(self, indexed):
        titles = [doc.metadata["title"] for doc in indexed.retrieve(DROP_OFF_QUESTION)]
        assert "Section drop-off ranking" in titles

        titles = [doc.metadata["title"] for doc in indexed.retrieve("What drives conversion the most?")]
        assert "Top conversion drivers" in titles

        titles = [doc.metadata["title"] for doc in indexed.retrieve("How do I reduce checkout abandonment?")]
        assert "Reducing checkout abandonment" in titles

    def test_prompt_is_grounded_in_retrieved_metrics(self, snapshot):
        llm = RecordingLLM("Answer with a figure [1].")
        analyst = ClickstreamRAGAnalyst(llm=llm.runnable())
        analyst.rebuild(snapshot)

        result = analyst.ask(DROP_OFF_QUESTION)

        worst = max(snapshot["overview"]["section_attention"], key=lambda r: r["drop_off_rate"])
        prompt = llm.prompts[0]
        assert result["mode"] == "llm"
        assert result["answer"] == "Answer with a figure [1]."
        assert f"{worst['section']} {worst['drop_off_rate'] * 100:.1f}% drop-off" in prompt
        assert "Never estimate" in prompt
        assert DROP_OFF_QUESTION in prompt
        assert result["sources"][0]["id"] == 1
        assert all({"kind", "title", "excerpt"} <= set(source) for source in result["sources"])

    def test_handles_structured_model_output(self, snapshot):
        reply = [{"type": "text", "text": "Structured reply [1]."}]
        llm = RunnableLambda(lambda _: AIMessage(content=reply))
        analyst = ClickstreamRAGAnalyst(llm=llm)
        analyst.rebuild(snapshot)
        assert analyst.ask(DROP_OFF_QUESTION)["answer"] == "Structured reply [1]."

    def test_missing_api_key_returns_retrieved_figures(self, snapshot):
        analyst = ClickstreamRAGAnalyst()
        analyst.rebuild(snapshot)

        result = analyst.ask(DROP_OFF_QUESTION)

        worst = max(snapshot["overview"]["section_attention"], key=lambda r: r["drop_off_rate"])
        assert result["mode"] == "retrieval_only"
        assert "GEMINI_API_KEY" in result["notice"]
        assert f"{worst['drop_off_rate'] * 100:.1f}%" in result["answer"]
        assert result["sources"]

    def test_model_failure_falls_back_to_retrieved_figures(self, snapshot):
        analyst = ClickstreamRAGAnalyst(llm=failing_llm())
        analyst.rebuild(snapshot)

        result = analyst.ask(DROP_OFF_QUESTION)

        assert result["mode"] == "retrieval_only"
        assert "failed" in result["notice"]
        assert "quota" not in result["answer"]

    def test_empty_model_answer_falls_back(self, snapshot):
        analyst = ClickstreamRAGAnalyst(llm=RecordingLLM("   ").runnable())
        analyst.rebuild(snapshot)
        assert analyst.ask(DROP_OFF_QUESTION)["mode"] == "retrieval_only"

    def test_asking_before_indexing_reports_no_data(self):
        result = ClickstreamRAGAnalyst(llm=RecordingLLM().runnable()).ask(DROP_OFF_QUESTION)
        assert result["mode"] == "no_data"
        assert result["sources"] == []

    def test_gemini_client_is_built_lazily_from_settings(self):
        from langchain_google_genai import ChatGoogleGenerativeAI

        analyst = ClickstreamRAGAnalyst(api_key="test-key", model_name="gemini-test-model")
        assert analyst.llm_enabled
        client = analyst._get_llm()
        assert isinstance(client, ChatGoogleGenerativeAI)
        assert "gemini-test-model" in client.model


class TestRateLimiter:
    def test_blocks_after_limit_and_recovers_after_window(self):
        now = [0.0]
        limiter = RateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
        assert limiter.allow("a") and limiter.allow("a")
        assert not limiter.allow("a")
        assert limiter.allow("b")
        now[0] = 61.0
        assert limiter.allow("a")


class TestAskEndpoint:
    def test_reports_no_data_before_any_simulation(self, tmp_path):
        client = make_client(tmp_path, llm=RecordingLLM().runnable())
        body = client.post("/api/ask", json={"question": DROP_OFF_QUESTION}).json()
        assert body["mode"] == "no_data"

    def test_answers_from_the_current_dataset(self, tmp_path):
        llm = RecordingLLM("Conversion is steady [1].")
        client = make_client(tmp_path, llm=llm.runnable())
        simulation = client.post("/api/simulate", params={"n_sessions": 200, "seed": 4}).json()
        assert simulation["index_documents"] > 0

        body = client.post("/api/ask", json={"question": "What is the overall conversion rate?"}).json()

        rate = client.get("/api/overview").json()["kpis"]["conversion_rate"]
        assert body["mode"] == "llm"
        assert body["answer"] == "Conversion is steady [1]."
        assert f"{rate * 100:.1f}%" in llm.prompts[0]

    def test_without_api_key_it_still_returns_grounded_figures(self, tmp_path):
        client = make_client(tmp_path)
        client.post("/api/simulate", params={"n_sessions": 100, "seed": 4})
        body = client.post("/api/ask", json={"question": DROP_OFF_QUESTION}).json()
        assert body["mode"] == "retrieval_only"
        assert "GEMINI_API_KEY" in body["notice"]
        assert "drop-off" in body["answer"]

    def test_rejects_invalid_questions(self, tmp_path):
        client = make_client(tmp_path)
        assert client.post("/api/ask", json={"question": "hi"}).status_code == 422
        assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422
        assert client.post("/api/ask", json={}).status_code == 422

    def test_limits_request_rate(self, tmp_path):
        client = make_client(tmp_path, ask_limit_per_minute=2)
        payload = {"question": DROP_OFF_QUESTION}
        assert client.post("/api/ask", json=payload).status_code == 200
        assert client.post("/api/ask", json=payload).status_code == 200
        blocked = client.post("/api/ask", json=payload)
        assert blocked.status_code == 429
        assert blocked.headers["Retry-After"] == "60"

    def test_index_follows_the_latest_dataset(self, tmp_path):
        client = make_client(tmp_path)
        client.post("/api/simulate", params={"n_sessions": 100, "seed": 1})
        client.post("/api/simulate", params={"n_sessions": 150, "seed": 2})
        body = client.post("/api/ask", json={"question": "How many total sessions are there?"}).json()
        kpi = next(source for source in body["sources"] if source["title"] == "Overall KPIs")
        assert "Total sessions: 150" in kpi["excerpt"]
