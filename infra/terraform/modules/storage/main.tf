terraform {
  required_providers {
    yandex = {
      source = "yandex-cloud/yandex"
    }
  }
}

variable "name" {
  type = string
}

variable "folder_id" {
  type = string
}

variable "role" {
  type = string
  validation {
    condition     = contains(["storage.editor", "storage.uploader"], var.role)
    error_message = "Для бакета разрешены только storage.editor и storage.uploader."
  }
}

resource "yandex_iam_service_account" "client" {
  name = var.name
}

resource "yandex_kms_symmetric_key" "objects" {
  name              = var.name
  default_algorithm = "AES_256"
  rotation_period   = "8760h"

  lifecycle {
    prevent_destroy = true
  }
}

resource "yandex_kms_symmetric_key_iam_member" "client" {
  symmetric_key_id = yandex_kms_symmetric_key.objects.id
  role             = "kms.keys.encrypterDecrypter"
  member           = "serviceAccount:${yandex_iam_service_account.client.id}"
}

resource "yandex_storage_bucket" "private" {
  bucket        = "${var.name}-${var.folder_id}"
  force_destroy = false

  anonymous_access_flags {
    read        = false
    list        = false
    config_read = false
  }

  versioning {
    enabled = true
  }

  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        kms_master_key_id = yandex_kms_symmetric_key.objects.id
        sse_algorithm     = "aws:kms"
      }
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "yandex_storage_bucket_iam_binding" "client" {
  bucket  = yandex_storage_bucket.private.bucket
  role    = var.role
  members = ["serviceAccount:${yandex_iam_service_account.client.id}"]
}

output "bucket" {
  value = yandex_storage_bucket.private.bucket
}

output "sa_id" {
  value = yandex_iam_service_account.client.id
}

output "key_id" {
  value = yandex_kms_symmetric_key.objects.id
}
