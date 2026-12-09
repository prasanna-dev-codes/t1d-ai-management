# Demo troubleshooting

Use the [timed demonstration](../final-delivery/demonstration.md) and stage its existing verified evidence locally. Use a disposable approved synthetic workspace.

| Symptom | Likely cause and check | Safe recovery | Verified fallback |
|---|---|---|---|
| Classifier unavailable | Approved bundle missing or digest mismatch. Check candidate.json pin and required assets. | Restore exact authorized assets through custodian. | Manual food selection in Milestone D. |
| Page absent or API request fails | Wrong flags/origin. Check API and UI gate, public API URL, browser network status and readiness. | Correct approved local configuration, rebuild UI if build-time values changed. | Archived workflow evidence. |
| Docker does not start | Linux engine stopped. Run docker info and docker compose ps. | Start approved engine or use another authorized demo machine. | Prerecorded evidence tables and synthetic CSV. |
| API readiness fails after startup | Migration or connection error. Check alembic current and scoped service logs. | Apply documented upgrade on fresh disposable DB. | Archived import and receipt evidence. |
| Memory graph unavailable | Neo4j offline or endpoint mismatch. Check container logs and configured Bolt endpoint. | Restore disposable graph and re-seed approved data. | Existing synthetic retrieval report. |
| 401 or 403 | Wrong synthetic principal, study or consent. Confirm role, scope and current consent. | Obtain correct test fixture session and grants. | Existing scoped denial and successful workflow evidence. |
| Inference times out | Worker budget or unavailable asset. Check sanitized worker logs. | Confirm food manually. | Measured meal and nutrient workflow. |
| Empty timeline | Wrong study, missing fixture or uncommitted preview. Check receipt and study. | Preview and commit synthetic CSV, verify receipt. | CSV and verified import report. |
| Forecast withheld | History too short, incompatible cadence or overflow. Check release reason. | Use prepared supported synthetic history. | Frozen synthetic replay and low-run results. |
| Evidence expired | Snapshot retention elapsed. Check expiry timestamp and UTC clock. | Capture fresh authorized evidence. | Archived report labeled historical. |
| Frontend build fails | Node or lock mismatch. Check node --version and npm ci output. | Use Node 24 and exact lock, rerun npm run build. | Offline report and manuscript figures. |
| Network unavailable | Local services or remote files unreachable. Check loopback health and staged files. | Switch to local recovery materials. | Verified handoff aggregates. |
| Windows browser/service fails | Missing Docker, symlink privilege or test-server authorization. | Follow approved [Windows checklist](../final-delivery/windows.md). | Exact Linux service and Windows offline qualification results. |
