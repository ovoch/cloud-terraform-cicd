variable "network_name" {
  description = "Имя Docker-сети"
  type        = string
  default     = "lab-terraform-net"
}

variable "image_name" {
  description = "Docker-образ для деплоя"
  type        = string
  default     = "nginx:alpine"
}

variable "container_name" {
  description = "Имя контейнера"
  type        = string
  default     = "lab-terraform-web"
}

variable "external_port" {
  description = "Внешний порт контейнера"
  type        = number
  default     = 8080
}
