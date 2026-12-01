"""Normalisation used by the citation check (shared rules live in `knowledgeharness.textnorm`)."""

from knowledgeharness.textnorm import (
    THRESHOLDS,
    Thresholds,
    fold,
    has_subtitle,
    main_title,
    normalise_doi,
    normalise_title,
    same_surname,
    surname_tokens,
    title_or_main_similarity,
    title_similarity,
)

__all__ = [
    "THRESHOLDS",
    "Thresholds",
    "fold",
    "has_subtitle",
    "main_title",
    "normalise_doi",
    "normalise_title",
    "same_surname",
    "surname_tokens",
    "title_or_main_similarity",
    "title_similarity",
]
