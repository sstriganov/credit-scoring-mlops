mock_provider "yandex" {}

run "multi_zone" {
  command = plan
  module {
    source = "./modules/kubernetes"
  }

  variables {
    name               = "credit"
    folder_id          = "b1g11111111111111111"
    kubernetes_version = "1.35"
    enable_gpu         = true
    network_id         = "network"
    subnets            = { ru-central1-a = "a", ru-central1-b = "b", ru-central1-d = "d" }
    master_groups      = ["shared", "master"]
    worker_groups      = ["shared", "nodes"]
    pod_cidr           = "10.96.0.0/16"
    service_cidr       = "10.112.0.0/16"
  }

  assert {
    condition = (
      length(yandex_kubernetes_cluster.scoring.master[0].master_location) == 3 &&
      yandex_kubernetes_cluster.scoring.network_policy_provider == "CALICO" &&
      length(yandex_kubernetes_cluster.scoring.kms_provider) == 1
    )
    error_message = "Проверьте число реплик мастера, сетевые политики и защиту Secrets."
  }

  assert {
    condition = alltrue([
      for group in yandex_kubernetes_node_group.pool :
      !one(group.instance_template[0].network_interface).nat &&
      group.maintenance_policy[0].auto_repair &&
      group.scale_policy[0].auto_scale[0].max >= 1
    ])
    error_message = "Узлы должны оставаться приватными, с автоматическим ремонтом и масштабированием."
  }

  assert {
    condition = (
      yandex_kubernetes_node_group.pool["gpu"].instance_template[0].resources[0].gpus == 1 &&
      yandex_kubernetes_node_group.pool["gpu"].scale_policy[0].auto_scale[0].min == 0 &&
      contains(yandex_kubernetes_node_group.pool["gpu"].node_taints, "nvidia.com/gpu=present:NoSchedule")
    )
    error_message = "Проверьте выделение и отключение простаивающего GPU."
  }
}
