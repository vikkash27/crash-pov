# Private batch coverage check

Use this command to measure the available imagery, address suggestions and camera proposals for up to five authorised cases. It runs locally and independently of the browser session. It does not make review decisions, issue a case report or establish that footage exists.

## Prepare and validate

Follow the [local setup](README.md) for Sightline. Keep the input CSV outside the checkout, use a generic filename and leave the unseen case out of rehearsals. Use substitute cases for development. Keep official and practice runs separate.

Create a UTF-8 CSV of up to 64 KiB. Use the header `lat,lng` or `case_id,lat,lng`. Add one to five rows of decimal latitude and longitude. Avoid duplicate rows because each row starts a separate search. Optional aliases must be unique ignoring case, with 1–32 letters, digits, underscores or hyphens. Empty aliases are allowed. The harness discards aliases and uses input order.

Run this from the project root with the actual path to the private file.

```sh
python3 batch.py /private/path/cases.csv
```

Validation checks the entire file, including coordinate ranges. It cannot verify that a point is in the United States or that both columns are in the intended order. This command starts no model or provider, and writes no reports.

## Search when authorised

```sh
python3 batch.py /private/path/cases.csv --live --views 10 --timeout 120
```

**Live mode sends each point to the engine's public imagery and address providers.** It leaves contact lookup disabled. To include potentially billable Google Places searches, add `--places` explicitly to a live command. The engine handles credentials through its regular setup. Do not put keys in the CSV or on the command line. This runner never calls property verification.

| Option | Effect |
|---|---|
| `--model owl` | Default local OWLv2 model. Other supported choices are `detail`, `yolo` and `crosscheck`, each requiring its usual local weights. |
| `--views 10` | Limits KartaView to 2–16 views per case. The engine can add up to four Commons views. |
| `--timeout 120` | Per-case wall-clock budget in seconds, from 1 to 600. Includes startup and provider cleanup. |

One worker reuses one engine, processing rows in order. Finished provider threads drain before the next case. If the worker times out or fails, the harness retains the latest available counts and stops the worker before starting another case. Termination can take a few additional seconds. Already dispatched provider requests may still count towards usage. Stop with Ctrl+C to preserve results from completed rows.

## Read the results

Each live run creates a new Git-ignored `reports/batch-<random>/` directory. Match `case-01.json` through `case-05.json` to the nonblank input rows in order. `summary.json` contains totals, median and total elapsed time, partial and timed-out case counts, and the number of cases missing from a five-row batch. The terminal prints the directory name and progress. Neither the reports nor progress include coordinates, aliases, URLs, contacts, images, provider messages, detector boxes or credentials.

- `elapsed_s` includes worker setup when needed. Stage times in `timings_s` measure seconds since the engine started that case. Stages can overlap. Missing milestones were unobserved.
- `views` counts returned frames. `analysed` counts successful model passes. `proposals` counts automatic boxes before human review. Multiple boxes may correspond to one premises. Zero proposals cannot rule out a camera.
- `address_candidates` counts suggestions. A reviewer must verify a mailable address against the visible building. `complete_contacts` counts rows meeting the provider's field checks. A zero with `places_requested` false means the search was disabled.
- `PARTIAL` indicates a timeout, worker failure, unavailable model, reported stage failure, incomplete analysis or missing coverage. Inspect the flags. A provider may return an empty set without a diagnostic. A timeout before the first snapshot leaves zero counts with the timeout flag.

Exit codes are 0 for valid input or a completed run without partial cases, 1 for any partial case or operational failure, 2 for invalid arguments or input, and 130 for interruption. Fewer than five supplied rows are recorded separately.

Use the interactive review workflow for verified premises, rejected proposals and manual additions. Keep the coverage measurements separate from reviewed evidence.

## Check without live calls

```sh
python3 -B -m unittest -v test_batch
```

Tests use temporary reports, isolated fake workers and the real engine with mock data sources and inference. They require no credentials, sample coordinates, network access or local model weights.
