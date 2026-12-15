# Migration batch 1 environment report

Phase 1 VERIFIED. The private archive contains 261 members. Its SHA-256 is 96871533c05f6ac1d93c7484711e2a5f5410d0892aaa2c31b432d980ee78a3e9. The baseline inventory records 110 working-tree differences and 52 files referencing legacy tools. See docs/LEGACY_BASELINE.md and docs/evidence/migration/phase-01. Historical application evidence belongs to the baseline.

Phase 2 BLOCKED on host distribution access. WSL reports 2.7.11.0 and packaged kernel 6.18.33.2-2. Windows reports 16 logical processors, 15.71 GiB RAM, 2.82 GiB available and 51.7 GiB free on C:. These are Windows measurements. WSL status and distribution enumeration returned Wsl/E_ACCESSDENIED. Actual guest kernel, resources, installed package versions and runtime compatibility remain unverified. See docs/evidence/migration/phase-02.

## Host steps

From Windows PowerShell run `wsl.exe --status`, `wsl.exe --list --verbose` and `wsl.exe --list --online`. Look for an Ubuntu LTS distribution with VERSION 2. Prefer reusing an existing suitable Ubuntu. If none exists, obtain approval for a distribution installation and verify the online list includes Ubuntu-24.04 before running `wsl.exe --install -d Ubuntu-24.04`. Complete the initial Linux user setup and repeat the inventory. Keep the Docker Desktop managed distro isolated.

From the authoritative project root run the following, substituting the exact installed Ubuntu distribution name. The audit runs as its default user. Capture the inventory and guest output as evidence. Inspect individual lines and the exit code before accepting the environment.

```powershell
$distro = 'Ubuntu-24.04'
wsl.exe --list --verbose
if ($LASTEXITCODE -ne 0) { throw 'WSL inventory failed' }
wsl.exe -d $distro -- bash ./scripts/audit-migration-environment.sh 2>&1 | Tee-Object docs/evidence/migration/phase-02/guest.txt
if ($LASTEXITCODE -ne 0) { throw 'Review failed guest checks' }
```

## Staged compatibility assessment

| Component | Proposed configuration and outstanding verification |
|---|---|
| Mercurial | Inspect Ubuntu package candidate. Initialize only after batch approval. |
| Podman | Prefer rootless builds under a dedicated user with subordinate UID/GID mappings and cgroup v2. Verify actual storage and networking with podman info and a container test in the runtime phase. |
| Nomad client and Podman driver | Plan for a privileged Linux client in a dedicated lab distribution. Match the driver architecture, place its executable in the Nomad plugin directory, verify plugin fingerprint and run an allocation. Install the CNI plugins needed for bridge networking and check forwarding and allocation DNS. |
| API socket | Test rootless Unix socket under /run/user/UID/podman/podman.sock with the intended driver identity. If the deployment requires /run/podman/podman.sock, access confers control over root-owned containers and possible guest root access including mounted Windows files. Limit socket permissions to the deployment identity. Keep CI builds separate and use Unix sockets only. |
| Buildbot master and worker | Use separate service identities and Python virtual environments with compatible master and worker releases. Verify package Python requirements before pinning. Preserve the application Python 3.14 and Node 24 environments. |
| Grype and registry | Verify release architecture, vulnerability database access and image scanning before configuring the security gate. Verify authenticated OCI push/pull separately before deployment. |
| Prometheus and Grafana | Verify architecture and resource headroom before installing. Check actual scrape targets and query results after a workload runs. |

Linux disk capacity, effective privileges, service startup and package versions require host evidence. The limited available Windows RAM warrants measuring guest memory again before starting multiple services. Capture a real terminal screenshot of the distro inventory and guest checks for the evidence record.

Implementation references: [WSL](https://learn.microsoft.com/windows/wsl/basic-commands), [Podman socket](https://docs.podman.io/en/latest/markdown/podman-system-service.1.html), [Nomad driver](https://developer.hashicorp.com/nomad/plugins/drivers/podman), [Buildbot](https://docs.buildbot.net/current/manual/installation/index.html).


## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.
