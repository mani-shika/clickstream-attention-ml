import re
from typing import Iterable

import numpy as np
from langchain_core.embeddings import Embeddings
from sklearn.feature_extraction.text import HashingVectorizer

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _strip_numbers(text: str) -> str:
    return _NUMBER.sub(" ", text.lower())


class HashingEmbeddings(Embeddings):
    """Stateless lexical embeddings, so the index builds with no model download or API key."""

    def __init__(self, dimensions: int = 4096):
        self.dimensions = dimensions
        self._vectorizer = HashingVectorizer(
            n_features=dimensions,
            alternate_sign=False,
            norm="l2",
            ngram_range=(1, 2),
            stop_words="english",
            preprocessor=_strip_numbers,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text])[0]

    def _encode(self, texts: Iterable[str]) -> list[list[float]]:
        matrix = self._vectorizer.transform(list(texts))
        return matrix.toarray().astype(np.float32).tolist()
