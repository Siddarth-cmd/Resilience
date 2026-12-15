job "resilience-history" {
  datacenters = ["dc1"]
  type        = "service"

  group "history" {
    count          = 1
    shutdown_delay = "5s"

    network {
      port "http" {
        to = 8000
      }
    }

    service {
      name     = "resilience-history"
      provider = "nomad"
      port     = "http"

      check {
        type     = "http"
        path     = "/health"
        interval = "10s"
        timeout  = "3s"
      }
    }

    restart {
      attempts = 3
      interval = "5m"
      delay    = "10s"
      mode     = "fail"
    }

    task "history" {
      driver = "podman"

      config {
        image        = "localhost/resilience-backend:0.0.0-f85d5d8045a7"
        command      = "uvicorn"
        args         = ["history.server:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
        network_mode = "resilience-phase5-net"
        hostname     = "resilience-history"
        ports        = ["http"]
        readonly_rootfs = true
        cap_drop     = ["ALL"]
        security_opt = ["no-new-privileges"]
        tmpfs        = ["/tmp"]
        volumes = [
          "/home/lenovo/.local/share/containers/storage/volumes/resilience-phase5-history/_data:/data:rw",
          "/home/lenovo/.local/share/resilience-nomad/secrets/history-token:/run/secrets/history-token:ro",
        ]
      }

      resources {
        cpu    = 250
        memory = 256
      }
    }
  }
}
