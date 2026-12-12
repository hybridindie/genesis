# Skill Evals

Four tiers, deliberately different in cost and in when they run.

## Deterministic — every push

No model calls. `tests/test_evals.py` validates the golden artifacts in
`tests/evals/` against `.agents/scripts/validate_artifact.py` and checks the
invariants the rubrics describe:

- every story row cites an AC declared in the epic, and every AC is realised by
  a story;
- waves never own the same file;
- a story says what it owns and what it does not.

It also pins the validators themselves (`tests/test_validate_artifact.py`), so a
parser change is a deliberate decision. This runs in the `unit` job on every
push because it is fast, hermetic, and catches contract drift early.

## Behavioural — only when a skill body changes

These need a model, so they are never scheduled. They run when the detector says
a skill changed:

```bash
python3 scripts/changed-skills.py --base origin/main
# story-decomposer: 1 behavioural case(s)
#   - tests/evals/behaviour/story-decomposer/thin-epic.md
```

A "skill change" is a body under `.agents/skills/<name>.md`, a
`templates/_shared/**/skills/<name>/SKILL.md`, or that skill's `scripts/`.
Generated wrappers (`.claude/`, `.opencode/`) and docs do not count.

For each reported skill, run its cases in a subagent or a fresh session: feed
the case's **Input** to the skill, then check the produced artifact against the
case's **Expected properties**. Record the outcome in the PR that changed the
skill, with the model and the case name. There is no pass/fail threshold to
game — a case either produced the properties or did not.

CI prints the same report on PRs (the `skill-evals` job) so a skill change
without a case is visible in review. For behavioural cases it does not call a
model and does not gate the merge; the judgement is yours. Fixture cases are
different: see below.

### Adding a case

```
tests/evals/behaviour/<skill>/<case>.md
```

```markdown
# Case: <what makes this input interesting>

## Input

<the material the skill receives — a transcript, a thin epic, a contradiction>

## Expected properties

- <a property of the output, checkable without reading prose style>
- <what the skill must refuse or escalate instead>
```

Keep cases adversarial: thin input, contradictory input, input that pulls the
skill outside its scope. A case that restates the happy path tests nothing.

**Every skill must have at least one case** — `tests/test_eval_coverage.py`
enumerates the skills from `.agents/skills/` and
`templates/_shared/**/skills/` and fails when one has none, so coverage cannot
regress as skills are added.

## Trigger evals — description quality

`tests/evals/triggers/<skill>.json` holds 8–12 should-trigger queries and 8–12
near-miss should-not-trigger queries. The positives are what a real user types;
the negatives share the vocabulary but need a different skill (drafting an Epic,
decomposing it, dispatching it, shipping it). `tests/test_trigger_evals.py` runs
the deterministic half in the unit job: counts, unique queries, and every
rendered skill has a set.

```bash
python3 scripts/trigger-evals.py validate
python3 scripts/trigger-evals.py run --skill epic-composer --runs 3
python3 scripts/trigger-evals.py run --all --json /tmp/triggers.json
python3 scripts/trigger-evals.py run --skill epic-composer --limit 9 --runs 1  # smoke
```

A positive passes at `>= --threshold` (default 0.5); a negative passes below it.
The runner uses the project's real `.claude/skills` entries and asks `claude -p`
whether the named skill fires; it writes nothing. That measures the description
as the harness actually presents it. This tier measures Claude Code triggering;
the query sets are harness-agnostic, and the deterministic half runs everywhere.
Run it when a `description:` changes — the queries are the adversarial half of
the description, not a substitute for the behavioural and fixture tiers.

## Fixture evals — scored, tracked, gated

`.agents/evals/cases/<case>/` holds full-workspace cases for the epic pipeline
skills: a scaffolded repo (`_fixture/reports-app`), a realistic prompt, and
graders. `claude plugin eval` runs each case several times and scores it 0..1;
`scripts/eval-gate.py` turns that into a regression gate.

A case is one folder in the standard skill-eval layout:

```
.agents/evals/cases/<case>/
├── prompt.md          # settings frontmatter + the user's prompt
├── case.yaml          # schema_version, name, expected_outcome, scaffold script
├── graders/NN-*.md    # one verifiable statement each (regex / tool_used / llm)
├── files/             # optional starting workspace
└── place-files.sh     # optional: copies files/ into the run directory
```

A case with `files/` also ends its prompt with an `Input files: …` line and
makes `place-files.sh` executable; `tests/test_eval_gate.py` enforces both so a
case cannot load with an empty workspace.

Coverage after the current cases:

| Skill | Fixture cases |
|---|---|
| epic-composer | `compose-epic-from-planning-notes`, `sequence-migration-backfill`, `shared-registry-single-owner` |
| epic-interview | `interview-contradictory-epic`, `interview-caps-at-five` |
| epic-acceptance-linter | `lint-vague-acceptance-criteria`, `lint-no-acceptance-criteria` |
| story-decomposer | `decompose-epic-into-stories`, `small-story-stays-single-track` |
| task-decomposer | `break-story-into-track-tasks`, `tasks-for-a-single-track` |
| plan-reviewer | `plan-check-fails-before-review` |
| wave-dispatcher | `plan-first-dispatch-wave`, `dispatch-rejects-out-of-scope-diff` |
| factory | behavioural only (`tests/evals/behaviour/factory/`) — needs a live tracker |
| bootstrap-harness | behavioural only — renders a real project |
| ship-pr | behavioural only — needs a forge and review thread |
| stack skills | behavioural only — a rendered-project rule, not a standalone artifact |

Every case carries a `skill:<name>` tag so `eval-gate.py` selects it from a
diff, a `00-skill-fired` indicator, and graders that prefer a deterministic
check (`regex`, `tool_used`, `file_exists`, `tool_order`) over a judge. A new
case has no baseline until `--update-baseline` writes one from a real run, so it
is reported as `no-baseline` rather than failed.

Run one skill's cases while iterating:

```bash
python3 scripts/eval-gate.py --skill epic-interview --runs 3
```

Run the same case directly, with the human-readable report:

```bash
claude plugin eval .agents --scaffold --trust-plugin --no-publish \
  --allow-tools Bash,Write,Edit --tag skill:epic-interview --runs 3
```

```bash
python3 scripts/eval-gate.py --base origin/main          # cases for changed skills
python3 scripts/eval-gate.py --skill epic-composer --runs 5
python3 scripts/eval-gate.py --all --runs 5 --update-baseline
mlflow ui --backend-store-uri sqlite:///mlflow.db        # compare runs
```

- **Selection.** Each case's `prompt.md` carries a `skill:<name>` tag; a changed
  skill runs its tagged cases. A skill with only behavioural cases is reported.
- **Gate.** A case fails when its score falls more than `--tolerance` (0.15)
  below `.agents/evals/baseline.json`, or when any of its runs errored, baseline
  or not: a run that never started is not a score. A partial result (cost
  ceiling, auth) is never gated on. A case with no baseline is otherwise
  reported; `--strict` fails it.
- **Plugin.** `.agents/.claude-plugin/plugin.json` is what makes
  `claude plugin eval .agents` load the skills. Without it the cases run
  against bare Claude and measure nothing about the skills. With it, every
  case also runs a no-skills arm, so the report shows the skill's lift
  (`w/out`, `delta`) and how often it fired (`fired`).
- **Sandbox.** The runner refuses to grant Bash without a sandbox backend. On
  Linux install `bubblewrap` and `socat` first; otherwise every run errors. On
  macOS a pyenv or asdf `python3` shim can be blocked, so the case cannot run
  `plan.py`; point the run at a sandbox-allowed interpreter, or use the Linux CI
  runner for the scored gate.
- **Baseline.** Only `--update-baseline` writes it, from a real run. Change it
  in the same PR as the skill change that justifies it, so review sees both.
- **Tracking.** With `mlflow` installed every invocation is one MLflow run in the
  `genesis-skill-evals` experiment: git sha, models, per-case score and delta,
  cost, duration, the gate verdict, and the raw `aggregate-result.json`.
- **CI.** The `skill-evals` job runs the gate on PRs when the repository has an
  `ANTHROPIC_API_KEY` secret, capped at $10 a run, and uploads the record.

### Grader rules

- **A fact a script can settle is not judged.** File counts, "exactly one
  agent-plan block", "`plan.py validate` printed PASS", "no branch was created"
  are `regex`, `file_exists` or `tool_used` graders: free, and the same answer
  every time. `tests/test_eval_gate.py` fails when one of those phrases sits in
  an `llm` grader.
- **Point the judge at the evidence.** An `llm` grader on `focus: trace` sees
  only the first and last 12 messages of a 40-turn run, which is rarely where
  the file was written. Judge the output file (`focus: { source: file, path:
  epic.md }`) or the final answer (`last_message`). Graders that span several
  output files stay on the trace; treat them as the weakest signal.
- **Check the skill fired.** Every case has a `00-skill-fired` `tool_used: Skill`
  grader with `arm: with-only`: an indicator, not scored, that separates "the
  skill got worse" from "the skill never triggered".
- `tests/test_eval_gate.py` lints every grader's frontmatter against the
  documented schema, so a typo fails on push rather than after a paid run.
