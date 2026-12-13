"""Preview a pinned public evaluation. Only --live requests a Daytona v0 sandbox."""

import argparse
import json
import os
import shlex
import sys
from time import monotonic
from types import SimpleNamespace

if __package__:
    from . import daytona_check as check
else:
    import daytona_check as check

ENDPOINT = "https://app.daytona.io/api"
MINUTES = (check.LIFETIME + 59) // 60
START_TIMEOUT = 45
DELETE_TIMEOUT = 25


def _live():
    # SDK 2.12 defaults to this v0 host. Refuse non-cloud overrides before
    # resolving the credential. DaytonaConfig(api_url=...) is not a 2.x option.
    override = os.environ.get("DAYTONA_V0_API_URL", "").strip().rstrip("/")
    if override and override != ENDPOINT:
        raise ValueError("Unexpected v0 endpoint")

    from daytona import Daytona, DaytonaConfig
    from daytona.v0 import CreateSandboxFromSnapshotParams, DaytonaTimeoutError

    params = CreateSandboxFromSnapshotParams(
        language="python", public=False, ephemeral=True,
        auto_stop_interval=MINUTES, ttl_minutes=MINUTES,
    )
    # v0 process.exec takes a shell command rather than an argv vector.
    command = shlex.join([
        "python3", "-I", "-c", check.SCRIPT, check.BASE_URL,
        json.dumps(check.FILES), check.DIGEST,
    ])
    started = monotonic()
    with Daytona(DaytonaConfig(**check._client_args())) as root:
        client = root.v0
        sandbox = None
        try:
            try:
                sandbox = client.create(params, timeout=START_TIMEOUT)
            except DaytonaTimeoutError as exc:
                # Startup can time out after allocation. Only recover the ID
                # attached by this create call, never search existing sandboxes.
                if exc.sandbox_id:
                    sandbox = client.get(exc.sandbox_id, request_timeout=10)
                raise
            if sandbox.state != "started":
                raise RuntimeError("Sandbox unavailable")
            result = sandbox.process.exec(command, timeout=check.EXECUTION)
            metrics = check._metrics(SimpleNamespace(exit_code=result.exit_code, stdout=result.result))
        finally:
            if sandbox is not None:
                sandbox.delete(timeout=DELETE_TIMEOUT, wait=True)
    return {**metrics, "wall_seconds": round(monotonic() - started, 2), "deleted": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--live", action="store_true", help="Create one potentially billable v0 sandbox")
    args = parser.parse_args(argv)
    info = {
        "mode": "live" if args.live else "dry-run",
        "api": "v0", "endpoint": ENDPOINT, "revision": check.REVISION,
        "dataset": "holdout", "model": "yolo",
    }
    if not args.live:
        info.update(
            files=check.FILES, resources="provider default Python snapshot",
            ephemeral=True, auto_stop_minutes=MINUTES, ttl_minutes=MINUTES,
            execution_seconds=check.EXECUTION, sandboxes_created=0,
        )
    else:
        try:
            info.update(_live())
        except (Exception, KeyboardInterrupt) as exc:
            # SDK exceptions and remote logs can contain secrets or signed URLs.
            print(
                f"Daytona v0 check incomplete ({type(exc).__name__}). "
                "Check SDK setup and verify sandbox removal in Daytona before retrying.",
                file=sys.stderr,
            )
            return 1
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
