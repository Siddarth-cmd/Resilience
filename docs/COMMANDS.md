# Resilience commands

## Phase 7 · Kubernetes deployment

Phase 7 is BLOCKED on local image import. Docker Desktop Kubernetes v1.36.1 is Ready. All lab objects passed server-side dry run and were applied in resilience. PVC Bound, 128 MiB. Reader RBAC verified: namespace pods list yes, delete no, other namespace list no. Two backend pods, one history and one frontend cannot start: ErrImageNeverPull. Codex Docker pipe denied. See KUBERNETES_GUIDE.md and evidence/phase-07. Phase 8 is NOT STARTED.

## Phase 6 closure · 5 December 2026

VERIFIED and COMPLETE. The host runner reported runtime isolation and UID checks, eight HTTP 200s, ten-page navigation, and successful readback of the isolated SQLite row after backend restart and UI reconnection. Host-reported exit code 0. See docs/evidence/phase-06/container-smoke.txt.

## Phase 2 · Codex commands and fresh setup

Codex inspected the project with Get-Location, Get-ChildItem -Force, rg --files and Git status/root probes. After identifying the ancestor repository, it ran git init -b main in the project, created the directory structure, and invoked the Python and npm installers. Use the root README for repeat setup.

```powershell
git rev-parse --show-toplevel
git status --short --branch
git ls-files
git check-ignore .env frontend/node_modules/example .venv/example
```

The earlier manual host checks were performed by the user in Windows PowerShell. Git hash-object and work-tree detection, docker run --rm hello-world, Linux engine connectivity, WSL distro state and Jenkins port ownership are user-reported evidence. The earlier Phase 1 command log below records the sandbox context.

## Phase 1 commands executed

- Workspace · `Get-Item -Force -LiteralPath $project`, `Get-ChildItem -Force -LiteralPath $project`, `Test-Path -LiteralPath (Join-Path $project '.git')`.
- Windows and resources · `Get-CimInstance` against `Win32_OperatingSystem`, `Win32_ComputerSystem`, `Win32_Processor` and `Win32_LogicalDisk`, then Windows registry, .NET runtime and Python `GlobalMemoryStatusEx` / `shutil.disk_usage` fallbacks. `IsProcessorFeaturePresent` was queried for SLAT and firmware virtualization.
- Tool discovery · `Get-Command` for Git, Python, its launcher, pip, Node, npm, Docker/Compose, Java, Jenkins, kubectl, Minikube, Trivy, WSL and WinGet.
- Development checks · `git --version`, `git -C $project rev-parse --show-toplevel`, `'resilience-phase1' | git -C $project hash-object --stdin`, `python --version`, `py -0p`, `pip --version`, `python -m pip --version`, `python -m venv .\work\phase1-venv`, venv Python imports and pip version, `node --version`, `node -e` runtime smoke check, `npm --version`, and `npm.cmd --version`.
- Scratch npm checks · `npm.cmd --offline --prefix .\work pkg get name` initially had no manifest. On a generated dependency-free scratch manifest, `npm.cmd --offline --cache <scratch-cache> --prefix <scratch-dir> run smoke` and `npm.cmd --offline --cache <scratch-cache> --prefix <scratch-dir> install --package-lock-only --ignore-scripts --no-audit --no-fund` passed.
- Runtime checks · `docker --version`, `docker compose version`, `docker context show`, `docker version`, `docker info`, `docker ps` (formatted), `docker desktop status`, `wsl --version`, `wsl --status`, `wsl --list --verbose`, `java -version`, `kubectl version --client --output=yaml`, `minikube version`, `trivy --version`, `winget --version`, `Get-Service`, `Get-Process`, `sc.exe query Jenkins` and `sc.exe query com.docker.service`.
- Ports · `Get-NetTCPConnection -State Listen`, .NET `GetActiveTcpListeners()`, `netstat -ano -p tcp`, `netsh interface ipv4 show excludedportrange protocol=tcp` and the IPv6 equivalent.

## Required host checks before Phase 2

Run in ordinary Windows PowerShell. Git should produce a 40-character hash with exit code 0. The repository probe should identify a repository root or say `not a git repository` for an uninitialized folder. A permission-denied error still needs investigation.

```powershell
$project = 'C:\Users\LENOVO\OneDrive\Documents\Desktop\Resilience'
Set-Location -LiteralPath $project
git --version
'resilience-phase1' | git hash-object --stdin
"Git hash exit code = $LASTEXITCODE"
git rev-parse --show-toplevel
```

```powershell
$ports = 2375,2376,3000,3001,4173,5000,5173,5174,6443,8000,8001,8080,8081,8443,9090,9091,10250,10255,50000
$listeners = Get-NetTCPConnection -State Listen -ErrorAction Stop |
  Where-Object LocalPort -in $ports
if ($listeners) {
  $listeners | Sort-Object LocalPort | Select-Object LocalAddress, LocalPort, OwningProcess,
    @{Name='Process'; Expression={(Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName}}
} else {
  'No listeners matched the candidate TCP ports.'
}
netsh interface ipv4 show excludedportrange protocol=tcp
netsh interface ipv6 show excludedportrange protocol=tcp
```

Resolve collisions by selecting free lab ports and recording the owner and alternate. Leave existing services running.

## Conditional development tool recovery

Use WinGet only if a tool is actually missing in the ordinary terminal. Begin with `winget --version`. If App Installer is present but unregistered, Microsoft documents the following repair command. Then open a new terminal. [WinGet installation and registration](https://learn.microsoft.com/en-us/windows/package-manager/winget/#install-winget)

```powershell
Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe
```

```powershell
winget install --exact --id Git.Git --source winget
winget install --exact --id Python.Python.3.14 --source winget
winget install --exact --id OpenJS.NodeJS.LTS --source winget
```

## Phase 6 · Verify existing Docker and WSL

Open Docker Desktop from Start or run the first command. The success condition is a Linux server response from `docker info`. An ordinary user distro is optional for Docker Desktop's WSL backend. [Docker Desktop CLI](https://docs.docker.com/desktop/features/desktop-cli/) · [Docker Desktop and WSL 2](https://docs.docker.com/desktop/features/wsl/)

```powershell
docker desktop start --timeout 120
wsl --status
wsl --list --verbose
docker context show
docker version
docker info --format '{{.OSType}}'
docker compose version
```

If Windows explicitly reports that WSL is missing, use `wsl --install --no-distribution` from an authorized elevated PowerShell and restart if prompted. If it explicitly reports an outdated WSL, use `wsl --update`. If virtualization is shown disabled in Task Manager, verify the firmware setup with the machine owner. If Docker Desktop is actually missing, use `winget install --exact --id Docker.DockerDesktop --source winget`. [Microsoft WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands) · [Docker Windows installation](https://docs.docker.com/desktop/setup/install/windows-install/)

## Deferred installation commands

Run in their approved phase after the engine and the necessary RAM headroom are verified. The Jenkins floating LTS tag is for a version probe. Pin the selected release and digest when configuring the controller.

```powershell
# Phase 7 · Install and verify Minikube, then open a new terminal if PATH needs refreshing
winget install --exact --id Kubernetes.minikube --source winget
minikube version
kubectl version --client

# Phase 8 · Verify the official Jenkins LTS image
docker run --rm jenkins/jenkins:lts-jdk21 --version

# Phase 9 · Verify the official Trivy image
docker run --rm ghcr.io/aquasecurity/trivy:0.72.0 --version
```

Use the official [Minikube installation page](https://minikube.sigs.k8s.io/docs/start/) for a direct Windows installer if WinGet is unavailable. For an optional native Trivy installation, download the Windows x64 archive and its checksum from the [official release](https://github.com/aquasecurity/trivy/releases/tag/v0.72.0), verify with `Get-FileHash -Algorithm SHA256`, extract with `Expand-Archive`, and run `trivy.exe --version` from the extraction directory. Phase 11 will provision monitoring using the official `prom/prometheus` and `grafana/grafana` images as part of the lab configuration. [Jenkins container reference](https://github.com/jenkinsci/docker) · [Trivy container tags](https://github.com/aquasecurity/trivy/discussions/10824) · [Prometheus](https://prometheus.io/docs/prometheus/latest/installation/) · [Grafana](https://grafana.com/docs/grafana/latest/setup-grafana/installation/docker/)


Phase 2 verification also ran python -m pip freeze, pip check, Python imports, a no-index lock recheck, npm ci, Node ESM imports and npm ls --depth=0. Use the interpreter in .venv for each Python command.

## Phase 3 · Backend development

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python -m pip check
.\.venv\Scripts\python -m compileall -q backend/app tests/backend scripts/check_backend.py
.\.venv\Scripts\python -m pytest -q tests/backend
.\.venv\Scripts\python -m scripts.check_backend
.\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Use the smoke command with integrations unset and port 8000 available. It starts and stops its own listener. Stop the foreground server with Ctrl+C.

## Phase 4 · Frontend workspace

From the Resilience root, use two PowerShell terminals. Stop each foreground process with Ctrl+C.

Backend terminal:

```powershell
.\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Frontend terminal:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open http://127.0.0.1:5173. Verify the development proxy using `Invoke-RestMethod http://127.0.0.1:5173/api/health`.

With both listeners stopped, run these from frontend for Phase 4 QA. The smoke runner starts and stops its own servers.

```powershell
npm.cmd run typecheck
npm.cmd run build | Tee-Object ../docs/evidence/phase-04/build.txt
npm.cmd ls --depth=0
node node_modules/playwright-core/cli.js install webkit
node phase4-smoke.mjs
```

Phase 5 commands and report destinations are in [Test strategy](TEST_STRATEGY.md).

Phase 6 startup, resource and security inspection, recovery verification and shutdown: [Docker guide](DOCKER_GUIDE.md).



## Alternative stack migration batch 1

Baseline preservation verified. Phase 2 blocked pending host Ubuntu WSL2 inventory and guest checks. See [environment assessment and commands](ALTERNATIVE_ENVIRONMENT.md) and [baseline record](LEGACY_BASELINE.md).

## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.
