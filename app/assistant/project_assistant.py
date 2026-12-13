"""
Backward-compatible re-export module for ProjectIntelligenceAssistant.
Core RAG Retrieve -> Augment -> Generate pipeline lives in app/assistant/chat.py.
"""

from app.assistant.chat import (
    ProjectIntelligenceAssistant,
    MIN_SIMILARITY_THRESHOLD,
    STRICT_GROUNDING_SYSTEM_PROMPT,
    detect_intent,
    retrieve,
    augment,
    generate,
)

__all__ = [
    "ProjectIntelligenceAssistant",
    "MIN_SIMILARITY_THRESHOLD",
    "STRICT_GROUNDING_SYSTEM_PROMPT",
    "detect_intent",
    "retrieve",
    "augment",
    "generate",
]
