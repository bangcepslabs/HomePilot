# TEST-only Executor process verification

## Implementation

`backend/homepilot/services/executor_process.py` is a TEST-only Docker Executor entrypoint using a separate OS process. It exits before reading configuration or opening a listener unless `HOMEPILOT_EXECUTOR_PROCESS_MODE=TEST`. The listener binds to `127.0.0.1` only and is not connected to HomePilot API or production Compose.

The HMAC request key, Executor target allowlist, Docker target/container allowlist, replay SQLite file, Docker CA/client certificates and endpoint are independent settings. Both allowlists must pass before the fixed Docker restart route can be reached. SQLite replay claims reject request ID reuse after process restart. Key file checks validate a regular file and POSIX permissions, then recheck the opened file descriptor.

## Evidence and limits

The Linux integration test uses an isolated fake mTLS Docker HTTPS endpoint and a separate Executor process. It verifies one fixed restart request, rejects an unlisted service and stale target fingerprint without contacting the Docker endpoint, then restarts the Executor with the same replay database and rejects the same request ID. No production Docker daemon is contacted.

Windows does not have the OpenSSL certificate generator, so the mTLS process test is skipped locally. The Linux GitHub Actions result must be checked separately. This implementation does not provide an independent OS sandbox, a production daemon permission boundary, independent human approval proof or production activation. Production Executor and automatic recovery remain disabled.


## Linux CI result

At commit `fea003911407c30947a3cf33d9eeeaa3eb625be6`, the base CI [53146808131](https://github.com/bangcepslabs/HomePilot/actions/runs/53146808131) and Docker integration/security [53146808129](https://github.com/bangcepslabs/HomePilot/actions/runs/53146808129) workflows completed successfully. Backend pytest reported 254 passed and 1 skipped. The process mTLS test ran on Linux and passed. Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy and CycloneDX SBOM steps succeeded. Full Soak was skipped by its manual condition.
