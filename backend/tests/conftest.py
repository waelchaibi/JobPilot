import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot",
)
os.environ.setdefault("LLM_PROVIDER", "fixture")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("CELERY_BROKER_URL", "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", "cache+memory://")
os.environ.setdefault("DOCUMENT_STORAGE_DIR", "/tmp/jobpilot-test-documents")
