import os

# Route unit tests use mocked persistence and exercise application logic independently.
# Production authentication remains enabled by default and is explicitly enabled in Render.
os.environ["AUTH_ENABLED"] = "false"
os.environ["INGESTION_WORKER_ENABLED"] = "false"
