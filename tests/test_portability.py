"""Offline checks for the portable skill catalog and its bundled helper."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
EXPECTED_SKILLS = {
    "capture-context",
    "create-future-sprints",
    "ec-debug-violations",
    "ec-policy-debugging",
    "ec-setup",
    "ensure-konflux-update-stories",
    "generate-policy",
    "groom",
    "mid-sprint-add",
    "renovate-act",
    "renovate-triage",
    "scaffold-repo",
    "sprint-report",
    "sprint-triage",
    "vuln-patcher",
    "write-rule",
}


def markdown_links_exist(markdown_root):
    link_pattern = re.compile(r"\[[^\]\n]*\]\(([^\s)]+)\)")
    missing = []
    for document in markdown_root.rglob("*.md"):
        text = document.read_text(encoding="utf-8")
        for match in link_pattern.finditer(text):
            target = match.group(1).split("#", 1)[0]
            if (
                not target
                or target.startswith(("http:", "https:", "mailto:", "#", "~/"))
                or "{" in target
                or "<" in target
            ):
                continue
            if not (document.parent / target).exists():
                line = text.count("\n", 0, match.start()) + 1
                missing.append(f"{document.relative_to(markdown_root)}:{line}: {target}")
    return missing


def assert_skill_catalog(skills_root):
    skill_dirs = {
        path.parent.name for path in skills_root.rglob("SKILL.md")
    }
    assert skill_dirs == EXPECTED_SKILLS

    for skill_dir in skills_root.iterdir():
        if not skill_dir.is_dir() or not (skill_dir / "SKILL.md").is_file():
            continue
        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        match = re.match(r"\A---\n(.*?)\n---\n", content, re.DOTALL)
        assert match, f"{skill_dir.name}: missing frontmatter"
        fields = {}
        for line in match.group(1).splitlines():
            key, separator, value = line.partition(":")
            assert separator and value.strip(), f"{skill_dir.name}: invalid metadata: {line}"
            assert key not in fields, f"{skill_dir.name}: duplicate metadata field {key}"
            fields[key] = value.strip()
        assert set(fields) == {"name", "description"}, (skill_dir.name, fields)
        assert fields["name"] == skill_dir.name
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", fields["name"])
        assert len(fields["name"]) <= 64
        assert len(fields["description"]) <= 1024

    missing_links = markdown_links_exist(skills_root)
    assert not missing_links, missing_links


def test_skill_catalog_and_local_links():
    assert_skill_catalog(SKILLS)
    vuln_scripts = (SKILLS / "vuln-patcher" / "scripts")
    assert {"active-release-branches.sh", "assess.sh"} <= {
        path.name for path in vuln_scripts.iterdir()
    }
    debug_skill = (SKILLS / "ec-debug-violations" / "SKILL.md").read_text(encoding="utf-8")
    setup_skill = (SKILLS / "ec-setup" / "SKILL.md").read_text(encoding="utf-8")
    assert all(marker in debug_skill for marker in ("snapshot.json", "policy.yaml", "policy/release/"))
    assert "by their contents" in debug_skill
    assert "<policy-name>-<image-name>-<arch>" not in debug_skill
    assert "can discover it automatically" in setup_skill
    assert "--setup-dir" in debug_skill and "--policy" in debug_skill
    missing_links = markdown_links_exist(ROOT)
    assert not missing_links, missing_links
    instructions = "\n".join(
        path.read_text(encoding="utf-8") for path in SKILLS.rglob("*.md")
    )
    for harness_only in (
        "$ARGUMENTS",
        "allowed-tools:",
        "argument-hint:",
        "WebFetch",
        "/skill:",
        "tool_search",
        "/install-plugin",
        "~/.claude/",
        ".claude/settings.json",
        "CLAUDE.md",
    ):
        assert harness_only not in instructions, harness_only
    slash_command = re.compile(
        r"(?<![A-Za-z0-9_./-])/(?:ec-[a-z-]+|groom|mid-sprint-add|"
        r"renovate-(?:act|triage)|scaffold-repo|sprint-(?:report|triage)|"
        r"write-rule|generate-policy)(?=\b|\s)"
    )
    assert not slash_command.search(instructions)
    assert "mcp__work-assistant__jira_sprint_issues" in instructions
    assert "mcp__work-assistant__jira_get_issue" in instructions

    renovate_triage = (SKILLS / "renovate-triage" / "SKILL.md").read_text(encoding="utf-8")
    renovate_act = (SKILLS / "renovate-act" / "SKILL.md").read_text(encoding="utf-8")
    sprint_report = (SKILLS / "sprint-report" / "SKILL.md").read_text(encoding="utf-8")
    assert ".conforma/reports/" in renovate_triage
    assert ".conforma/reports/" in renovate_act
    assert ".claude/reports/" in renovate_act
    assert "same basename" in renovate_act
    assert ".conforma/reports/" in sprint_report
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "skills/ec-policy-debugging /path/to/agent-skills/skills/ec-setup" in readme
    assert "If `--report <path>` was provided" in renovate_act
    assert "Find the generated table row matching both the repository and PR number" in renovate_act
    triage_rules = (SKILLS / "renovate-triage" / "references" / "triage-rules.md").read_text(encoding="utf-8")
    assert 'Compare each PR\'s extracted `base_branch`' in triage_rules
    assert "skip comparing it with `baseBranchPatterns`" in renovate_triage
    assert 'The independent title suffix signal still applies' in triage_rules
    assert 'skip superseded detection for that PR' in triage_rules
    assert 'Exclude PRs with `base_branch == "unknown"` before grouping' in triage_rules
    assert 'Exclude PRs with `base_branch == "unknown"` before grouping' in renovate_triage


def test_helper_runs_from_a_relocated_collection_and_other_working_directory():
    json_log = (
        '{"success":false,"components":[{"name":"app",'
        '"containerImage":"image-ref","violations":[{"msg":"blocked",'
        '"metadata":{"code":"test.rule"}}],"warnings":[]}]}'
    )
    text_log = """Success: false

Components:
- Name: app
  ImageRef: image-ref
  Violations: 1, Warnings: 0, Successes: 0

Results:
✕ [Violation] text.rule
  ImageRef: image-ref
  Reason: blocked

For more information see docs
"""

    with tempfile.TemporaryDirectory(prefix="skill portability ") as temporary:
        temporary_path = Path(temporary)
        copied_skills = temporary_path / "collection with spaces" / "skills"
        shutil.copytree(
            SKILLS,
            copied_skills,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        working_directory = temporary_path / "unrelated working directory"
        working_directory.mkdir()
        helper = copied_skills / "ec-policy-debugging" / "summarize_violations.py"

        cases = (
            (json_log, "input.json", ("Format: json", "test.rule")),
            (text_log, "input.log", ("Format: text", "text.rule")),
        )
        for log, filename, expected in cases:
            log_path = temporary_path / filename
            log_path.write_text(log, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(helper), str(log_path)],
                cwd=working_directory,
                check=True,
                capture_output=True,
                text=True,
            )
            for value in expected:
                assert value in result.stdout

        assert_skill_catalog(copied_skills)


def sprint_calendar_result(name, end):
    instructions = (SKILLS / "create-future-sprints" / "SKILL.md").read_text(encoding="utf-8")
    match = re.search(r"^python3 - [^\n]+ <<'PY'\n(.*?)^PY\n", instructions, re.MULTILINE | re.DOTALL)
    assert match, "Missing runnable sprint calendar example"
    return subprocess.run(
        [sys.executable, "-", name, end],
        input=match.group(1),
        cwd=tempfile.gettempdir(),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_future_sprint_calendar_rollover_and_dst():
    # Fictional examples exercise year rollover, an 18th sprint, and both DST changes.
    cases = (
        ("Conforma 29-17", "2030-01-02T00:00:00Z", "Conforma 30-01",
         "2030-01-02T10:00:00-05:00", "2030-01-23T10:00:00-05:00", 504),
        ("Conforma 30-02", "2030-02-13T00:00:00Z", "Conforma 30-03",
         "2030-02-13T10:00:00-05:00", "2030-03-06T10:00:00-05:00", 504),
        ("Conforma 30-03", "2030-03-06T10:00:00-05:00", "Conforma 30-04",
         "2030-03-06T10:00:00-05:00", "2030-03-27T10:00:00-04:00", 503),
        ("Conforma 30-14", "2030-10-30T10:00:00-04:00", "Conforma 30-15",
         "2030-10-30T10:00:00-04:00", "2030-11-20T10:00:00-05:00", 505),
        ("Conforma 30-17", "2030-12-25T10:00:00-05:00", "Conforma 30-18",
         "2030-12-25T10:00:00-05:00", "2031-01-15T10:00:00-05:00", 504),
        ("Conforma 30-18", "2031-01-15T10:00:00-05:00", "Conforma 31-01",
         "2031-01-15T10:00:00-05:00", "2031-02-05T10:00:00-05:00", 504),
    )
    for name, end, expected_name, expected_start, expected_end, hours in cases:
        result = sprint_calendar_result(name, end)
        assert result.returncode == 0, result.stderr
        planned = json.loads(result.stdout)
        assert planned["name"] == expected_name
        assert planned["startDate"] == expected_start
        assert planned["endDate"] == expected_end
        start = datetime.fromisoformat(planned["startDate"])
        finish = datetime.fromisoformat(planned["endDate"])
        assert start.weekday() == finish.weekday() == 2
        assert start.hour == finish.hour == 10
        assert finish.date() - start.date() == timedelta(weeks=3)
        assert finish.astimezone(timezone.utc) - start.astimezone(timezone.utc) == timedelta(hours=hours)
        assert planned["boundaryGapHours"] == (15 if end.endswith("Z") else 0)


def test_future_sprint_calendar_rejects_ambiguous_inputs():
    for name, end in (
        ("Other 30-02", "2030-02-13T00:00:00Z"),
        ("Conforma 30-00", "2030-02-13T00:00:00Z"),
        ("Conforma 30-02", "2030-02-13T00:00:00"),
        ("Conforma 30-02", "2030-02-14T00:00:00Z"),
        ("Conforma 28-02", "2030-02-13T00:00:00Z"),
    ):
        result = sprint_calendar_result(name, end)
        assert result.returncode != 0
        assert not result.stdout


def test_konflux_story_payload_uses_named_fields_and_runtime_sprint_id():
    instructions = (SKILLS / "ensure-konflux-update-stories" / "SKILL.md").read_text(encoding="utf-8")
    examples = [
        json.loads(example)
        for example in re.findall(r"```json\n(.*?)\n```", instructions, re.DOTALL)
    ]
    create = next(example for example in examples if "issueType" in example)
    assert create["projectKey"] == "EC"
    assert create["issueType"] == "Story"
    assert create["priority"] == "Normal"
    assert create["fields"] == [{"name": "Story Points", "value": 3}]
    assert create["sprint"] == {"id": "<target sprint ID>"}
    assert create["contentFormat"] == "markdown"
    description = re.search(r"```markdown\n(.*?)\n```", instructions, re.DOTALL)
    assert description and create["description"] == description.group(1)
    for sprint_name, sprint_start_date in (
        ("Conforma 30-01", "Jan 2, 2030"),
        ("Conforma 30-02", "Jan 23, 2030"),
    ):
        rendered = create["description"].format(
            sprint_name=sprint_name,
            sprint_start_date=sprint_start_date,
        )
        assert rendered.endswith(
            "This Jira tracks preparing and shipping a Conforma update to RH Konflux, "
            f"scheduled for the {sprint_name} sprint starting {sprint_start_date}."
        )
        assert "{sprint_name}" not in rendered
        assert "{sprint_start_date}" not in rendered
        without_start_date = create["description"].replace(
            " starting {sprint_start_date}", ""
        ).format(sprint_name=sprint_name)
        assert without_start_date.endswith(
            "This Jira tracks preparing and shipping a Conforma update to RH Konflux, "
            f"scheduled for the {sprint_name} sprint."
        )
    assert "planned `startDate`" in instructions
    assert "omit the entire ` starting {sprint_start_date}` clause" in instructions
    assert "refreshed sprint's actual name and `startDate`" in instructions
    assert "release workflow guide" in create["description"]
    assert not re.search(r"customfield_\d+", instructions)
    assert "assignToSprint" not in create
    assert "requiredFieldsOnly: false" in instructions
    assert "storyPointsFieldId" in instructions


def test_konflux_story_reconciles_created_keys_before_replanning():
    instructions = (SKILLS / "ensure-konflux-update-stories" / "SKILL.md").read_text(encoding="utf-8")
    planning = instructions.split("## Step 4:", 1)[1].split("## Step 5:", 1)[0]
    verification = instructions.split("Verify each changed issue", 1)[1].split("## Step 6:", 1)[0]

    assert "known returned issue key" in planning
    assert "pending keys reported by a previous run" in planning
    assert "**No exact-title issue and no known created issue:**" in planning
    assert "Do not plan another **CREATE** for that sprint" in planning
    assert "other unblocked sprints may continue" in planning
    for section in (planning, verification):
        assert "`getJiraIssue`" in section
        assert "PENDING VERIFICATION" in section
    assert "retain its returned issue key together with the target sprint ID" in verification
    assert "Include pending issue keys and sprint IDs in the report" in verification
    assert verification.index("reconcile with `getJiraIssue`") < verification.index("Finally refresh candidates")
    assert "Confirm no further CREATE/UPDATE only for fully verified sprints" in verification
