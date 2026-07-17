terraform {
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0.1"
    }
  }
}

provider "docker" {}

# Create internal docker network
resource "docker_network" "obs_net" {
  name = var.network_name
}

# Volume for TimescaleDB data persistence
resource "docker_volume" "timescale_data" {
  name = "timescale_volume"
}

# Volume for Grafana dashboards & configs
resource "docker_volume" "grafana_data" {
  name = "grafana_volume"
}

# Provision Redis Service Container
resource "docker_container" "redis" {
  name  = "redis"
  image = "redis:7-alpine"
  networks_advanced {
    name = docker_network.obs_net.name
  }
  ports {
    internal = 6379
    external = var.redis_port
  }
}

# Provision TimescaleDB Service Container
resource "docker_container" "timescaledb" {
  name  = "timescaledb"
  image = "timescale/timescaledb:latest-pg15"
  networks_advanced {
    name = docker_network.obs_net.name
  }
  env = [
    "POSTGRES_USER=postgres",
    "POSTGRES_PASSWORD=postgres",
    "POSTGRES_DB=postgres"
  ]
  ports {
    internal = 5432
    external = var.timescale_port
  }
  volumes {
    volume_name    = docker_volume.timescale_data.name
    container_path = "/var/lib/postgresql/data"
  }
}

# Provision Prometheus Service Container
resource "docker_container" "prometheus" {
  name  = "prometheus"
  image = "prom/prometheus:latest"
  networks_advanced {
    name = docker_network.obs_net.name
  }
  ports {
    internal = 9090
    external = var.prometheus_port
  }
  upload {
    content = <<EOF
global:
  scrape_interval: 5s

scrape_configs:
  - job_name: 'api'
    static_configs:
      - targets: ['api:8003']
  - job_name: 'endpoint-monitor'
    static_configs:
      - targets: ['endpoint-monitor:8003']
EOF
    file    = "/etc/prometheus/prometheus.yml"
  }
}

# Provision Grafana Service Container
resource "docker_container" "grafana" {
  name  = "grafana"
  image = "grafana/grafana:latest"
  networks_advanced {
    name = docker_network.obs_net.name
  }
  env = [
    "GF_SECURITY_ADMIN_PASSWORD=admin",
    "GF_USERS_ALLOW_SIGN_UP=false"
  ]
  ports {
    internal = 3000
    external = var.grafana_port
  }
  volumes {
    volume_name    = docker_volume.grafana_data.name
    container_path = "/var/lib/grafana"
  }
}
