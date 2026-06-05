# Contributing

Thanks for your interest in improving the Autonomous Flakiness Detector!

## Development setup

```bash
python -m venv .venv && source .venv/bin/activate
make dev          # installs dev deps + pre-commit hooks
```

## Workflow

1. Fork and create a feature branch: `git checkout -b feat/my-change`.
2. Make your change with tests and type hints.
3. Run the quality gate locally:
   ```bash
   make lint
   make test
   ```
4. Commit using [Conventional Commits](https://www.conventionalcommits.org/)
   (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
5. Open a Pull Request and fill in the template.

## Standards

- All new code must include type hints and docstrings.
- Maintain or improve test coverage (target ≥ 85%).
- Pure algorithms live in `analyzer/algorithms.py` and must stay side-effect free.
- Keep secrets out of the repo; configuration goes through `app/config.py`.
