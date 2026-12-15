job "resilience-podman-probe" {
  datacenters = ["dc1"]
  type        = "batch"

  group "probe" {
    restart {
      attempts = 0
      mode     = "fail"
    }

    task "probe" {
      driver = "podman"

      config {
        image   = "localhost/resilience-backend:0.0.0-f85d5d8045a7"
        command = "python"
        args    = ["-c", "import os; print('nomad-podman-probe', 'uid=' + str(os.getuid()), 'gid=' + str(os.getgid()))"]
      }

      resources {
        cpu    = 100
        memory = 64
      }
    }
  }
}
