job "resilience-backend" {
  datacenters = ["dc1"]
  type        = "service"

  group "backend" {
    count          = 2
    shutdown_delay = "5s"

    network {
      port "http" {
        to = 8000
      }
    }

    service {
      name     = "resilience-backend"
      provider = "nomad"
      port     = "http"

      check {
        type     = "http"
        path     = "/readyz"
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

    task "backend" {
      driver = "podman"

      config {
        image        = "localhost/resilience-backend:0.0.0-f85d5d8045a7"
        network_mode = "resilience-phase5-net"
        hostname     = "resilience-backend"
        ports        = ["http"]
        readonly_rootfs = true
        cap_drop     = ["ALL"]
        security_opt = ["no-new-privileges"]
        tmpfs        = ["/tmp"]
        volumes = [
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
