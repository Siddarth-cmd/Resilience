job "resilience-frontend" {
  datacenters = ["dc1"]
  type        = "service"

  group "frontend" {
    count          = 1
    shutdown_delay = "5s"

    network {
      port "http" {
        static = 8085
        to     = 8080
      }
    }

    service {
      name     = "resilience-frontend"
      provider = "nomad"
      port     = "http"

      check {
        type     = "http"
        path     = "/"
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

    task "frontend" {
      driver = "podman"

      config {
        image        = "localhost/resilience-frontend:0.0.0-f85d5d8045a7"
        network_mode = "resilience-phase5-net"
        hostname     = "resilience-frontend"
        ports        = ["http"]
        readonly_rootfs = true
        cap_drop     = ["ALL"]
        security_opt = ["no-new-privileges"]
        tmpfs        = ["/tmp", "/var/cache/nginx", "/var/run"]
      }

      resources {
        cpu    = 150
        memory = 128
      }
    }
  }
}
