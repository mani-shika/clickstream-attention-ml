import logging
import threading
import warnings
from typing import Optional

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

from app.rag.documents import build_documents
from app.rag.embeddings import HashingEmbeddings

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from langchain_community.vectorstores import FAISS

DEFAULT_MODEL = "gemini-3.5-flash-lite"
TOP_K = 6
EXCERPT_CHARS = 220
FALLBACK_SOURCES = 3
FALLBACK_CHARS = 420

logger = logging.getLogger("clickstream.rag")

SYSTEM_PROMPT = (
    "You are a product analytics assistant for a website clickstream platform. "
    "Answer the question using only the numbered context entries below.\n"
    "Rules:\n"
    "- Quote exact figures from the context and name the section, persona or model each figure belongs to.\n"
    "- Never estimate, extrapolate or use outside knowledge for numbers.\n"
    "- If the context does not contain enough information, say which information is missing instead of guessing.\n"
    "- Recommendations may use the guideline entries, and each one must be tied to a metric from the context.\n"
    "- Cite entries by their bracket number, for example [2].\n"
    "- Write plain text with no markdown headings. Use lines starting with '- ' for lists. "
    "Keep the answer under 180 words."
)
HUMAN_PROMPT = "Context:\n{context}\n\nQuestion: {question}"

NO_DATA_MESSAGE = (
    "There is no session data to analyze yet. Run a simulation or retrain from live events, "
    "then ask again."
)


class ClickstreamRAGAnalyst:
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = DEFAULT_MODEL,
        llm: Optional[Runnable] = None,
        top_k: int = TOP_K,
    ):
        self.api_key = api_key
        self.model_name = model_name
        self.top_k = top_k
        self._llm = llm
        self._embeddings = HashingEmbeddings()
        self._prompt = ChatPromptTemplate.from_messages([("system", SYSTEM_PROMPT), ("human", HUMAN_PROMPT)])
        self._store: Optional[FAISS] = None
        self._document_count = 0
        self._lock = threading.Lock()

    @property
    def document_count(self) -> int:
        return self._document_count

    @property
    def llm_enabled(self) -> bool:
        return self._llm is not None or bool(self.api_key)

    def rebuild(self, snapshot: dict) -> int:
        documents = build_documents(snapshot)
        store = FAISS.from_documents(documents, self._embeddings)
        with self._lock:
            self._store = store
            self._document_count = len(documents)
        return len(documents)

    def retrieve(self, question: str) -> list[Document]:
        with self._lock:
            store = self._store
        if store is None:
            return []
        return store.similarity_search(question, k=self.top_k)

    def ask(self, question: str) -> dict:
        documents = self.retrieve(question)
        if not documents:
            return self._response(NO_DATA_MESSAGE, "no_data", documents)

        if not self.llm_enabled:
            notice = "GEMINI_API_KEY is not set on the server, so answers are limited to the retrieved figures."
            return self._response(self._retrieval_answer(documents), "retrieval_only", documents, notice)

        try:
            answer = self._chain().invoke({"context": self._format_context(documents), "question": question})
        except Exception as error:
            logger.warning("Gemini request failed: %s", type(error).__name__)
            notice = "The language model request failed, so these are the retrieved figures instead."
            return self._response(self._retrieval_answer(documents), "retrieval_only", documents, notice)

        answer = answer.strip()
        if not answer:
            notice = "The language model returned an empty answer, so these are the retrieved figures instead."
            return self._response(self._retrieval_answer(documents), "retrieval_only", documents, notice)
        return self._response(answer, "llm", documents)

    def _chain(self) -> Runnable:
        return self._prompt | self._get_llm() | StrOutputParser()

    def _get_llm(self) -> Runnable:
        if self._llm is None:
            from langchain_google_genai import ChatGoogleGenerativeAI

            self._llm = ChatGoogleGenerativeAI(
                model=self.model_name,
                google_api_key=self.api_key,
                temperature=0,
                max_output_tokens=700,
                timeout=30,
                max_retries=1,
            )
        return self._llm

    @staticmethod
    def _format_context(documents: list[Document]) -> str:
        return "\n\n".join(
            f"[{index}] {doc.metadata['title']}\n{doc.page_content}"
            for index, doc in enumerate(documents, start=1)
        )

    @staticmethod
    def _retrieval_answer(documents: list[Document]) -> str:
        lines = ["Most relevant figures from the current dataset:"]
        for index, doc in enumerate(documents[:FALLBACK_SOURCES], start=1):
            text = doc.page_content
            if len(text) > FALLBACK_CHARS:
                text = text[:FALLBACK_CHARS].rsplit(" ", 1)[0] + "..."
            lines.append(f"- [{index}] {text}")
        return "\n".join(lines)

    @staticmethod
    def _response(answer: str, mode: str, documents: list[Document], notice: Optional[str] = None) -> dict:
        sources = [
            {
                "id": index,
                "kind": doc.metadata["kind"],
                "title": doc.metadata["title"],
                "excerpt": doc.page_content[:EXCERPT_CHARS],
            }
            for index, doc in enumerate(documents, start=1)
        ]
        return {"answer": answer, "mode": mode, "notice": notice, "sources": sources}
