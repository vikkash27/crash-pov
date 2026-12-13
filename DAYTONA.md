# Optional Daytona evaluation

Run the YOLOE CPU baseline on the [four independent public photos](https://github.com/vikkash27/crash-pov/tree/17aedee41df26efcf715533128003f316a6a7b9b/holdout) in a fresh Linux sandbox. The check is separate from the app. It accepts no case inputs and makes no calls to business, mapping or contact services.

## Preview offline

From the repository root, use Python 3.10 or later. Neither command requires the Daytona SDK or credentials.

```sh
python3 daytona_check.py
python3 -m unittest -v test_daytona_check
```

The preview prints the exact public revision, file list, resource limits and `sandboxes_created: 0`. The tests simulate SDK responses, including timeouts and failed deletion. These checks do not establish a live Daytona result.

## Optional live execution

**A live run can incur charges.** Install the [Daytona v2 Python SDK](https://www.daytona.com/docs/python-sdk) in a separate local environment. Supply `DAYTONA_API_KEY` privately through the local process environment. Keep it out of command arguments, this repository and the sandbox.

```sh
python3 -m venv .cache/daytona-venv
.cache/daytona-venv/bin/python -m pip install 'daytona>=2,<3'
.cache/daytona-venv/bin/python daytona_check.py --live
```

The client requests one nonpersistent Linux sandbox with one CPU core, 3 GiB RAM and 10 GiB disk. It waits up to 45 seconds for startup. The [execution deadline](https://www.daytona.com/docs/python-sdk/sandbox) is 180 seconds, including package and model downloads. The client waits up to 190 seconds for the process and requests deletion in a `finally` block, allowing 25 seconds for confirmation. A [server lifetime policy](https://www.daytona.com/docs/lifecycle) also requests deletion after 240 seconds of runtime if the client disconnects. These are time and resource limits. Actual charges depend on the project and plan.

The sandbox must provide Python 3 and pip, and allow public downloads from GitHub, PyPI and Hugging Face, including their content hosts. No local files, environment variables, secret attachments or volumes are supplied. The sandbox fetches eleven files at [revision 17aedee](https://github.com/vikkash27/crash-pov/commit/17aedee41df26efcf715533128003f316a6a7b9b). It checks their combined digest before running code. The pinned setup checks both model downloads, about 303 MB combined, then computes prompt vectors. Package versions follow that revision's requirements ranges, so the software environment can vary. See the [model provenance and licence](https://github.com/vikkash27/crash-pov/blob/17aedee41df26efcf715533128003f316a6a7b9b/DETECTOR.md).

## Read the result

A successful live command returns JSON with four frames, matched boxes (`true_positive`), extra boxes (`false_positive`), missed labels, inference seconds and wall seconds through confirmed deletion. The evaluator reads labels after inference and matches each of the five labelled cameras at most once at IoU ≥ 0.50. Inference time includes frame verification and decoding. This small set cannot establish field accuracy or prove a camera recorded an incident.

A nonzero exit means the check is incomplete. The runner suppresses raw provider logs. Check the Daytona project for any remaining sandbox before retrying, especially if startup or deletion timed out. A successful run requires confirmed deletion.
