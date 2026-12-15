#!/usr/bin/env python3
"""Render digest-pinned Phase 9 Nomad jobspecs from validated release metadata."""

import argparse
import json
from pathlib import Path

HISTORY_TMPL = """job "resilience-cd-history" {{
  datacenters = ["dc1"]
  type        = "service"

  group "history" {{
    count          = 1
    shutdown_delay = "5s"

    update {{
      max_parallel      = 1
      min_healthy_time  = "5s"
      healthy_deadline  = "90s"
      progress_deadline = "120s"
      auto_revert       = true
    }}

    network {{
      port "http" {{
        to = 8000
      }}
    }}

    service {{
      name     = "resilience-cd-history"
      provider = "nomad"
      port     = "http"

      check {{
        type     = "http"
        path     = "/readyz"
        interval = "10s"
        timeout  = "3s"

        check_restart {{
          limit           = 3
          grace           = "15s"
          ignore_warnings = false
        }}
      }}
    }}

    reschedule {{
      attempts       = 5
      interval       = "10m"
      delay          = "5s"
      delay_function = "constant"
      unlimited      = false
    }}

    restart {{
      attempts = 5
      interval = "5m"
      delay    = "5s"
      mode     = "fail"
    }}

    task "history" {{
      driver = "podman"

      config {{
        image           = "127.0.0.1:5000/resilience/resilience-backend@{backend_digest}"
        command         = "uvicorn"
        args            = ["history.server:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
        network_mode    = "resilience-phase9-net"
        hostname        = "resilience-history"
        ports           = ["http"]
        readonly_rootfs = true
        cap_drop        = ["ALL"]
        security_opt    = ["no-new-privileges"]
        tmpfs           = ["/tmp"]
        volumes = [
          "/home/lenovo/.local/share/containers/storage/volumes/resilience-phase9-history/_data:/data:rw",
          "/home/lenovo/.local/share/resilience-nomad/secrets/phase9-history-token:/run/secrets/history-token:ro",
        ]
      }}

      resources {{
        cpu    = 250
        memory = 256
      }}
    }}
  }}
}}
"""

BACKEND_TMPL = """job "resilience-cd-backend" {{
  datacenters = ["dc1"]
  type        = "service"

  group "backend" {{
    count          = 2
    shutdown_delay = "5s"

    update {{
      max_parallel      = 1
      min_healthy_time  = "5s"
      healthy_deadline  = "{backend_healthy_deadline}"
      progress_deadline = "{backend_progress_deadline}"
      auto_revert       = false
    }}

    network {{
      port "http" {{
        to = 8000
      }}
    }}

    service {{
      name     = "resilience-cd-backend"
      provider = "nomad"
      port     = "http"

      check {{
        type     = "http"
        path     = "{backend_check_path}"
        interval = "10s"
        timeout  = "3s"

        check_restart {{
          limit           = 3
          grace           = "15s"
          ignore_warnings = false
        }}
      }}
    }}

    reschedule {{
      attempts       = 5
      interval       = "10m"
      delay          = "5s"
      delay_function = "constant"
      unlimited      = false
    }}

    restart {{
      attempts = 5
      interval = "5m"
      delay    = "5s"
      mode     = "fail"
    }}

    task "backend" {{
      driver = "podman"

      config {{
        image           = "127.0.0.1:5000/resilience/resilience-backend@{backend_digest}"
        network_mode    = "resilience-phase9-net"
        hostname        = "resilience-backend"
        ports           = ["http"]
        readonly_rootfs = true
        cap_drop        = ["ALL"]
        security_opt    = ["no-new-privileges"]
        tmpfs           = ["/tmp"]
        volumes = [
          "/home/lenovo/.local/share/resilience-nomad/secrets/phase9-history-token:/run/secrets/history-token:ro",
          "/home/lenovo/.local/share/resilience-collector:/telemetry:ro",
        ]
      }}

      env {{
        RESILIENCE_TELEMETRY_FILE = "/telemetry/snapshot.json"
        RESILIENCE_DEPLOY_MODE    = "{deploy_mode}"
      }}

      resources {{
        cpu    = 250
        memory = 256
      }}
    }}
  }}
}}
"""

FRONTEND_TMPL = """job "resilience-cd-frontend" {{
  datacenters = ["dc1"]
  type        = "service"

  group "frontend" {{
    count          = 1
    shutdown_delay = "5s"

    update {{
      max_parallel      = 1
      min_healthy_time  = "5s"
      healthy_deadline  = "90s"
      progress_deadline = "120s"
      auto_revert       = true
    }}

    network {{
      port "http" {{
        static = 8086
        to     = 8080
      }}
    }}

    service {{
      name     = "resilience-cd-frontend"
      provider = "nomad"
      port     = "http"

      check {{
        type     = "http"
        path     = "/"
        interval = "10s"
        timeout  = "3s"
      }}
    }}

    reschedule {{
      attempts       = 5
      interval       = "10m"
      delay          = "5s"
      delay_function = "constant"
      unlimited      = false
    }}

    restart {{
      attempts = 5
      interval = "5m"
      delay    = "5s"
      mode     = "fail"
    }}

    task "frontend" {{
      driver = "podman"

      config {{
        image           = "127.0.0.1:5000/resilience/resilience-frontend@{frontend_digest}"
        network_mode    = "resilience-phase9-net"
        hostname        = "resilience-frontend"
        ports           = ["http"]
        readonly_rootfs = true
        cap_drop        = ["ALL"]
        security_opt    = ["no-new-privileges"]
        tmpfs           = ["/tmp", "/var/cache/nginx", "/var/run"]
      }}

      resources {{
        cpu    = 150
        memory = 128
      }}
    }}
  }}
}}
"""


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--release-metadata", required=True, type=Path)
    p.add_argument("--out-dir", required=True, type=Path)
    p.add_argument("--lab-fail-readiness", action="store_true", help="Phase 13.6 controlled failure-injection check path")
    args = p.parse_args()

    rel = json.loads(args.release_metadata.read_text())
    b_dig = rel["backend"]["manifest_digest"]
    f_dig = rel["frontend"]["manifest_digest"]
    check_path = "/readyz-lab-fail" if args.lab_fail_readiness else "/readyz"
    b_hd = "20s" if args.lab_fail_readiness else "90s"
    b_pd = "30s" if args.lab_fail_readiness else "120s"
    d_mode = "lab-fail-readiness" if args.lab_fail_readiness else "production"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "resilience-cd-history.nomad.hcl").write_text(HISTORY_TMPL.format(backend_digest=b_dig))
    (args.out_dir / "resilience-cd-backend.nomad.hcl").write_text(
        BACKEND_TMPL.format(
            backend_digest=b_dig,
            backend_check_path=check_path,
            backend_healthy_deadline=b_hd,
            backend_progress_deadline=b_pd,
            deploy_mode=d_mode,
        )
    )
    (args.out_dir / "resilience-cd-frontend.nomad.hcl").write_text(FRONTEND_TMPL.format(frontend_digest=f_dig))
    print(f"Rendered digest-pinned jobspecs to {args.out_dir}")


if __name__ == "__main__":
    main()
