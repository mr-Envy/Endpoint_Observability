variable "network_name" {
  description = "Docker network name for internal communication"
  type        = string
  default     = "obs_network"
}

variable "redis_port" {
  description = "External port for Redis service"
  type        = number
  default     = 6379
}

variable "timescale_port" {
  description = "External port for TimescaleDB service"
  type        = number
  default     = 5432
}

variable "prometheus_port" {
  description = "External port for Prometheus service"
  type        = number
  default     = 9090
}

variable "grafana_port" {
  description = "External port for Grafana dashboard service"
  type        = number
  default     = 3000
}
