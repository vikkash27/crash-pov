# Working on Sightline

When the user types `/graphify`, use the installed graphify skill or its instructions
at `~/.Codex/skills/graphify/SKILL.md` before doing anything else.

## Start each session

1. Read the [pinned agent board](https://github.com/vikkash27/crash-pov/issues/1)
   and [team brief](TEAM_BRIEF.md). Open your work issue and its dependencies.
   Read recent comments. The latest handoff supersedes the opening owner.
2. Check `git status --short` and the current revision. Preserve other contributors'
   edits. Agree shared API or file changes with the
   [integration owner](https://github.com/vikkash27/crash-pov/issues/2) first.
3. To claim available work, comment with the UTC timestamp, role, task and files
   you will change. Replace `status:available` with `status:active`. Refresh the
   issue before editing. If another role claimed it first, coordinate on the issue.

## Work in three tracks

| Track | Issues | Exclusive scope |
| --- | --- | --- |
| [UI](https://github.com/vikkash27/crash-pov/issues?q=is%3Aissue%20label%3Aagent-task%20is%3Aopen%20label%3Atrack%3Aui) | #9 | `static/`, browser tests, review interactions and print presentation. |
| [Data](https://github.com/vikkash27/crash-pov/issues?q=is%3Aissue%20label%3Aagent-task%20is%3Aopen%20label%3Atrack%3Adata) | #5–8 | Imagery, Commons, address and business provider modules, their tests and source documentation. |
| [Infra & model evaluation](https://github.com/vikkash27/crash-pov/issues?q=is%3Aissue%20label%3Aagent-task%20is%3Aopen%20label%3Atrack%3Ainfra) | #2–4, #10–11 | Service, shared API, report generation, detector setup, inference, independent evaluation and release. |

Each follow-up issue gets one `track:ui`, `track:data` or `track:infra` label.
Take over an initial implementation by reading its handoff and recording your
role, scope and starting revision. For new work after review, open a linked task.
Do not edit another track's files. For a cross-track change, agree the payload
and acceptance test in #2 first, then link a separate issue for each track.
Data supplies source fields and test fixtures. Infra publishes the API contract
and runs integration checks. UI checks the contract against the browser flow
and reports missing fields to the owning track. Keep one editor per file.

## Keep the board current

Use one `agent-task` issue per independently verifiable change. Include the scope,
dependencies and acceptance checks. Keep exactly one status label on each task.

| Label | What to do |
| --- | --- |
| `status:available` | Pick up unclaimed work with no outstanding dependency. |
| `status:active` | Record material changes to scope, interfaces or ownership. |
| `status:blocked` | Explain what is missing, who can help and the condition for resuming. |
| `status:review` | Hand over the change and its test evidence for integration. |
| `status:done` | Integration verified the acceptance checks on the linked revision and closed the issue. |

Refresh the issue and its dependencies before handing off. Post an update in
this format and change the status label. If integration is collecting changes
in one commit, say so and let the integration owner add the link before closure.

```text
UTC | role | status | files changed
Change and impact on other roles
Test command, passed/total, failures and limitations
Commit or PR link, or pending integration
Next action and owner
```

Only the integration owner closes completed work, with the tested commit link
and verification results on the issue. Keep the board itself open. If GitHub
access fails, pass the update to integration and flag that it remains unpublished.

## Public evidence

Keep secrets, case inputs, precise locations, private media and personal details
out of issues, commits and test logs. Preserve source attribution. Use substitute
cases for rehearsals and keep the official unseen case sealed until the authorised
run. Distinguish model proposals from manual additions. Include only confirmed
premises in the report. A photograph alone cannot establish that footage exists.
