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

module "state" {
  source    = "../modules/storage"
  name      = "${var.project}-tfstate"
  folder_id = var.folder_id
  role      = "storage.editor"
}

output "state_bucket" {
  value = module.state.bucket
}

output "state_sa_id" {
  value = module.state.sa_id
}
