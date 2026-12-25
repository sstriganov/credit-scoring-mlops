variable "cloud_id" {
  type = string
}

variable "folder_id" {
  type = string
}

variable "project" {
  type    = string
  default = "credit"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,14}[a-z0-9]$", var.project))
    error_message = "Укажите от 3 до 16 символов. Допустимы строчные латинские буквы, цифры и внутренние дефисы."
  }
}

provider "yandex" {
  cloud_id  = var.cloud_id
  folder_id = var.folder_id
}

variable "admin_cidrs" {
  description = "IPv4-сети администратора и CI с доступом к API Kubernetes."
  type        = set(string)

  validation {
    condition = length(var.admin_cidrs) > 0 && alltrue([
      for c in var.admin_cidrs : can(cidrnetmask(c)) && try(tonumber(split("/", c)[1]) >= 24, false)
    ])
    error_message = "Для API укажите хотя бы один IPv4 CIDR с маской от /24 до /32."
  }
}

variable "client_cidrs" {
  description = "IPv4-сети клиентов HTTPS и HTTP на внешнем балансировщике."
  type        = set(string)
  default     = []

  validation {
    condition     = alltrue([for c in var.client_cidrs : can(cidrnetmask(c))])
    error_message = "Каждый элемент должен быть IPv4 CIDR."
  }
}

variable "enable_gpu" {
  type    = bool
  default = false
}

variable "kubernetes_version" {
  type    = string
  default = "1.35"
}
