# Contributing

Start with the README setup. Use synthetic data and one focused branch per change.

    ruff check .
    mypy --ignore-missing-imports --check-untyped-defs panel.py server.py
    python -m unittest -v
    docker compose config --quiet
    actionlint
    zizmor --offline .github/workflows

Include regression tests, transport compatibility and any configuration changes.
Select one of `type: feature`, `type: bug`, `type: docs` or `type: chore`.
Use the release milestone for scoped work. Report security issues privately.
