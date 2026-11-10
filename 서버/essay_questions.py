"""Compatibility path for the local LAN server's question rules.

The rules live in cloud/question_types.py (single editing source since W1).
This module only re-exports the existing names so current imports, ``except``
clauses and the student masking/grading contract keep working unchanged.
Edit cloud/question_types.py, not this file.
"""

from __future__ import annotations

from cloud.question_types import (
    QUESTION_TYPES,
    QuestionValidationError,
    _stable_shuffle,
    auto_grade_answer,
    canonicalize_matching_pairs,
    format_answer_body,
    get_matching_student_id_maps,
    normalize_text,
    project_matching_pairs_for_student,
    sanitize_question_for_student,
    validate_question_config,
)

__all__ = [
    "QUESTION_TYPES",
    "QuestionValidationError",
    "auto_grade_answer",
    "canonicalize_matching_pairs",
    "format_answer_body",
    "get_matching_student_id_maps",
    "normalize_text",
    "project_matching_pairs_for_student",
    "sanitize_question_for_student",
    "validate_question_config",
]
