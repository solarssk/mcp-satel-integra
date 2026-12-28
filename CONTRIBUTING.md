# Contributing

Start with the README setup. Use synthetic data and one focused branch per change.

    ruff check .
    mypy --ignore-missing-imports --check-untyped-defs panel.py server.py catalog.py meanings.py reports.py insights.py
    python -m unittest -v
    docker compose config --quiet
    actionlint
    zizmor --offline .github/workflows

CI checks the synthetic merge result and independently measures coverage on the
exact pull-request head. Codecov and Sonar verify the report revision and
checksums before uploading. The coverage.py gate requires 100% line and branch
coverage. Codecov's processed result is reported separately (see issue #26).

Include regression tests, transport compatibility and any configuration changes.
Select one of `type: feature`, `type: bug`, `type: docs` or `type: chore`.
Use the release milestone for scoped work. Report security issues privately.
