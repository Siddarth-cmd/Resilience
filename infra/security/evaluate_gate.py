#!/usr/bin/env python3
"""Fail-closed Grype vulnerability gate evaluator for RESILIENCE."""

import argparse
import collections
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

EXIT_PASS = 0
EXIT_POLICY_BLOCKED = 10
EXIT_GATE_ERROR = 20


def parse_iso_utc(raw: str) -> dt.datetime:
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def check_db_status(db_status_text: str, max_age_hours: float, now_utc: dt.datetime | None = None) -> dict:
    fields = {}
    for line in db_status_text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip().lower()] = v.strip()
    status = fields.get("status", "")
    built_raw = fields.get("built", "")
    schema = fields.get("schema", "")
    if status != "valid":
        raise RuntimeError(f"Grype DB status is not valid: {status!r}")
    if not built_raw:
        raise RuntimeError("Grype DB built timestamp missing")
    built_dt = parse_iso_utc(built_raw)
    ref_now = now_utc or dt.datetime.now(dt.timezone.utc)
    age_hours = (ref_now - built_dt).total_seconds() / 3600.0
    if age_hours < -1.0:
        raise RuntimeError(f"Grype DB built timestamp is in the future: {built_raw}")
    if age_hours > max_age_hours:
        raise RuntimeError(f"Grype DB is stale ({age_hours:.2f}h > max {max_age_hours}h)")
    return {
        "schema": schema,
        "built": built_raw,
        "status": status,
        "age_hours": round(age_hours, 2),
        "max_age_hours": max_age_hours,
    }


def load_exceptions(path: Path | None, now_utc: dt.datetime) -> dict[tuple[str, str], dict]:
    if path is None or not path.exists():
        return {}
    raw = json.loads(path.read_text())
    if not isinstance(raw, list):
        raise RuntimeError("Exceptions file must be a JSON list")
    active = {}
    for entry in raw:
        cve = entry["cve"]
        pkg = entry["package"]
        expires = parse_iso_utc(entry["expires_at"])
        if not entry.get("reason") or not entry.get("approved_by"):
            raise RuntimeError(f"Exception for {cve}/{pkg} missing reason or approved_by")
        if expires > now_utc:
            active[(cve, pkg)] = entry
    return active


def evaluate_report(
    report_path: Path,
    expected_image_id: str | None = None,
    exceptions_path: Path | None = None,
    now_utc: dt.datetime | None = None,
) -> tuple[int, dict]:
    if not report_path.exists():
        return EXIT_GATE_ERROR, {"decision": "BLOCKED", "reason": f"Missing scan report: {report_path}"}

    try:
        raw_bytes = report_path.read_bytes()
        report_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        data = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        return EXIT_GATE_ERROR, {"decision": "BLOCKED", "reason": f"Invalid scan report JSON: {exc}"}

    if not isinstance(data, dict) or "matches" not in data or "descriptor" not in data:
        return EXIT_GATE_ERROR, {"decision": "BLOCKED", "reason": "Malformed Grype report structure"}

    source_target = data.get("source", {}).get("target", {})
    actual_image_id = (
        source_target.get("imageID")
        or source_target.get("manifestDigest")
        or ""
    ).removeprefix("sha256:")

    if expected_image_id:
        exp = expected_image_id.removeprefix("sha256:")
        # For oci-archive scans where Grype records config/manifest ID, require match when imageID is present
        if actual_image_id and actual_image_id != exp:
            return EXIT_GATE_ERROR, {
                "decision": "BLOCKED",
                "reason": f"Image identity mismatch: expected {exp}, got {actual_image_id}",
            }

    ref_now = now_utc or dt.datetime.now(dt.timezone.utc)
    exceptions = load_exceptions(exceptions_path, ref_now)

    counts = collections.Counter()
    blocking = []
    excepted = []

    for m in data["matches"]:
        vuln = m.get("vulnerability", {})
        art = m.get("artifact", {})
        sev = vuln.get("severity", "Unknown")
        counts[sev] += 1
        vid = vuln.get("id", "")
        pkg = art.get("name", "")
        if sev in ("Critical", "High"):
            if (vid, pkg) in exceptions:
                excepted.append({"id": vid, "severity": sev, "package": pkg, "version": art.get("version", "")})
            else:
                blocking.append({
                    "id": vid,
                    "severity": sev,
                    "package": pkg,
                    "version": art.get("version", ""),
                    "fix_versions": vuln.get("fix", {}).get("versions", []),
                    "fix_state": vuln.get("fix", {}).get("state", ""),
                })

    summary = {
        "report_sha256": report_sha256,
        "grype_version": data.get("descriptor", {}).get("version", ""),
        "distro": data.get("distro", {}),
        "total_findings": len(data["matches"]),
        "severity_counts": dict(counts),
        "blocking_count": len(blocking),
        "excepted_count": len(excepted),
        "blocking_sample": blocking[:10],
    }

    if blocking:
        summary["decision"] = "BLOCKED"
        summary["reason"] = f"Policy violation: {len(blocking)} Critical/High vulnerabilities"
        return EXIT_POLICY_BLOCKED, summary

    summary["decision"] = "APPROVED"
    summary["reason"] = "Zero unexcepted Critical/High vulnerabilities"
    return EXIT_PASS, summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Grype scan report against fail-closed policy")
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--expected-image-id", default=None)
    parser.add_argument("--exceptions", type=Path, default=None)
    parser.add_argument("--db-status-file", type=Path, default=None)
    parser.add_argument("--max-db-age-hours", type=float, default=168.0)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    result: dict = {}
    if args.db_status_file is not None:
        try:
            result["db"] = check_db_status(args.db_status_file.read_text(), args.max_db_age_hours)
        except Exception as exc:
            result["decision"] = "BLOCKED"
            result["reason"] = f"DB validation failed: {exc}"
            if args.out:
                args.out.write_text(json.dumps(result, indent=2) + "\n")
            print(json.dumps(result, indent=2))
            return EXIT_GATE_ERROR

    code, eval_res = evaluate_report(
        args.report,
        expected_image_id=args.expected_image_id,
        exceptions_path=args.exceptions,
    )
    result.update(eval_res)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
