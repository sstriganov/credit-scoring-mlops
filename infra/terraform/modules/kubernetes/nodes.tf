locals {
  cpu_pools = {
    for zone in keys(var.subnets) : "cpu-${trimprefix(zone, "ru-central1-")}" => {
      zone = zone
      gpu  = false
    }
  }
  gpu_pools = var.enable_gpu ? { gpu = { zone = "ru-central1-a", gpu = true } } : {}
}

resource "yandex_kubernetes_node_group" "pool" {
  for_each    = merge(local.cpu_pools, local.gpu_pools)
  cluster_id  = yandex_kubernetes_cluster.scoring.id
  name        = "${var.name}-${each.key}"
  version     = var.kubernetes_version
  node_labels = { workload = each.value.gpu ? "gpu" : "cpu" }
  node_taints = each.value.gpu ? ["nvidia.com/gpu=present:NoSchedule"] : []

  allocation_policy {
    location {
      zone = each.value.zone
    }
  }

  instance_template {
    platform_id = each.value.gpu ? "gpu-standard-v3" : "standard-v3"

    resources {
      cores  = each.value.gpu ? 28 : 4
      memory = each.value.gpu ? 119 : 16
      gpus   = each.value.gpu ? 1 : null
    }

    dynamic "gpu_settings" {
      for_each = each.value.gpu ? [true] : []
      content {
        gpu_environment = "runc_drivers_cuda"
      }
    }

    network_interface {
      nat                = false
      subnet_ids         = [var.subnets[each.value.zone]]
      security_group_ids = var.worker_groups
    }

    boot_disk {
      type = "network-ssd"
      size = 96
    }

    container_runtime {
      type = "containerd"
    }
  }

  scale_policy {
    auto_scale {
      initial = 1
      min     = each.value.gpu ? 0 : 1
      max     = each.value.gpu ? 1 : 3
    }
  }

  deploy_policy {
    max_expansion   = each.value.gpu ? 0 : 1
    max_unavailable = each.value.gpu ? 1 : 0
  }

  maintenance_policy {
    auto_repair  = true
    auto_upgrade = true

    maintenance_window {
      day        = "sunday"
      start_time = "03:00"
      duration   = "3h"
    }
  }
}
