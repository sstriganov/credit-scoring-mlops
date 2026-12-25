terraform {
  required_providers {
    yandex = {
      source = "yandex-cloud/yandex"
    }
  }
}

variable "name" { type = string }
variable "cluster_id" { type = string }
variable "folder_id" { type = string }

locals {
  charts = [
    { metric = "master.cpu.utilization_percent", title = "Загрузка CPU мастера, %" },
    { metric = "master.memory.utilization_percent", title = "Занятая память мастера, %" },
    { metric = "node.memory.used_bytes", title = "Занятая память узлов, байт" },
    { metric = "node.ephemeral_storage.used_bytes", title = "Занято на дисках узлов, байт" }
  ]
}

resource "yandex_monitoring_dashboard" "cluster" {
  name      = "${var.name}-cluster"
  folder_id = var.folder_id
  title     = "${var.name} / Состояние кластера"

  dynamic "widgets" {
    for_each = local.charts
    content {
      chart {
        title          = widgets.value.title
        display_legend = true
        queries {
          target {
            text_mode = true
            query     = "{project=\"folder__${var.folder_id}\", cluster=\"default\", service=\"__managed-kubernetes__\", cluster_id=\"${var.cluster_id}\", name=\"${widgets.value.metric}\"}"
          }
        }
        visualization_settings {
          type = "VISUALIZATION_TYPE_LINE"
        }
      }
      position {
        x = widgets.key % 2 * 12
        y = floor(widgets.key / 2) * 8
        w = 12
        h = 8
      }
    }
  }
}

output "dashboard_id" {
  value = yandex_monitoring_dashboard.cluster.id
}
