# Resilience · Phase 1 environment compatibility report

## Phase 6 closure · 5 December 2026

VERIFIED and COMPLETE. The host runner reported runtime isolation and UID checks, eight HTTP 200s, ten-page navigation, and successful readback of the isolated SQLite row after backend restart and UI reconnection. Host-reported exit code 0. See docs/evidence/phase-06/container-smoke.txt.

## Current host verification · user-supplied Windows PowerShell evidence

Phase 1 core development prerequisites are VERIFIED. This update supersedes the original sandbox readiness decision below. Git 2.53.0.windows.2 hashed the input to 62243533bd7e483a9e0d08fc3a00dee973f3f217 with exit 0; work-tree detection returned true. Docker Desktop 4.89.0, client/server 29.7.2 and Compose 5.5.0 were reported. Linux engine, Docker Hub pull and hello-world execution passed. WSL defaults to version 2 and docker-desktop was running. Java PID 8920 occupies 8080. Host port 8081 had no listener. Proposed frontend/API/Jenkins/Grafana/Prometheus ports are 5173/8000/8081/3000/9090. Availability of the other proposed ports remains unverified. Defer updated RAM, virtualization screenshot and reservation checks to infrastructure setup.

**Environment audit and setup · BLOCKED**  
**Observed 4 December 2026, approximately 18:45–18:50 IST**  
VVCE · Computer Science and Engineering · Semester V · DevOps Laboratory (BCSDL506)

## Readiness decision

Python and Node/npm passed isolated functional checks. Git reported its version but returned exit 128 during ordinary operations, including after a scoped project access grant. The host port inventory could not be verified. These are the remaining Phase 1 checks. Docker Engine and WSL 2 runtime need separate confirmation before container work in Phase 6. Minikube, Jenkins and Trivy are later-phase requirements.

The named OneDrive Resilience folder initially contained zero entries, including hidden entries, and had no local `.git` entry. The project-level Git probe could not determine whether an ancestor is a repository. The separate Codex workspace held `work/` and `outputs/`. The PowerShell listing of the project succeeded even though Git could not change into it.

## Host snapshot

- **OS** · Microsoft Windows NT `10.0.26300.9974`, x64. The registry reported `26H2` and `CoreSingleLanguage`. Use `winver` for the marketed Windows name and service channel because the legacy ProductName reported Windows 10 Home Single Language alongside build 26300.
- **CPU** · Intel Core i5-13450HX, 16 logical processors. CIM could not confirm the physical core count. Windows processor feature checks returned false for SLAT and firmware virtualization in this session. Check Task Manager or run WSL locally to establish host virtualization readiness.
- **RAM** · 15.71 GiB total and 3.01 GiB available at sampling time.
- **C: disk** · 474.72 GiB total and 60.30 GiB free.
- **Ports and services** · CIM and the .NET TCP listener API returned access denied. `netstat` produced only a header in the sandbox and both TCP excluded-range queries were unavailable. No candidate port can be certified free and no listener-owner mapping was verified. Container inventory was inaccessible.

## Tools verified for initial development

- **Git 2.53.0.windows.2** · Executable detected. `hash-object` reported a permission failure, and both standard and native Git failed to change into the project. Retry in ordinary Windows PowerShell before initializing the project. A reinstall is unnecessary unless the ordinary terminal cannot locate Git.
- **Python 3.14.6 and pip 26.3** · Direct interpreter and global pip passed. An isolated venv ran Python, imported SSL and SQLite, and reported its bundled pip 26.1.2. The `py -0p` launcher found no registered interpreters in this session. Use `python` or the explicit venv interpreter. Check actual package wheel compatibility when dependencies are selected.
- **Node.js 24.12.0 and npm 11.6.2** · The JS runtime, a scratch npm script and offline generation of a dependency-free lockfile passed. Use `npm.cmd` if execution policy blocks the PowerShell shim. Node satisfies Vite's published minimum. [Vite getting started](https://vite.dev/guide/#scaffolding-your-first-vite-project)

## Container and delivery tools

- **Phase 6 · Docker Desktop 4.89.0.238018, Docker CLI 29.7.2, Compose v5.5.0.** The `desktop-linux` context pointed to a named pipe the CLI could not open. `docker version`, `docker info` and `docker ps` could not reach the server. `docker desktop status` could not retrieve an application status. The optional privileged service name was absent, which is consistent with a per-user install. [Docker Desktop installation modes and requirements](https://docs.docker.com/desktop/setup/install/windows-install/)
- **WSL package 2.7.11.0 and kernel 6.18.33.2-2.** The version command worked. Status and distro enumeration returned `Wsl/E_ACCESSDENIED`, leaving virtualization, distro mode and runtime startup unverified. [WSL verification commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)
- **Phase 7 · kubectl v1.36.1 is present.** The client version check passed. No cluster query was run. Minikube was absent from PATH. Confirm the installed client is within one minor version of the chosen API server or use Minikube's bundled wrapper. [Kubernetes version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- **Phase 8 · Java Temurin 25.0.5+8 is present.** Java starts. Jenkins was absent from PATH, and the Jenkins service query returned access denied. Local Jenkins availability is unconfirmed. Prefer a containerized Jenkins LTS controller with its bundled JDK. Java 25 is supported beginning with Jenkins LTS 2.541.1. [Jenkins Java support](https://www.jenkins.io/doc/book/platform-information/support-policy-java/)
- **Phase 9 · Trivy was absent from PATH.** Prefer the official scanner image for CI. Native installation is optional. [Trivy installation](https://github.com/aquasecurity/trivy/blob/main/docs/getting-started/installation.md)
- **Phases 10–11 · Docker Hub, Prometheus and Grafana.** Registry integration and monitoring are deferred. Runtime status is unconfirmed. Use official Linux images for monitoring. [Prometheus installation](https://prometheus.io/docs/prometheus/latest/installation/) · [Grafana installation](https://grafana.com/docs/grafana/latest/setup-grafana/installation/docker/)
- **WinGet** · The WindowsApps alias resolved but could not execute in the sandbox. Run `winget --version` in ordinary Windows PowerShell before using the conditional commands.

## Resource and port plan

Start with native PowerShell plus Git, Python and Node. Before container work, free memory by closing idle applications, then measure while the Linux engine is running. Docker documents 8 GB of system RAM and WSL 2.1.5 or later. Minikube documents 2 CPUs, 2 GB free RAM and 20 GB free disk. This host clears the observed capacity checks for CPU and disk, but its 3.01 GiB available RAM is too tight to assume the full stack can run concurrently. Aim for approximately 6–8 GiB available before starting the combined lab and reserve at least 30 GiB disk for the lab as a planning allowance. Start with 2 vCPUs and about 3 GiB for a Docker-driver Minikube profile, with two backend replicas if needed. Recheck usage after each service and size for concurrent operation before the final demo. Keep only one local Kubernetes cluster active for this lab. [Docker system requirements](https://docs.docker.com/desktop/setup/install/windows-install/) · [Minikube requirements](https://minikube.sigs.k8s.io/docs/start/)

Candidate local ports are Vite **5173**, API **8000**, Jenkins **8080**, Grafana **3000**, and Prometheus **9090**, with **5174**, **8001**, **8081**, **3001**, and **9091** as potential alternatives. Bind lab interfaces to loopback where practical. Jenkins inbound-agent **50000**, Docker daemon TCP **2375/2376**, and Kubernetes API **6443/8443** are diagnostic checks and require no manual host publication in Phase 1.

[Exact commands](COMMANDS.md) · [Check outcomes](TEST_RESULTS.md) · [Screenshot checklist](EVIDENCE.md)


