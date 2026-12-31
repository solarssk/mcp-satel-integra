<h1 align="center">Release plan · 0.2.0</h1>

<p align="center">
  🇬🇧 <strong>English</strong> &nbsp;·&nbsp; 🇵🇱 <a href="ROADMAP.pl.md">Polski</a>
</p>

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Compatibility</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/solarssk/mcp-satel-integra/milestone/2"><strong>Milestone</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/solarssk/mcp-satel-integra/issues?q=is%3Aissue%20is%3Aopen"><strong>Open issues</strong></a>
</p>

The first release targets one ETHM-1 Plus integration client on an isolated test network with existing plaintext integration. Keep encryption enabled wherever it is already in use. The server exposes 28 read-only tools by default. A separate encrypted instance can opt into account reads. Arming, disarming, user management and installer programming are outside this release.

## Plan for 0.2.0

[Version 0.1.0](https://github.com/solarssk/mcp-satel-integra/releases/tag/v0.1.0) is available. [#82](https://github.com/solarssk/mcp-satel-integra/issues/82) confirmed temporary zone bypass and restoration. Output commands 88–89 and restoration still need hardware checks. Compare the vendor reference in [#61](https://github.com/solarssk/mcp-satel-integra/issues/61) before expanding encrypted compatibility claims. See the remaining tasks below.

## Release checklist

Use the **same multi-platform image digest** for the gateway and hardware checks. A new build requires a new acceptance record. Keep all installation details private.

| Step | Evidence to collect | Tracking |
| --- | --- | --- |
| Verify repository controls | Check the effective merge requirements, private reporting, automatic branch cleanup and dependency protection in GitHub. | [#9](https://github.com/solarssk/mcp-satel-integra/issues/9) |
| Verify the candidate | Check the exact revision, both architectures, scan reports and checksums. Rehearse portal access, denial, token rotation and rollback. | [#8](https://github.com/solarssk/mcp-satel-integra/issues/8) · [#10](https://github.com/solarssk/mcp-satel-integra/issues/10) |
| Verify panel reads | Compare single and sequential reads on an isolated bench. Check model, clock, status and supported commands against known readings. Record unsupported options separately. | [#47](https://github.com/solarssk/mcp-satel-integra/issues/47) · [#38](https://github.com/solarssk/mcp-satel-integra/issues/38) |
| Publish the accepted build | Recheck the accepted digest, review both SBOMs and publish tested compatibility and limitations with the release notes. | [#8](https://github.com/solarssk/mcp-satel-integra/issues/8) · [#10](https://github.com/solarssk/mcp-satel-integra/issues/10) |

[Gateway checks](GATEWAY.md) · [Hardware checklist](RELEASE.md) · [Release notes](CHANGELOG.md)

## Follow-up compatibility

| Topic | What remains unverified |
| --- | --- |
| [#1](https://github.com/solarssk/mcp-satel-integra/issues/1) Encrypted ETHM | Current manufacturer details and interoperability on physical hardware. |
| [#6](https://github.com/solarssk/mcp-satel-integra/issues/6) Simultaneous clients | Two independent clients and recovery on the same module. Use a single owner. |

## External services

- [#26](https://github.com/solarssk/mcp-satel-integra/issues/26) Codecov processing and the external GitHub status. CI independently enforces 100% statement and branch coverage with coverage.py.
- [#27](https://github.com/solarssk/mcp-satel-integra/issues/27) Hosted Codex Review on the exact revision. An independent review remains available while the hosted service is unresolved.

## Implemented

| Feature | Tracking |
| --- | --- |
| Bounded transport, panel and module capabilities, event and trouble decoding | [#2](https://github.com/solarssk/mcp-satel-integra/issues/2) · [#3](https://github.com/solarssk/mcp-satel-integra/issues/3) · [#4](https://github.com/solarssk/mcp-satel-integra/issues/4) |
| Local profiles and MCP transports | [#5](https://github.com/solarssk/mcp-satel-integra/issues/5) · [#7](https://github.com/solarssk/mcp-satel-integra/issues/7) |
| Polish explanations, reports, alarms and history | [#50](https://github.com/solarssk/mcp-satel-integra/issues/50) · [#52](https://github.com/solarssk/mcp-satel-integra/issues/52) · [#54](https://github.com/solarssk/mcp-satel-integra/issues/54) |

Check the linked issues for current results. A passing synthetic test covers the implementation only.
