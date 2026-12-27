# Repository instructions

Tier: 2 (see [playbook](https://github.com/solarssk/playbook/blob/main/docs/tiers.md))

This runs as a network service in Docker and processes sensitive alarm data.
Use synthetic fixtures. Never point CI at an installation, log tokens or accept arbitrary panel commands.
Preserve stdio, Streamable HTTP and the Docker entry point. Run the checks in CONTRIBUTING.md.
Use a type label on every issue and PR and link release work to the matching milestone.

Before claiming compliance verify repository settings and the actual Required CI check on a PR.
Zero mandatory approvals suit a solo maintainer. Revisit when another writer joins.
Image publishing requires a scan of the exact candidate and a release SBOM.
