import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot",
)
os.environ.setdefault("LLM_PROVIDER", "fixture")
