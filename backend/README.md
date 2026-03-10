# Real-Time-Reviewer

Real-Time-Reviewer is a production-ready skeleton for a large-model-powered ArXiv paper trending tracker and recommender. The structure separates data acquisition, storage, ranking, and web delivery to make iteration and scaling straightforward.

## Features
- Modular crawler for ArXiv metadata ingestion
- Vector store abstraction for embeddings and document metadata
- Ranking layer with embedding, re-ranking, and scoring strategies
- FastAPI-based web API and optional UI mount point
- Centralized configuration and structured logging
- Ready-to-extend pipelines for daily refresh and historical backfill

## Getting Started
1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill secrets (API keys, DB credentials).
3. Adjust `config.yaml` to match your storage and model choices.
4. Run the web API:
   ```bash
   python run_app.py
   ```
5. Run the worker to ingest data:
   ```bash
   python run_worker.py
   ```

## Testing
```bash
pytest
```

## Notes
- Replace the vector store adapter (Faiss/Chroma/PGVector) as needed.
- Keep crawler and business logic decoupled for easier maintenance.
