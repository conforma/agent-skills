---
name: create-future-sprints
description: Maintain three upcoming numbered Conforma sprints in Jira EC. Use when asked to create future sprints, keep three sprints ahead, or top up the sprint backlog. Defaults to dry run; --apply creates only missing sprints. Never starts or closes sprints.
---

# Create future Conforma sprints

Keep the next three numbered sprints ready, creating only what is missing and leaving sprint lifecycle decisions to the team.

## Prerequisites

- An authenticated Atlassian MCP integration exposing the board, sprint-read, and sprint-create operations below. If a required capability is unavailable, stop and explain what integration is missing; do not improvise another write path. The user can create the planned sprint manually in the Jira backlog instead.
- Python 3.9+ with `America/New_York` timezone data for the offline calendar calculation.

This is an opt-in Conforma team workflow, not a requirement to adopt these planning conventions. Pass the mode flags in the user request or through the active client's native skill invocation.

## Step 1: Establish mode and scope

- Site (`cloudId`): `https://redhat.atlassian.net`; project: `EC`; preferred Scrum board: `Conforma Team`.
- Match complete, case-sensitive names: `Conforma ([0-9]{2})-([0-9]{2})`. The first number is the year and the second is the sprint number within that year, starting at `01`.
- Maintain **three numbered future sprints in addition to the active sprint**, not three total. Ignore nonmatching holding buckets such as Someday, Departure Lounge, and Candidates for next sprints.
- Default, `dry-run`, or `--dry-run`: **DRY RUN**, reads only. `--apply`: **APPLY**, authorizing creation of missing sprints only. Conflicting modes or other arguments require clarification.
- Dates are planning metadata, **not lifecycle triggers**. Use Jira's actual `active`/`future` states even if a planned end date has passed. Never automatically start, end, close, update, rename, delete, or reschedule any existing sprint. Do not create Jira issues or invoke the deployment-story skill automatically.
- New sprints normally run three calendar weeks, starting and ending Wednesday at **10am America/New_York**. Exact elapsed hours are unimportant. Existing durations and timestamps need not be normalized. A one-time timestamp gap from legacy dates is explicitly acceptable.
- Omit the goal when creating; preserve any goal on existing sprints.

State the mode and scope before making calls. Use Atlassian MCP for all Jira access. Use the client's tool-discovery mechanism when needed, and Atlassian `discover` to obtain exact operation contracts before calling execute-family tools. Follow live tool schemas rather than guessing parameters.

Example requests:

```text
Use create-future-sprints to preview the next three sprints.
Use create-future-sprints with --dry-run.
Use create-future-sprints with --apply.
```

## Step 2: Read the board and sprint inventory

1. Discover and call `listJiraBoards` through `executeRead`, with `projectKeyOrId: "EC"`, `type: "CMPScrum"`, `startAt: 0`, and `maxResults: 50`. Paginate until `isLast` is true or the reported total is covered.
2. Choose the uniquely named `Conforma Team` board. If absent but exactly one EC Scrum board exists, use it and report its name. Otherwise ask instead of choosing arbitrarily. Use the selected board's `id` from this response for subsequent calls; discover it every run rather than copying an ID from an example.
3. Discover and call `listJiraBoardSprints` separately with `state: "active"` and `state: "future"`, using the selected board ID. Start at offset 0, fetch 50 per page, and read every page. Use sprint metadata, not issue searches, so empty sprints are counted.
4. Require exactly one active sprint matching the name pattern. If there is none or more than one, stop and ask. Do not infer the active sprint from dates or choose the latest by name.
5. Deduplicate records by ID. Duplicate matching names on different sprint IDs, an unexpectedly shared matching sprint from another origin board, or an incomplete/failed read blocks creation; report the ambiguity rather than risking duplicates. Record excluded nonmatching names.

## Step 3: Plan the next three slots

Begin with the active sprint's name and planned end date. Require a usable end date; if absent, ask for the next start date instead of guessing from today. Generate exactly three successor slots:

1. Use the predecessor's planned end **calendar day** as the next start day, at 10am Eastern. For legacy midnight-UTC timestamps, treat the ISO date portion as the intended calendar day, not the previous evening in Eastern time. Otherwise use the Eastern calendar day. If the day is not Wednesday, ask which Wednesday is intended rather than silently shifting the schedule.
2. If that start day falls in the same year as the predecessor's name, increment its sprint number. If it is the next year, reset to `01`. Do not hard-code 17 sprints per year: a year may have an `18`. Do not derive sprint numbers from ISO week numbers. If the year jumps unexpectedly or naming is inconsistent, ask.
3. Set the proposed end to three calendar weeks later at 10am Eastern. Use `America/New_York`, not a fixed EST/UTC offset. Do not enforce an exact number of seconds across daylight-saving changes.
4. If a future sprint with the exact generated name exists, mark **SKIP — exists**, leaving all of its fields untouched. Use its existing end date to anchor the following slot when available; otherwise use the projected end date in memory and report that assumption. Different existing times or durations are not blockers by themselves.
5. If the name does not exist, mark **CREATE** and use its projected end date for the following slot.

Use Python's standard library for calendar arithmetic rather than mental UTC conversions. This example computes one successor; replace both arguments with the current predecessor's values and repeat as needed:

```bash
python3 - 'Conforma 30-02' '2030-02-13T00:00:00.000Z' <<'PY'
import json
import re
import sys
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

name, raw_end = sys.argv[1:]
match = re.fullmatch(r'Conforma ([0-9]{2})-([0-9]{2})', name)
if not match or int(match[2]) < 1:
    raise SystemExit('Invalid predecessor name; ask for clarification')
end = datetime.fromisoformat(raw_end.replace('Z', '+00:00'))
if end.tzinfo is None:
    raise SystemExit('End date needs a timezone; ask for clarification')
eastern = ZoneInfo('America/New_York')
legacy_midnight = end.utcoffset() == timedelta(0) and end.time() == time(0)
day = end.date() if legacy_midnight else end.astimezone(eastern).date()
if day.weekday() != 2:
    raise SystemExit('Next start day is not Wednesday; ask which date is intended')
year = 2000 + int(match[1])
if day.year == year:
    number = int(match[2]) + 1
elif day.year == year + 1:
    number = 1
else:
    raise SystemExit('Unexpected year change; ask for clarification')
if not 2000 <= day.year <= 2099 or number > 99:
    raise SystemExit('Name is outside the supported YY-NN range')
start = datetime.combine(day, time(10), tzinfo=eastern)
finish = start + timedelta(weeks=3)
print(json.dumps({
    'name': f'Conforma {day.year % 100:02d}-{number:02d}',
    'startDate': start.isoformat(),
    'endDate': finish.isoformat(),
    'boundaryGapHours': (start.astimezone(timezone.utc) - end.astimezone(timezone.utc)).total_seconds() / 3600,
}, indent=2))
PY
```

Compare the three planned names against **all matching future sprints**. If there are more than three, or any matching future sprint falls outside those three slots, report the excess/inconsistent inventory and **do not create anything**. Do not delete extras to remove clutter, or fill gaps in a way that pushes the total above three. Ask for a separate cleanup decision if needed.

Show a table of the three slots: name, existing ID or missing, planned dates in Eastern time, and SKIP/CREATE. Distinguish existing stored times from proposed times. Briefly note legacy boundary gaps without trying to fix them. Do not reject an otherwise valid plan merely because its elapsed duration differs by an hour or existing durations differ from three weeks.

In **DRY RUN**, proceed directly to Step 5. Do not test creates or other mutations.

## Step 4: Create missing sprints only when authorized

Execute only with `--apply`. Print the plan before writing, then create missing sprints in order, sequentially.

Immediately before each create, refresh all pages of active and future sprint metadata. Recompute the plan. If the active sprint changed, stop and report that a new run is needed. If someone created the target already, skip it. Stop on duplicate names, excess inventory, conflicting dates/names, or missing information. Never exceed three matching future sprints. Do not run concurrent copies of this skill: Jira does not guarantee name uniqueness.

Discover `manageJiraSprint` and the appropriate executor. The current MCP exposes it through `executeDestructive`, but **only `action: "create"` is permitted by this workflow**. Use the selected board ID and the generated name, `startDate`, and `endDate`. The API accepts explicit dates, not the UI's duration selector; omit any unsupported `duration` argument. Omit `goal`, `sprintId`, and issue-assignment inputs.

Build `inputs` from runtime values: `action` is `create`; `boardId` is the selected board's numeric `id` from Step 2; `name`, `startDate`, and `endDate` come from the missing slot calculated in Step 3. Do not reuse an ID or schedule from a past run.

Retain each returned sprint ID. After each create, re-list future sprints and verify its ID, exact name, `future` state, origin board, planned dates (allow equivalent UTC representations), and empty/omitted goal. Recompute what remains before another create. If validation fails, report partial success and stop; do not update or delete the sprint as a repair.

On timeout or an unknown result, stop writes, refresh the inventory, and report any uncertain outcome. Never blindly retry a create, since it may have succeeded. Only retry after resolving whether it created a sprint; otherwise ask the user. Never start or close any sprint, including when a planned date has passed.

Finally refresh active/future metadata and confirm the resulting plan has three existing slots and no remaining CREATE actions. This is best-effort rerun safety, not an atomic uniqueness guarantee.

## Step 5: Report results

Report:

- **DRY RUN — no Jira changes made**, or **APPLY** with actual created/skipped/blocked/failed counts.
- Board, active sprint, and the three-slot table with IDs, dates, and proposed/actual actions clearly distinguished.
- **Manual positioning:** For each sprint actually created, including on partial-success runs, remind the user to open the board's backlog, use that sprint's **… → Move sprint up** option as needed, and place it directly below its numbered predecessor. Name both sprints explicitly, for example: “Move Conforma 30-03 directly below Conforma 30-02.” When creating several, list the reminders in sprint order. In a dry run, mention this as a follow-up that would be needed after creation; if nothing is created or proposed, omit the creation reminder. Do not perform API swaps or claim the UI order was fixed or verified.
- Excluded holding buckets, excess inventory, assumptions, legacy time gaps, or incomplete verification.
- Confirmation that existing sprints were not modified and no sprint was started or closed. The team still closes sprints manually; planned end dates do not instruct this skill to close them.
- For an unblocked dry run, tell the user to run `create-future-sprints` again with `--apply`, using their client's supported invocation. Do not claim the create path was tested when only reads were performed.
