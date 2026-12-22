---
name: ensure-konflux-update-stories
description: Ensure upcoming Conforma sprints have a deployment Story in Jira EC. Use when asked to ensure Konflux deployment stories, create sprint deployment tickets, or dry run Konflux stories. Defaults to read-only dry run; requires --apply to create or update Jira issues.
---

# Ensure Konflux deployment stories

Discover future Conforma sprints, plan missing deployment stories or field corrections, and apply only when explicitly authorized.

## Prerequisites

An authenticated Atlassian MCP integration must expose the board/sprint listing, issue search/read, project field metadata, and issue creation/editing operations below. If a required capability is unavailable, stop and explain what integration is missing; do not improvise another write path. The user can use the reported plan to create or correct the Story manually in Jira.

This is an opt-in Conforma team workflow, not a requirement to adopt these planning conventions. Pass mode and sprint flags in the user request or through the active client's native skill invocation.

## Step 1: Establish scope and mode

Use these defaults:

| Setting | Value |
| --- | --- |
| Jira site (`cloudId`) | `https://redhat.atlassian.net` |
| Project | `EC` (Conforma) |
| Preferred Scrum board | `Conforma Team` (discover its ID each run) |
| Sprint state | `future` only; never active or closed |
| Sprint name | Full, case-sensitive match of `Conforma ([0-9]{2}-[0-9]{2})` |
| Story summary | `Deploy updates to RH Konflux (NN-NN)` using the captured suffix |
| Issue type | `Story` |
| Story Points | Numeric `3` |
| Priority | `Normal` |
| Description | Render the default Markdown template below using the target sprint. |

Default description template:

```markdown
We deploy Conforma updates to Konflux once per sprint using a pinned combination of the Conforma CLI, policy, and Tekton tasks.

The process is described in the [release workflow guide](https://github.com/conforma/infra-deployments-ci/blob/main/docs/RELEASE_WORKFLOW.md).

This Jira tracks preparing and shipping a Conforma update to RH Konflux, scheduled for the {sprint_name} sprint starting {sprint_start_date}.
```

Replace `{sprint_name}` with the exact target sprint name and `{sprint_start_date}` with its planned `startDate`, formatted as `Jan 2, 2030` (no leading zero on the day). Treat legacy midnight-UTC timestamps as date-only values using their ISO calendar date; otherwise use the `America/New_York` calendar date. This avoids describing a legacy Wednesday start as Tuesday evening. If `startDate` is absent, omit the entire ` starting {sprint_start_date}` clause and note that the start date is not set; never invent a date or send unresolved placeholders. Render this template for new Stories and for filling explicitly empty descriptions only; continue to preserve existing nonempty descriptions.

Interpret invocation arguments:

- No mode argument, `dry-run`, or `--dry-run`: **DRY RUN**. Call only read-only Jira operations. Do not create, edit, move, comment on, or otherwise mutate Jira objects, even temporarily for testing.
- `--apply`: **APPLY**, authorizing only the changes described by this workflow within the requested sprint scope. If dry-run and apply are both specified, stop and ask which is intended.
- Optional `--sprint NN-NN` or `--sprint "Conforma NN-NN"`: restrict to that exact future sprint. Otherwise include all matching future sprints.
- A request to install, draft, test, or invoke this skill is not implicit permission to write. Without `--apply`, stay read-only. Ask about invalid or ambiguous arguments instead of expanding scope.

Example requests:

```text
Use ensure-konflux-update-stories to preview upcoming deployment stories.
Use ensure-konflux-update-stories with --dry-run --sprint 30-01.
Use ensure-konflux-update-stories with --apply --sprint 30-01.
```

State the mode and sprint scope before making calls. Use the Atlassian MCP for all Jira access, not curl or a separate client. Use the client's tool-discovery mechanism when needed. For operations behind `executeRead`, first use Atlassian `discover` to obtain the exact operation name and input contract; never invent operation names or inputs. Examples below use current MCP contracts; follow live schemas if they change.

## Step 2: Discover the board and future sprints

1. Discover and execute `listJiraBoards` with `projectKeyOrId: "EC"`, `type: "CMPScrum"`, `startAt: 0`, and `maxResults: 50`. Follow every page until `isLast: true` (or the reported total is covered).
2. Select the uniquely named `Conforma Team` board. If that name is absent but there is exactly one EC Scrum board, use it and report its name. If selection is ambiguous or there is no visible board, stop and ask; never pick the first arbitrarily. Do not reuse an unverified hard-coded board ID.
3. Discover and execute `listJiraBoardSprints` with the selected `boardId`, `state: "future"`, `startAt: 0`, and `maxResults: 50`. Follow all pages. Use this sprint listing, not JQL over issues, so empty sprints are included.
4. Keep only sprints whose state is `future` and whose complete name matches the pattern in Step 1. Apply any requested `--sprint` filter. Do not infer future status from dates; future sprints may have no dates. Record excluded names separately.
5. Deduplicate sprint IDs. If different sprint IDs have the same matching name/suffix, mark them blocked: one generated title cannot unambiguously identify both. Sort eligible sprints by start date (when present), then name and ID.
6. If no eligible sprint remains, report that without writing anything. If a requested sprint is absent, explain that it is not an eligible future sprint rather than silently processing others.

## Step 3: Validate Story fields without write probes

1. Discover and execute `listJiraProjectIssueTypesMetadata` with `projectIdOrKey: "EC"`; paginate completely. Resolve the exact `Story` type and its ID.
2. Discover and execute `getJiraIssueTypeMetaWithFields` with `projectIdOrKey: "EC"`, the discovered `issueTypeId`, `requiredFieldsOnly: false`, `startAt: 0`, and `maxResults: 200`. Paginate until all fields are covered. Omitting `requiredFieldsOnly: false` hides optional fields needed here.
3. In the returned `fields` array, find the unique entry whose `name` is exactly `Story Points` and whose `schema.type` is `number`. Its `fieldId` is the custom-field ID to use in issue reads. Keep it as `storyPointsFieldId` for this run; do not guess an ID or copy one from another site. This lookup uses the Story metadata already fetched above, so no extra issue fetch or site-wide field search is needed.
4. Find the `priority` field in the same response and confirm its `allowedValues` contains the exact name `Normal`. For writes, the MCP can resolve `Story Points` and `Normal` by name; use `fields: [{"name":"Story Points","value":3}]` for points, and the tool's priority input or named Priority field as appropriate. For reads, include the discovered `storyPointsFieldId` in `fields`. Reuse these resolutions within the run rather than repeating metadata lookups for every sprint.
5. If a required field cannot be supplied or resolved, or the configured type/points/priority is missing or ambiguous, report the blocker. Do not guess, substitute Medium for Normal, or test a create/edit during a dry run. Jira normally supplies the current user as reporter; if an apply call rejects that default, resolve it through the MCP and report any remaining blocker.

## Step 4: Find existing stories and build the plan

Search across **all EC issues**, not just the target sprint or Story type, to avoid duplicating an exact-title issue in the backlog, another sprint, or another issue type. Do not exclude closed issues.

Use `searchJiraIssuesUsingJql` with:

```json
{
  "cloudId": "https://redhat.atlassian.net",
  "jql": "project = EC AND summary ~ \"Deploy\" AND summary ~ \"Konflux\" ORDER BY key DESC",
  "fields": ["summary", "issuetype", "status"],
  "maxResults": 100,
  "view": "full"
}
```

Follow `nextPageToken` until `isLast: true`. The JQL is only a candidate search: compare the complete returned summary with each generated summary for exact, case-sensitive equality locally. Never treat JQL text matching as exact equality. Report suspicious near-matches for review; do not rename them automatically.

Before planning a sprint with a known returned issue key from an earlier create (including pending keys reported by a previous run), reconcile that issue directly with `getJiraIssue`. Missing JQL results do not mean the known issue is missing. Do not plan another **CREATE** for that sprint. If reconciliation is incomplete, mark it **PENDING VERIFICATION**; other unblocked sprints may continue.

For each eligible sprint:

- **No exact-title issue and no known created issue:** plan **CREATE**, with all values from Step 1 and assignment to that sprint's numeric ID.
- **Multiple exact-title issues:** **BLOCKED**; list all keys. Do not create or choose one.
- **One exact-title issue of a type other than Story:** **BLOCKED**; report it. Do not duplicate or convert it.
- **One exact-title Story:** verify membership with a read-only JQL search `project = EC AND key = <issueKey> AND sprint = <targetSprintId>`, substituting the actual issue key and discovered numeric sprint ID before calling the tool. Require the key to be returned. If not, **BLOCKED**: the story is elsewhere; report it rather than moving it or creating another. If the Story is already Done/Closed, also block for review rather than reopening it or creating a duplicate.
- For a non-done Story already in the target sprint, read its `summary`, `issuetype`, `status`, `priority`, `description`, and the resolved Story Points field (use `view: "full"` and explicit field IDs). MCP may return custom fields under `fields.customFields` with human-readable labels and an inner `value`; do not assume raw `customfield_*` keys. A missing/unreturned field is not proof that its value is null: obtain an explicit value before planning an edit.
- If points are not numeric `3`, priority is not `Normal`, or description is explicitly empty, plan **UPDATE** with only those corrections. Fill an empty description with the default text. Preserve a nonempty description, even if different, and note that it was preserved. Leave assignee, status, labels, security level, and all unrelated fields untouched.
- If no correction is needed, plan **SKIP — already correct**.

Show one plan row per sprint: sprint name/ID, expected summary, existing issue link if any, action, and exact proposed changes or blocker. An incomplete read, permission error, or failed page means **BLOCKED**, not "missing"; do not create based on an incomplete search.

**In DRY RUN, skip Step 5 and go straight to Step 6.**

## Step 5: Apply authorized changes and verify

Execute this step only with `--apply`. Print the plan before writing. Process unblocked sprints sequentially; do not run concurrent creates or parallel copies of this skill. There is no Jira uniqueness constraint on summaries, so describe this as rerun-safe best effort, not atomic exactly-once creation.

Immediately before each mutation, refresh the future sprint listing and candidate search (all pages). Recompute that sprint's plan and stop on new duplicates, changes of state/name, missing data, or ambiguity. When setting a description, render it from this refreshed sprint's actual name and `startDate`, not the earlier plan, today's date, or a date calculated from the sprint number. Re-read existing fields before edits. If a new issue now exists, reuse/replan it instead of creating. Never change a sprint that has become active or closed.

For **CREATE**, use `createJiraIssue` with the generated summary, the default description, `contentFormat: "markdown"`, `issueType: "Story"`, `priority: "Normal"`, the named `Story Points` field set to numeric `3`, and `sprint: {"id":"<target sprint ID>"}` using the ID discovered in Step 2. Example payload template:

```json
{
  "cloudId": "https://redhat.atlassian.net",
  "projectKey": "EC",
  "summary": "Deploy updates to RH Konflux (30-01)",
  "issueType": "Story",
  "description": "We deploy Conforma updates to Konflux once per sprint using a pinned combination of the Conforma CLI, policy, and Tekton tasks.\n\nThe process is described in the [release workflow guide](https://github.com/conforma/infra-deployments-ci/blob/main/docs/RELEASE_WORKFLOW.md).\n\nThis Jira tracks preparing and shipping a Conforma update to RH Konflux, scheduled for the {sprint_name} sprint starting {sprint_start_date}.",
  "contentFormat": "markdown",
  "priority": "Normal",
  "fields": [{"name": "Story Points", "value": 3}],
  "sprint": {"id": "<target sprint ID>"}
}
```

Replace `<target sprint ID>` with the discovered numeric ID encoded as a string, generate the summary from the actual sprint, and render the description placeholders as specified in Step 1. Never send placeholders literally; the example is not authorization to create that specific ticket.

For **UPDATE**, use `editJiraIssue` with its list-of-fields input, sending only changed fields, for example `[{"name":"Story Points","value":3},{"name":"Priority","value":{"name":"Normal"}}]`. Include Description only when it was explicitly empty, using the default Markdown and `contentFormat: "markdown"`. Do not send a replacement description just to update points or priority.

Handle failures conservatively:

- If a create returns an issue key but sprint assignment fails, retain that key: **never create it again**. Retry only the assignment with `transitionJiraIssue` using `sprint: {"id":"<target sprint ID>"}` and no workflow transition. Recheck that the sprint is still future and the issue is not already in a different active/future sprint before retrying; use read-only JQL to test `key = <key> AND (sprint in openSprints() OR sprint in futureSprints())` if needed. If ambiguous, report partial success and ask.
- After a timeout or unknown create outcome, stop writes and search/read again. Do not blindly retry a create; delayed search indexing can hide a successful creation. Report an uncertain outcome rather than risk a duplicate.
- If an edit fails, re-read before retrying: some fields may have been saved. Follow validation repair hints only when they preserve this workflow's scope and desired values.
- Never delete an issue as rollback, change workflow status, or create/update/start/close a sprint.

Verify each changed issue using explicit fields and target-sprint JQL as in Step 4. Check exact summary, Story type, numeric 3 points, Normal priority, membership, and that the description link was stored when newly set. Report incomplete verification as such; a default edit response may omit the points field.

After a successful create, retain its returned issue key together with the target sprint ID. If verification is incomplete, reconcile with `getJiraIssue` by that key, checking the fields and stored sprint membership directly where available. If checks remain incomplete, report **PENDING VERIFICATION**, not a missing tracker or a failed create. Include pending issue keys and sprint IDs in the report so a later run can reconcile them first.

Finally refresh candidates and reconcile known returned keys before recomputing the dry-run plan, following Step 4's guard against another CREATE for the affected sprint. Confirm no further CREATE/UPDATE only for fully verified sprints; report any remaining verification as pending.

## Step 6: Report results

Report:

- **DRY RUN — no Jira changes made**, or **APPLY** with actual created/updated/skipped/blocked/failed counts. Distinguish proposed actions from successful writes.
- Board, future-sprint scope, and the per-sprint plan/results table with issue links.
- Excluded nonmatching future buckets, preserved descriptions, ambiguities, partial/uncertain outcomes, and any fields that could not be verified.
- For a dry run, suggest running `ensure-konflux-update-stories` again with `--apply --sprint NN-NN` through the client's supported invocation, substituting a real sprint suffix and preferably applying to one sprint first.
- Do not claim write-path or idempotence verification when only a read-only dry run was performed.
