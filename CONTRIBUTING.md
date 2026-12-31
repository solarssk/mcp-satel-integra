# Contributing

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="ROADMAP.md"><strong>Release plan</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Compatibility</strong></a> &nbsp;·&nbsp;
  <a href="PROTOCOL.md"><strong>Protocol</strong></a> &nbsp;·&nbsp;
  <a href="GATEWAY.md"><strong>Gateway</strong></a>
</p>

Start with [the Python setup](docs/setup.md#python) and activate the virtual environment. Use synthetic data and one focused branch per change. Run Ruff and mypy with pipx in isolated environments as CI does. The MCP SDK accepts the wire alias `readOnlyHint` at runtime, while its installed type information expects the Python field name.

    pipx run ruff==0.15.13 check .
    pipx run mypy==1.19.1 --ignore-missing-imports --check-untyped-defs panel.py server.py catalog.py meanings.py reports.py insights.py accounts.py control.py
    python -m unittest -v
    docker compose config --quiet
    actionlint
    zizmor --offline .github/workflows

CI checks the synthetic merge result and independently measures coverage on the exact pull-request head. Codecov and Sonar verify the report revision and checksums before uploading. The coverage.py gate requires 100% line and branch coverage. Codecov's processed result is reported separately (see issue #26).

Include regression tests, transport compatibility and any configuration changes. Select one of `type: feature`, `type: bug`, `type: docs` or `type: chore`. Use the release milestone for scoped work. Report security issues privately.

## Documentation

Write each Markdown paragraph on one source line in documentation, issues and pull requests. Let the editor wrap long lines. Keep separate list items, table rows, code blocks and intentional hard breaks.

Follow the [README standard](https://github.com/solarssk/playbook/blob/main/docs/readme-standard.md). Keep the two landing pages in the same order. Put English and Polski in their own centered language selector. Keep navigation, explanations and examples in the selected language. Preserve exact identifiers and the original text of tool results.

Use the same badge sources on both pages. Check their actual responses before adding one. Add a version badge only after the first stable release. Keep setup details in the paired guides and include links back to the corresponding language. Verify internal links with `python -m unittest test_documentation`. Check a narrow and a wide rendering whenever the header changes.

## Quality checks

Run these commands from a clean checkout after installing requirements.

    python -m pip install pytest==9.0.2 coverage==7.13.4
    coverage run -m pytest -v --junitxml=junit.xml
    coverage xml
    coverage report --show-missing --fail-under=100

CI checks Python statements and branches, including the transport entry points. Tests use synthetic ETHM data and the MCP client. Codecov receives LCOV coverage and JUnit results in separate steps using the same pinned Codecov action. Set `report_type` to `coverage` for LCOV and `test_results` for JUnit. Both steps use CODECOV_TOKEN when configured, with GitHub OIDC as fallback. SonarQube Cloud reads the XML export from the same run for trusted branches. Configure SONAR_TOKEN in Actions secrets and enable CI-based analysis in the recmedia organization. Fork and Dependabot jobs run local checks without access to the Sonar secret. Coverage.py must report 100%. An accepted Codecov upload with pending totals is reported as an external processing warning.

See [gateway verification](GATEWAY.md) for the offline test and staging checklist.

## Container verification and rollback

CI builds native Alpine-based amd64 and arm64 images, runs both MCP transports offline as UID 10001 on a read-only filesystem and attaches CycloneDX reports with Trivy findings. The image smoke test checks all 28 read-only tools, report schema parity, historical trouble discovery, disabled panel/profile writes, and HTTP authorization/Host/Origin checks. Both native images also execute all 28 tools over plaintext and encrypted loopback-only synthetic ETHM peers through STDIO and authenticated HTTP, validating decoded results, local report filtering, transport parity and the exact read-request sequence. The base image is pinned to a multi-platform digest and tracked by Dependabot. HIGH and CRITICAL ratings block CI. Both tested images are archived with their SBOMs and checksums. A successful main push publishes only an immutable staging candidate and its digest/SBOM evidence. Use such candidates exclusively in the isolated staging procedure in [RELEASE.md](RELEASE.md). Stable publication requires the accepted index digest and fresh checks; it promotes the same image without rebuilding. Stable publication remains a separate, explicit main-branch CI run. Reproduce the smoke tests on a Linux Docker host with the following commands.

    docker build -t mcp-satel-integra:ci .
    timeout 120 python3 scripts/smoke.py

After a release is published, use the prebuilt image in Compose. Set SATEL_IMAGE to the release's multi-platform digest, for example `ghcr.io/solarssk/mcp-satel-integra@sha256:<index-digest>`. Then run:

    docker compose -f compose.yaml -f compose.release.yaml -f compose.encrypted.yaml up -d --no-build

Omit the encrypted overlay for hardware-disabled setup or an explicitly configured isolated-plaintext lab panel. Never mount an ETHM key for plaintext. This keeps the same private network, secrets files and data volume. For rollback, select the last verified digest in SATEL_IMAGE and recreate the service.

To rotate the hub token, stop gateway traffic, replace secrets/token, preserve UID 10001 read access and recreate the service using the same Compose files with up -d --force-recreate. Update the gateway credential, check that the old token returns 401 and run capabilities with the new token before restoring traffic. The ETHM key is independent. Coordinate its rotation with the installer and every other integration client. Keep encryption enabled.

Before upgrading, stop the service and back up the profiles volume privately. For rollback, rebuild the last verified checkout with the same Compose overlays, restore the matching profile backup if required and verify capabilities. Before restoring traffic to a panel-backed service, call panel_info through the authenticated gateway and confirm the expected panel responds. If that fails, keep traffic paused and check the key mount and ETHM connection. Avoid down -v. If the panel connection is busy, stop this service, let the existing client reconnect and compare its status with the keypad before trying again.
