---
name: vuln-patcher
description: Read Conforma vulnerability tickets, including org-wide golang CVE tickets that span the conforma org's Go repositories, classify remediation, and prepare verified release patches for UBI RPM or Go-module fixes, or hand off a blocked ticket when no fixed dependency is reachable. Use when given a Jira vulnerability URL or engineering errata reference.
---

# Prepare a Conforma vulnerability patch

Provide a Jira browse URL or an engineering errata reference, for example:

```text
https://redhat.atlassian.net/browse/EC-2217
RHSA 172528
```

The Jira issue or complete pasted errata text is the source for the vulnerability, advisory, affected component, fixed version, and release scope. Do not infer package or module versions from an issue key or title.

This skill is written to the Agent Skills format and does not depend on a specific agent harness, tool name, or personal runtime environment variable. Use capabilities available in the user's environment. If a required capability is unavailable, stop and ask for the missing input rather than guessing or claiming verification.

The package includes `scripts/active-release-branches.sh` and `scripts/assess.sh`. In the command examples, `SKILL_DIR` means the absolute directory containing this file, and `CLI_REPO` means the verified CLI checkout. Resolve each path from the loaded skill and user input; never assume the shell working directory is either directory.

## Supported remediation classes

This workflow supports two concrete fix classes:

1. **UBI RPM:** The advisory names an exact RPM NVR. The fix is a pinned `ubi-minimal` digest update in the Conforma CLI image branches.
2. **Go module:** The advisory names a Go module and fixed version. The fix is a dependency update in each affected repository and branch, followed by source, test, and image-revision verification. Org-wide golang CVE tickets can affect every Go repository in the conforma org, not only the CLI; derive the scope as described in "Go-module org scope" below. A purely transitive module may have no reachable fixed version; classify that ticket blocked instead of forcing a patch.

For other source-code, product, configuration, or image vulnerabilities, classify the issue and return a remediation handoff. Do not invent a patch workflow or apply an unrelated UBI update.

## Inputs

| Input | Required | Default | Example |
|---|---:|---|---|
| Jira browse URL or RHSA reference | yes | none; ask if absent | `https://redhat.atlassian.net/browse/EC-2217` or `RHSA 172528` |
| Conforma CLI checkout | yes for CLI patch work | use a verified checkout supplied by the user; otherwise ask whether to provide a path or authorize a clone of their personal fork | `/work/cli` |
| Affected org repositories | golang CVE tickets | derive from the ticket's repository list, or the default org scope matrix below | `.conforma/cli`, `.conforma/policy`, `.conforma/go-gather` |
| Release scope | confirm | current Pyxis releases plus `main` | `release-v0.7`, `release-v0.8` |
| Registry authentication | as needed | existing host login | `podman login registry.redhat.io` |

## CLI checkout and fork

Before local patch work, resolve a writable Conforma CLI checkout. If the user has not supplied a path and no valid checkout is already available, ask:

> Do you want to provide the path to an existing `conforma/cli` checkout, or authorize me to clone it? I expect your personal fork as `origin` and the Conforma CLI repository as `upstream`.

If the user provides a checkout path, verify that it is the Conforma CLI repository and inspect its remotes. If the user authorizes a clone:

- Use a verified personal fork URL as `origin`; do not guess the fork URL from a username.
- Use a writable task workspace for the clone. If no suitable destination is available, ask the user where to put it.
- Set or verify `upstream` points to `https://github.com/conforma/cli.git` or its canonical SSH equivalent.
- Do not clone the upstream repository as the user's writable `origin`.

If the authenticated environment can identify a fork, confirm that it is a fork of `conforma/cli` owned by the current user before using it. Otherwise ask the user for the exact fork URL. Never push directly to the upstream repository.

After selecting a checkout, use its absolute path as `CLI_REPO` in the command examples, or substitute the path directly. Do not proceed with branch work until the checkout and remotes are unambiguous.

## Input normalization and advisory handoff

Accept a Jira browse URL or an engineering errata reference. Normalize case, whitespace, and separators for numeric engineering references, for example:

```text
RHSA 172528
rhsa    172528
RHSA-172528
```

For an engineering number, construct:

```text
https://errata.engineering.redhat.com/errata/show_text/<number>
```

Show that URL to the user, ask them to visit it and paste the complete page, then stop and wait. Continue normal intake when the pasted content arrives. Do not claim to have read the page if the network blocks it.

Recognize published advisory identifiers such as `RHSA-2026:69126` and `RHSA-2026:67910-02` when they appear in Jira or pasted advisory content. Those identifiers are evidence to record, but they are not engineering errata numbers. If the only input is a published advisory ID, ask the user for the corresponding engineering errata number or URL rather than guessing a `show_text` path.

## Jira intake

1. Validate the URL host and extract the issue key from `/browse/<PROJECT>-<number>`. Reject non-browse URLs or missing issue keys.
2. Use an authenticated Jira read capability available in the current environment to fetch the issue, comments, attachments, links, and relevant fields. Request the full issue and complete comments in a readable format. Do not assume a particular connector or tool name.
3. Follow remote issue links when they point to an advisory, CVE record, release tracker, or related Jira issue. Read linked Jira issues as needed.
4. Read the complete issue and comments before deciding. Jira descriptions may be empty; use linked advisory data and comments as evidence. If Jira access fails, report the failed read; if required evidence is missing or truncated, ask the user for the complete issue description, comments, and linked advisory evidence.
5. Extract and record:
   - Jira key and URL
   - CVE, RHSA, or other advisory identifier
   - affected component and artifact
   - exact fixed RPM NVR, or Go module and fixed version
   - affected product releases and image tags
   - links and comments supporting the fix
6. Do not edit, comment on, transition, or otherwise write to Jira.

## Scope and repository preflight

Run the CLI preflight in this section only when `conforma/cli` is in scope. A ticket scoped to other repositories skips the CLI checkout and the Pyxis release-branch resolution; resolve those repositories as described in "Go-module org scope".

Resolve and verify `CLI_REPO` before mutation:

- Verify `origin` is the user's personal fork and `upstream` is the intended Conforma repository by inspecting `git remote -v`.
- Require a clean worktree.
- Check `git`, `go`, `podman`, `skopeo`, `rpm`, `rpmdev-vercmp`, `jq`, `yq`, `curl`, and `sha256sum` as required by the selected remediation class.
- For RPM assessment, `scripts/assess.sh` downloads `current-release-tags.sh` and `rpm-version-checker.sh` from an immutable `conforma/hacks` commit, verifies each expected SHA-256 before execution, and removes them on exit. The pinned revision and hashes are in the script; no `conforma/hacks` checkout is needed.
- Fetch all in-scope upstream branches with `git fetch upstream --prune '+refs/heads/*:refs/remotes/upstream/*'`; a plain fetch honors the configured fetch refspec and can leave branches stale in a single-branch clone.
- Run the bundled release-branch helper on every CLI-scoped invocation. It fetches the current Pyxis configuration and extracts the `rhtas/ec-rhel9` content-stream tags:

  ```bash
  bash "$SKILL_DIR/scripts/active-release-branches.sh" --repo-dir "$CLI_REPO"
  ```

- Map each Pyxis tag `X.Y` to `upstream/release-vX.Y`, verify that the ref exists, and always include `upstream/main`.
- If the Jira/advisory does not specify releases, use every branch returned by Pyxis plus `main`. Never use a cached or hard-coded release list.
- If the Jira/advisory specifies a narrower scope, present the dynamic default and ask the user to confirm or trim it.
- For RPM assessment, compare the Pyxis tags with the tags returned by the downloaded `current-release-tags.sh`; stop if they differ so the checker cannot assess a stale release set.

The release source is checked on every invocation from:

```text
https://gitlab.cee.redhat.com/releng/pyxis-repo-configs/-/raw/main/products/rhtas/rhtas.yaml
```

The bundled `scripts/active-release-branches.sh` helper prints `main` and the current `release-vX.Y` branches derived from Pyxis, verifies the upstream refs, and fails if the configuration cannot be read. It must not silently fall back to a previous result or repository branches.

Stop on a Pyxis read failure, ambiguous fork/upstream relationship, dirty worktree, missing release ref, or unresolved release mapping.

## Go-module org scope

Go-module advisories can affect every Go repository in the conforma org, not
only the CLI. Derive the scope from the ticket first: org-wide golang CVE
tickets list the repositories to fix. Use that list when present, and fall
back to this default matrix when it is not:

| Repository | Branches in scope |
|---|---|
| conforma/cli | `main` plus every `release-vX.Y` reported by Pyxis |
| conforma/policy | `main` only |
| conforma/go-containerregistry | `main` |
| conforma/infra-deployments-ci | `main` |
| conforma/crds | `main` |
| conforma/go-gather | `main` |
| conforma/review-rot | `main` |
| conforma/e2e-tests | `main` |
| conforma/knative-service | `main` |

Resolve every affected repository the same way as the CLI checkout: a
verified checkout supplied by the user or an authorized clone with the
user's personal fork as `origin` and the conforma repository as `upstream`.
Refresh every in-scope upstream branch before inspecting it or branching
from it, regardless of the configured fetch refspec:
`git fetch upstream --prune '+refs/heads/*:refs/remotes/upstream/*'`.
Verify each `upstream/<base>` ref used as evidence or a branch base
matches the remote tip. Never push a patch branch to the conforma upstream.

Sweep rules:

- Check every Go module in each repository, not only the root: nested
  modules such as `tools/`, `acceptance/`, and `api/` keep their own
  `go.mod` and `go.sum`. Match module paths in the require list first, and
  use `go.sum` only to find candidates: a checksum-only match is not an
  affected dependency. Confirm the module is in the module graph
  (`go list -m` or `go mod graph`) before treating it as affected.
- GitHub code search cannot be the sole evidence. It indexes default
  branches only and excludes forks; for example the org's
  `go-containerregistry` fork disappears from results, and `knative-service`
  was underreported in the 2026-11 crypto11 sweep. Confirm each repository
  directly with a clone or a per-branch `go.mod` read.
- Record for every match: module path and version, direct or `// indirect`,
  and whether the package is linked into built binaries under the
  repository's build CGO setting. Modules that require cgo fall out of the
  link set under `CGO_ENABLED=0` (the CLI builds that way), leaving
  `go.mod` and `go.sum` exposure only.
- Present the per-repository, per-branch result matrix before preparing any
  patch, and confirm with the user when the ticket list and the sweep
  disagree.

## Classify the remediation

### RPM/UBI

Require the exact RPM NVR from the advisory Builds list. Do not use a package name or a version copied from a different RHEL point-release stream.

Run the bundled assessor:

```bash
bash "$SKILL_DIR/scripts/assess.sh" \
  --repo-dir "$CLI_REPO" \
  --rpm-nvr "$TARGET_NVR"
```

The assessor must report separately:

1. Whether `registry.access.redhat.com/ubi9/ubi-minimal:latest` contains the target NVR.
2. Which in-scope RHTAS and Conforma images contain the target NVR.
3. Which images still carry an older package.
4. The digest and creation date for every checked image.

The UBI gate must pass before a digest bump is possible. A pinned product image can remain vulnerable after UBI latest is fixed. A source-RPM match such as `coreutils-single` satisfying a target named `coreutils` is valid evidence.

Use the checker's actual `rpmdev-vercmp` results:

- `0`: equal, satisfied
- `11`: installed version is older, upgrade needed
- `12`: installed version is newer, satisfied

If UBI latest lacks the target, stop and report that the base-image rebuild is not available yet. If a package is missing, check sibling subpackages and the source RPM before declaring failure.

For each confirmed branch whose image is stale:

1. Create a branch from current `upstream/<base>`.
2. From the repository root, run that branch's `hack/ubi-base-image-bump.sh --no-commit`. Do not use its default committing form because it does not include the required commit body.
3. Verify the new Dockerfile digest is the UBI digest that passed the gate.
4. Record the old and new digests and every RPM old/new pair from the staged diff.
5. Create the commit with the mandatory UBI commit template below.
6. Inspect the commit and changed files.
7. Stop before pushing; show the exact push command and rendered PR metadata for approval.

### Go module

Require the module path and fixed version from the advisory or authoritative linked evidence. Record the minimum fixed version separately from the version selected for the release.

For each affected repository and branch, resolved from the ticket's repository list or the org scope matrix:

1. Inspect every Go module in the repository at the current upstream tip:
   the root `go.mod`, nested module `go.mod` files such as `tools/`, and the
   relevant `go.sum` entries.
2. From each module root containing the target, run `go list -m -json "$MODULE"` and inspect both `Version` and `Replace`. If a replacement is present, evaluate the replacement's effective version or source, not just the version required in `go.mod`. For a local-path replacement or one without a comparable version, inspect its `go.mod` and source. If you cannot verify that the effective implementation includes the fix, classify the release as `blocked`; do not claim it is fixed.
3. If the effective module version is at or above the fixed version, or the replacement's source is verified to contain the fix, inspect the published image's `org.opencontainers.image.revision` label and verify it matches the release revision containing that dependency update. Report the ticket as already fixed for that release; do not create a no-op patch. Version numbers are not comparable across different module paths: a replacement on another path (including a local replacement) is never fixed because its version is higher than the original module's fixed version; verify the replacement source or use evidence specific to that replacement. If the repository publishes no image, report the release as fixed in source and state that artifact verification is unavailable.
4. Otherwise create a branch from current `upstream/<base>` and update the module with Go tooling. From each affected module root, use:

   ```bash
   go get "$MODULE@$SELECTED_VERSION"
   go mod tidy
   ```

   Run the commands from every affected module root: the repository root when its `go.mod` contains the target, and each nested module directory such as `tools/` or `api/` whose `go.mod` contains the target, even when a root module also exists. Keep the change limited to the named module and generated module files. Do not modify an unverified local replacement as a substitute for an authoritative fixed version.
5. Run `go mod verify`, the repository's focused tests, and `go test ./...`. If nested modules exist, run their module verification and tests too. Do not skip failures.
6. Reinspect every affected `go.mod`, the effective replacement, and the image/source evidence before reporting the release fixed.
7. Create the commit with the mandatory Go-module commit template below.
8. Stop before pushing; show the exact push command and rendered PR metadata for approval.

### Transitive modules and blocked tickets

A `// indirect` module reaches the graph through an importer. For example
sigstore/cosign `pkg/cosign/pkcs11key` pulls crypto11. Verify a bump is
possible before creating branches:

1. Fetch the module's version list from proxy.golang.org
   (`https://proxy.golang.org/<module>/@v/list` and `@latest`) and read the
   fix in the tagged source when the advisory does not name a fixed
   version. Proxy `@latest` can lag newer tags; pin explicit versions.
   Proxy URLs escape uppercase letters in module paths as `!` plus the
   lowercase letter (`github.com/Azure/go-ansiterm` becomes
   `github.com/!azure/go-ansiterm`); prefer
   `go list -m -versions <module>` over hand-built URLs.
2. When a newer line exists on the required path, verify it is actually
   fixed by reading the code. New tags on moved module paths can still
   carry vulnerable code; for example `eclipse-keypont/crypto11` v1.7.0-rc1
   still passes GCM nonces unchecked.
3. If no fixed version exists on the required module path, fetch the newest
   `.mod` of the importing modules from proxy.golang.org and the `go.mod` of
   their default branch on GitHub. An importer release that requires the
   fixed module, or a release that no longer requires the affected module
   at all, is an upgrade path: propose bumping the importer in the affected
   repositories, then re-resolve the full module graph. The ticket is
   blocked whenever a vulnerable path remains after every available
   importer upgrade, including when no importer release provides one:
   draft a comment for the ticket (never post it without approval)
   naming the upstream tips and the exact module path and version each
   still pins, and record the revisit check: watch upstream `go.mod` on the
   default branch, or proxy `@v/list`, for a release that requires the
   fixed module or drops the affected module, then bump the importers in
   the affected repositories.
4. Interim remediation, only with explicit user approval: a `replace`
   directive pinning the affected module path to a fixed module. Precedent:
   the containerd/v2 replace in https://github.com/conforma/policy/pull/1979.
   Validate before proposing: `go mod edit -replace`, `go mod tidy` runs
   clean, `go.sum` no longer references the affected paths, and the
   replacement's exported API covers every symbol the importers use (read
   the importers' source; compile-test when the build uses cgo).

A Go-module version in source is not by itself proof that a published image contains it. Correlate the image source-revision label with the inspected release commit, or report that artifact verification is unavailable.

## Commit and pull request templates

Use these templates for every prepared patch. Pull request 3570 is the canonical UBI example:
https://github.com/conforma/cli/pull/3570. Replace only the angle-bracket placeholders.

Set `<base>` to the affected base branch label, such as `main` or `release-v0.9`, not the temporary patch branch name. If a Jira browse URL is available, include exactly one `Ref: <JIRA_BROWSE_URL>` line in both the commit message and PR body; otherwise omit it. Do not include RHSA, engineering errata, advisory, or other non-Jira links in either artifact.

### UBI/RPM

Commit message:

```text
chore(deps): Update ubi-minimal base image

Old digest: sha256:<OLD_DIGEST>
New digest: sha256:<NEW_DIGEST>

RPM changes:

- <OLD_RPM_NVR>
+ <NEW_RPM_NVR>

Ref: <JIRA_BROWSE_URL>
```

PR title:

```text
chore(deps): Update ubi-minimal base image (<base>)
```

PR body:

````markdown
Update ubi-minimal base image to latest digest.

Old digest: `sha256:<OLD_DIGEST>`
New digest: `sha256:<NEW_DIGEST>`

### RPM changes

```diff
- <OLD_RPM_NVR>
+ <NEW_RPM_NVR>
```

Ref: <JIRA_BROWSE_URL>
````

Include only RPMs that changed, with one `-`/`+` pair per RPM.

### Go module

Use the same structure for module patches, replacing the dependency-specific values as follows. A replace-directive patch shows the directive in the diff block instead of the module version pair:

```diff
- <MODULE> <OLD_VERSION>
+ replace <MODULE> => <FIXED_MODULE> <NEW_VERSION>
```

Commit message:

```text
chore(deps): Update <DEPENDENCY>

Old version: <OLD_VERSION>
New version: <NEW_VERSION>

Go module changes:

- <MODULE> <OLD_VERSION>
+ <MODULE> <NEW_VERSION>

Ref: <JIRA_BROWSE_URL>
```

PR title:

```text
chore(deps): Update <DEPENDENCY> (<base>)
```

PR body:

````markdown
Update <DEPENDENCY> to `<NEW_VERSION>`.

Old version: `<OLD_VERSION>`
New version: `<NEW_VERSION>`

### Go module changes

```diff
- <MODULE> <OLD_VERSION>
+ <MODULE> <NEW_VERSION>
```

Ref: <JIRA_BROWSE_URL>
````

Before reporting a patch as prepared, render and inspect all three artifacts: the commit message, PR title, and PR body. Keep required lines single-line. Do not push or create the PR without approval.

## Output

Return a Jira-linked report with these sections:

1. **Ticket:** key, URL, status, advisory/CVE, and evidence sources.
2. **Classification:** `rpm/ubi`, `go-module`, `unsupported`, or `blocked`.
3. **Release matrix:** one row per affected release, image, or repository
   branch:

   | Release/image/repo branch | Current evidence | In scope | Action |
   |---|---|---:|---|
   | ... | fixed version, digest, or source revision | yes/no | fixed / patch / blocked |

4. **Changes:** branch, files, commit, and test results for each prepared patch.
5. **Handoff:** exact push commands, with push and PR creation pending approval.
6. **Risks:** missing advisory data, stale artifact, registry failure, or unsupported remediation.

If no patch is needed, say why for every affected release. If the issue is unsupported, provide the extracted evidence and next owner/action rather than claiming success.

## Failure and safety rules

- Missing or malformed input: ask for a Jira `/browse/KEY-123` URL or an engineering `RHSA <number>` reference.
- Published advisory ID without an engineering errata number: ask for the engineering number or URL; do not guess the mapping.
- Errata page not pasted or truncated: stop and request the complete contents.
- Jira access failure or truncated issue/comments: stop and request complete inputs.
- Missing exact fixed NVR/module version for an RPM or a direct module: stop and ask for advisory Builds or equivalent authoritative evidence. For a transitive Go module, apply the next rule instead.
- Transitive Go module with no reachable fixed version and no importer release that requires the fixed module or drops the affected module: classify the ticket blocked and draft the ticket comment naming the upstream pins. Do not force a bump, and add no `replace` directive without user approval.
- No checkout available: ask whether the user will provide an existing checkout path or authorize a clone of their personal fork; never guess the fork URL.
- Non-RPM/non-Go vulnerability: classify and hand off; do not guess.
- UBI latest lacks an RPM fix: stop; do not bump a digest.
- Registry authentication failure: request host login and report any UBI-only evidence separately.
- Download, checksum mismatch, or execution failure for either pinned `conforma/hacks` assessor script: stop and report the exact URL and error.
- Unverifiable or vulnerable module replacement: classify the release as `blocked`; do not report it fixed based only on the required version.
- Pyxis configuration read or parse failure: stop; never use a stale release list.
- Dirty worktree or ambiguous remotes: stop before branch work.
- Already-fixed release: provide evidence and do not force a commit.
- Test or artifact verification failure: report the failure; do not call the release fixed.
- Push, PR, Jira comment, Jira transition, or other external write: show the pending operation and wait for explicit approval.
