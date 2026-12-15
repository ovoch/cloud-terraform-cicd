output "container_id" {
  description = "ID запущенного контейнера"
  value       = docker_container.app.id
}

output "app_url" {
  description = "Локальный адрес сервиса"
  value       = "http://127.0.0.1:${var.external_port}"
}
