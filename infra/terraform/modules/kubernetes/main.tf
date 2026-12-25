terraform {
  required_providers {
    yandex = {
      source = "yandex-cloud/yandex"
    }
  }
}

variable "name" { type = string }
variable "folder_id" { type = string }
variable "kubernetes_version" { type = string }
variable "enable_gpu" { type = bool }
variable "pod_cidr" { type = string }
variable "service_cidr" { type = string }
variable "network_id" { type = string }
variable "subnets" { type = map(string) }
variable "master_groups" { type = list(string) }
variable "worker_groups" { type = list(string) }

resource "yandex_kubernetes_cluster" "scoring" {
  name                    = "${var.name}-k8s"
  network_id              = var.network_id
  cluster_ipv4_ranges     = [var.pod_cidr]
  service_ipv4_range      = var.service_cidr
  release_channel         = "STABLE"
  network_policy_provider = "CALICO"
  service_account_id      = yandex_iam_service_account.master.id
  node_service_account_id = yandex_iam_service_account.nodes.id

  kms_provider {
    key_id = yandex_kms_symmetric_key.secrets.id
  }

  master {
    version            = var.kubernetes_version
    public_ip          = true
    security_group_ids = var.master_groups

    dynamic "master_location" {
      for_each = var.subnets
      content {
        zone      = master_location.key
        subnet_id = master_location.value
      }
    }

    master_logging {
      enabled                    = true
      folder_id                  = var.folder_id
      audit_enabled              = true
      events_enabled             = true
      kube_apiserver_enabled     = true
      cluster_autoscaler_enabled = true
    }

    maintenance_policy {
      auto_upgrade = true
      maintenance_window {
        day        = "sunday"
        start_time = "00:00"
        duration   = "3h"
      }
    }
  }

  depends_on = [
    yandex_resourcemanager_folder_iam_member.master,
    yandex_resourcemanager_folder_iam_member.nodes,
    yandex_kms_symmetric_key_iam_member.master
  ]
}

output "cluster_id" {
  value = yandex_kubernetes_cluster.scoring.id
}

output "cluster_name" {
  value = yandex_kubernetes_cluster.scoring.name
}

output "node_group_ids" {
  value = { for pool, group in yandex_kubernetes_node_group.pool : pool => group.id }
}
