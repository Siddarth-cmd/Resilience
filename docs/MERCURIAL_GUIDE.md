# Mercurial migration

Run scripts/prepare-mercurial.sh from ordinary Windows PowerShell using the command below. It checks the Ubuntu package candidate, uses interactive sudo if required, tests isolated local propagation and prepares the application on the native filesystem. Each run logs to docs/evidence/migration/phase-03/host-*.txt. Existing destinations require inspection. The private scratch directory and any failed staging directory remain available for diagnosis.

```powershell
Set-Location 'C:\Users\LENOVO\OneDrive\Documents\Desktop\Resilience'
wsl.exe -d Ubuntu-24.04 -u lenovo -- bash ./scripts/prepare-mercurial.sh
if ($LASTEXITCODE -ne 0) { throw "Phase 3 preparation failed ($LASTEXITCODE)" }
```

Review hg status, the source contents, ignore rules and historical documents before adding files. The reviewed baseline derives from legacy Git 69a5576 plus the preserved working-tree delta. The history client and server move to backend/history; the existing writer test follows that path. The Windows archive retains build definitions and Kubernetes manifests. No changeset is authorized by running the preparation script.

Before the initial changeset, run backend and frontend regression checks in the native checkout with application Python 3.14 and Node 24. Use python3.14 -m venv .venv, install the backend/requirements-test.lock with the venv pip, run pip check, python -m pytest -q tests/backend and ruff check backend tests/backend with the venv active. In frontend run npm ci, npm test, npm run lint, npm run typecheck and npm run build. Capture exit codes and resolve failures before acceptance.

After author confirmation, configure [ui] username in the checkout's .hg/hgrc. Obtain explicit approval on the reviewed inventory before hg add and hg commit. Record hg log -r . --template '{node}' and hg identify. Create the future private source remote using hg clone -U from the approved checkout into /home/lenovo/repos/resilience under umask 077. Grant narrowly scoped read access when the Buildbot account is selected. Verify outgoing/incoming state and pull/update in a separate reader checkout. Keep the Windows baseline as the historical reference.
