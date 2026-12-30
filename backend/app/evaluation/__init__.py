"""Isolated multi-profile evaluation laboratory.

This package measures product quality. It reuses existing extraction and
matching services. It does not change scoring weights, semantic matching,
the embedding model, or pooling.
"""

DATASET_VERSION = "eval-2026.12.30.1"
EVALUATION_ENGINE_LABEL = "jobpilot-evaluation-lab-1"
SYNTHETIC_JOB_LABEL = (
    "SYNTHETIC EVALUATION FIXTURE — not a real job opportunity. "
    "This listing exists only for controlled evaluation."
)
EVAL_SOURCE_NAME = "Evaluation fixture"
FORBIDDEN_RESET_DATABASES = frozenset(
    {"jobpilot", "jobpilot_test", "postgres", "template0", "template1"}
)
