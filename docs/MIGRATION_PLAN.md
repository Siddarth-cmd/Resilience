# Alternative pipeline migration

VVCE · CSE · Semester V · BCSDL506 · Faculty guide Prof. Priyanka R. Preserve the existing application and demonstrate commit-to-monitoring automation on a local production-like Linux lab.

The OneDrive Resilience directory remains authoritative until a general-purpose Ubuntu WSL2 distro is verified. At cutover transfer reviewed application source, dependency locks, tests and migration records once to ~/src/resilience on the native Linux filesystem. Compare source hashes before making the Linux tree authoritative. Freeze the Windows tree as the legacy reference. Open the Linux tree in Windows Explorer using \\wsl.localhost\<distribution>\home\<linux-user>\src\resilience or run explorer.exe . from that folder. Select the same folder in Codex. Do not initialize SCM until migration Phase 3.

Sequential batches: 1–2 preservation and Linux audit; 3–4 Mercurial and Podman; 5–6 Nomad and Buildbot; 7–8 Grype and OCI registry; 9–10 delivery and dashboard migration; 11–12 monitoring and recovery; 13–14 rollout, rollback and acceptance; 15 academic report. Each batch requires approval. External hosting, credentials, system changes and publication require the approvals in the brief.

## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.
