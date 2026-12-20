"""
LangChain Embedder — wraps HuggingFaceEmbeddings (sentence-transformers)
through the LangChain interface.  Falls back to a lightweight deterministic
TF-IDF L2-normalised embedder when sentence-transformers is not reachable
(pure offline environments).
"""
from __future__ import annotations

import os
import numpy as np
from typing import List


class LCEmbedder:
    """
    LangChain-compatible embedding wrapper.
    Uses langchain_huggingface.HuggingFaceEmbeddings which wraps
    sentence-transformers under the hood.
    """

    _instance = None
    _lc_embeddings = None
    _tfidf_fallback = None
    _use_tfidf = True
    _initialized = False

    # LangChain embedding model name
    MODEL_NAME = "all-MiniLM-L6-v2"

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not self._initialized:
            self._init()
            self._initialized = True

    # ------------------------------------------------------------------
    def _init(self):
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
            self._lc_embeddings = HuggingFaceEmbeddings(
                model_name=self.MODEL_NAME,
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
            self._use_tfidf = False
            print("[LCEmbedder] LangChain HuggingFaceEmbeddings loaded successfully.")
        except Exception as exc:
            print(f"[LCEmbedder] HuggingFaceEmbeddings unavailable ({exc}). Using TF-IDF fallback.")
            self._init_tfidf()

    def _init_tfidf(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self._tfidf_fallback = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            max_features=384,
            norm="l2",
            sublinear_tf=True,
        )
        seed = [
            "project management scope deliverables milestones objectives requirements",
            "risks risk forecasting schedule delays blockers dependencies critical path",
            "blocker impediment action items sprint standup meeting notes",
            "user stories acceptance criteria epic agile scrum sprint backlog",
            "architecture backend frontend api database testing deployment",
            "health score timeline documentation velocity burndown report",
        ]
        self._tfidf_fallback.fit(seed)
        self._use_tfidf = True

    # ------------------------------------------------------------------
    # LangChain-compatible API
    # ------------------------------------------------------------------
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        if not self._use_tfidf and self._lc_embeddings is not None:
            try:
                return self._lc_embeddings.embed_documents(texts)
            except Exception:
                pass
        return self._tfidf_embed(texts)

    def embed_query(self, text: str) -> List[float]:
        if not self._use_tfidf and self._lc_embeddings is not None:
            try:
                return self._lc_embeddings.embed_query(text)
            except Exception:
                pass
        return self._tfidf_embed([text])[0]

    def _tfidf_embed(self, texts: List[str]) -> List[List[float]]:
        matrix = self._tfidf_fallback.transform(texts).toarray().astype(np.float32)
        dim = 384
        if matrix.shape[1] < dim:
            pad = np.zeros((matrix.shape[0], dim - matrix.shape[1]), dtype=np.float32)
            matrix = np.hstack([matrix, pad])
        else:
            matrix = matrix[:, :dim]
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return (matrix / norms).tolist()

    # Convenience numpy wrappers used by old code paths
    def embed_documents_np(self, texts: List[str]) -> np.ndarray:
        return np.array(self.embed_documents(texts), dtype=np.float32)

    def embed_query_np(self, text: str) -> np.ndarray:
        return np.array(self.embed_query(text), dtype=np.float32)

    # Expose the raw LangChain embeddings object (needed by FAISS store)
    @property
    def lc_embedding_function(self):
        return self._lc_embeddings if not self._use_tfidf else self
