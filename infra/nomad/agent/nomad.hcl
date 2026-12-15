datacenter = "dc1"
region     = "global"
name       = "resilience-nomad-lab"

data_dir   = "/home/lenovo/.local/share/resilience-nomad/data"
plugin_dir = "/home/lenovo/.local/share/resilience-nomad/plugins"
bind_addr  = "127.0.0.1"

addresses {
  http = "127.0.0.1"
  rpc  = "127.0.0.1"
  serf = "127.0.0.1"
}

advertise {
  http = "127.0.0.1"
  rpc  = "127.0.0.1"
  serf = "127.0.0.1"
}

ports {
  http = 4646
  rpc  = 4647
  serf = 4648
}

server {
  enabled          = true
  bootstrap_expect = 1
}

client {
  enabled           = true
  network_interface = "lo"

  options {
    "driver.allowlist" = "podman"
  }
}

acl {
  enabled    = true
  token_ttl  = "30s"
  policy_ttl = "60s"
}

telemetry {
  collection_interval        = "10s"
  disable_hostname           = true
  prometheus_metrics         = true
  publish_allocation_metrics = true
  publish_node_metrics       = true
}

plugin "nomad-driver-podman" {
  config {
    socket_path = "unix:///run/user/1000/podman/podman.sock"

    volumes {
      enabled = true
    }

    gc {
      container = true
    }
  }
}
