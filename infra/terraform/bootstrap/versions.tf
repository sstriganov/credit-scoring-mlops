terraform {
  required_version = ">= 1.11, < 2.0"
  required_providers {
    yandex = {
      source  = "yandex-cloud/yandex"
      version = "0.271.0"
    }
  }
}
