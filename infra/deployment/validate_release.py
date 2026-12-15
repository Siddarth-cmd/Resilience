#!/usr/bin/env python3
"""Validate an approved Buildbot release before Nomad deployment."""

import argparse
import base64
import json
import re
import ssl
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "security"))
from evaluate_gate import check_db_status  # noqa: E402

DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def verify_registry_manifest(repo: str, digest: str, ca_file: Path, pass_file: Path) -> None:
    if not DIGEST_RE.match(digest):
        raise RuntimeError(f"Invalid manifest digest format for {repo}: {digest}")
    pw = pass_file.read_text().strip()
    token = base64.b64encode(f"resilience-ci:{pw}".encode()).decode()
    ctx = ssl.create_default_context(cafile=str(ca_file))
    req = urllib.request.Request(
        f"https://127.0.0.1:5000/v2/{repo}/manifests/{digest}",
        headers={
            "Authorization": f"Basic {token}",
            "Accept": "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json",
        },
        method="HEAD",
    )
    with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Registry manifest {repo}@{digest} returned HTTP {resp.status}")


def validate(
    build_dir: Path,
    expected_rev: str,
    expected_build: int,
    max_db_age_hours: float = 168.0,
    last_deployed_file: Path | None = None,
    ca_file: Path = Path("/home/lenovo/.local/share/resilience-registry/certs/ca.crt"),
    pass_file: Path = Path("/home/lenovo/.local/share/resilience-registry/auth/registry.pass"),
) -> dict:
    rel_path = build_dir / "release-metadata.json"
    if not rel_path.exists():
        raise RuntimeError(f"Missing release metadata: {rel_path}")
    rel = json.loads(rel_path.read_text())

    if rel.get("release_status") != "PUBLISHED":
        raise RuntimeError(f"Release status is not PUBLISHED: {rel.get('release_status')}")
    if rel.get("buildnumber") != expected_build:
        raise RuntimeError(f"Build number mismatch: expected {expected_build}, got {rel.get('buildnumber')}")
    if rel.get("revision") != expected_rev:
        raise RuntimeError(f"Revision mismatch: expected {expected_rev}, got {rel.get('revision')}")

    if last_deployed_file and last_deployed_file.exists():
        last = json.loads(last_deployed_file.read_text())
        last_num = int(last.get("buildnumber", 0))
        if expected_build < last_num:
            raise RuntimeError(f"Stale build rejected: build {expected_build} < already deployed build {last_num}")

    sec_dir = build_dir / "security"
    agg_path = sec_dir / "aggregate-gate.json"
    if not agg_path.exists():
        raise RuntimeError("Missing security/aggregate-gate.json")
    agg = json.loads(agg_path.read_text())
    if agg.get("overall_rc") != 0 or agg.get("decision") != "APPROVED":
        raise RuntimeError(f"Aggregate security gate not APPROVED: {agg}")

    db_file = sec_dir / "grype-db-status.txt"
    if not db_file.exists():
        raise RuntimeError("Missing security/grype-db-status.txt")
    db_info = check_db_status(db_file.read_text(), max_db_age_hours)

    for role, repo in (("backend", "resilience/resilience-backend"), ("frontend", "resilience/resilience-frontend")):
        gate_path = sec_dir / f"{role}-gate.json"
        if not gate_path.exists():
            raise RuntimeError(f"Missing {gate_path}")
        gate = json.loads(gate_path.read_text())
        if gate.get("decision") != "APPROVED" or gate.get("blocking_count", -1) != 0:
            raise RuntimeError(f"{role} security gate not APPROVED: {gate}")
        info = rel.get(role, {})
        if info.get("policy_decision") != "APPROVED":
            raise RuntimeError(f"{role} release policy_decision != APPROVED")
        if info.get("grype_report_sha256") != gate.get("report_sha256"):
            raise RuntimeError(f"{role} Grype report hash mismatch")
        if info.get("oci_revision") != expected_rev:
            raise RuntimeError(f"{role} OCI revision mismatch: {info.get('oci_revision')} != {expected_rev}")
        verify_registry_manifest(repo, info.get("manifest_digest", ""), ca_file, pass_file)

    return {
        "validated": True,
        "buildnumber": expected_build,
        "revision": expected_rev,
        "backend_digest": rel["backend"]["manifest_digest"],
        "frontend_digest": rel["frontend"]["manifest_digest"],
        "db_age_hours": db_info["age_hours"],
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build-dir", required=True, type=Path)
    p.add_argument("--expected-rev", required=True)
    p.add_argument("--expected-build", required=True, type=int)
    p.add_argument("--max-db-age-hours", type=float, default=168.0)
    p.add_argument("--last-deployed", type=Path, default=Path("/home/lenovo/.local/share/resilience-nomad/last-deployed-build.json"))
    args = p.parse_args()
    try:
        res = validate(args.build_dir, args.expected_rev, args.expected_build, args.max_db_age_hours, args.last_deployed)
        print(json.dumps(res, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"validated": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
