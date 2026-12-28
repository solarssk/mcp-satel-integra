// scripts/check-pr-docs-impact.mjs
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const eventPath = process.env.GITHUB_EVENT_PATH;
const event = JSON.parse(readFileSync(eventPath, "utf8"));
const pullRequest = event.pull_request;
if (!pullRequest) process.exit(0);

// Automated dependency PRs can't fill in a hand-written template body. Match the author, never
// the branch name: anyone can open a PR from a branch called dependabot/....
if ((pullRequest.user?.login ?? "") === "dependabot[bot]") process.exit(0);

const body = pullRequest.body ?? "";
const docsUpdated = /^- \[[xX]\] Docs updated\s*$/m.test(body);
// A real reason is required: the template's own placeholder text does not count.
const noDocsUpdate = /^- \[[xX]\] No doc update needed: (?!<state the reason>\s*$)\S.+$/m.test(body);

if (docsUpdated === noDocsUpdate) {
  console.error(
    "Select exactly one Documentation impact declaration, with a real reason if none is needed.",
  );
  process.exit(1);
}

// DOCS_PATHS: the paths this repo considers "docs" for this check's purposes.
// Adjust to match your own layout (docs/wiki/, SECURITY.md, README.md, ...).
const DOCS_PATHS = [
  "docs/", "README.md", "PROTOCOL.md", "SECURITY.md", "ROADMAP.md",
  "CONTRIBUTING.md", "RELEASE.md", "GATEWAY.md", "CHANGELOG.md",
];
const changedFiles = execFileSync(
  "/usr/bin/git",
  ["diff", "--name-only", `${pullRequest.base.sha}...${pullRequest.head.sha}`],
  { encoding: "utf8" },
).split("\n").filter(Boolean);
const docsChanged = changedFiles.some((file) => DOCS_PATHS.some((path) =>
  path.endsWith("/") ? file.startsWith(path) : file === path,
));

if (docsUpdated && !docsChanged) {
  console.error("'Docs updated' is selected but none of the declared doc paths actually changed.");
  process.exit(1);
}
if (noDocsUpdate && docsChanged) {
  console.error("A declared doc path changed; select 'Docs updated' instead.");
  process.exit(1);
}

console.log("Documentation impact declaration is consistent with the diff.");
