# RESILIENCE — Container Security & Release Gate Policy

## Fail-Closed Release Rules

Evaluated by `infra/security/evaluate_gate.py` (`0` = Approved, `10` = Policy Blocked, `20` = Gate/Scanner Error):

1. **Critical vulnerabilities:** Block (`> 0` unexcepted).
2. **High vulnerabilities:** Block (`> 0` unexcepted).
3. **Medium, Low, Negligible, Unknown:** Report and archive; do not block.
4. **Scanner execution errors:** Block (`exit 20`).
5. **Missing or invalid JSON report:** Block (`exit 20`).
6. **Stale or invalid Grype DB (`> 168h` or `Status != valid`):** Block (`exit 20`).
7. **Image identity mismatch (pre/post-scan ID drift or report mismatch):** Block (`exit 20`).

## Aggregate Evaluation

`scripts/scan-images.sh` scans both backend and frontend OCI archives, records `backend-gate.json`, `frontend-gate.json`, and `aggregate-gate.json` even when one image fails, and approves release only when both images pass (`overall_rc == 0`).

## Exception Policy

Exceptions are managed in `infra/security/exceptions.json` (currently `[]`, zero exceptions). Any exception must specify `cve`, `package`, `reason`, `approved_by`, and `expires_at` (ISO-8601 UTC). Blanket exclusions are prohibited.
