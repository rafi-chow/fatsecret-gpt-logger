# Contributing

Thanks for improving this project. Keep contributions small, testable, and focused.

## Local workflow

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Pull request checklist

- Tests pass locally.
- No secrets are committed.
- API behavior is documented if it changes.
- Changes to matching logic include a test when practical.
- Deployment-related changes mention any required environment variables.

## Design principles

- Keep the backend thin and auditable.
- Prefer deterministic logic over hidden heuristics.
- Preview before writing when confidence is low.
- Treat FatSecret as the source of truth.
- Keep public-sharing risks explicit.
