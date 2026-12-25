resource "yandex_iam_service_account" "master" {
  name = "${var.name}-master"
}

resource "yandex_iam_service_account" "nodes" {
  name = "${var.name}-nodes"
}

resource "yandex_resourcemanager_folder_iam_member" "master" {
  for_each  = toset(["k8s.clusters.agent", "vpc.publicAdmin", "logging.writer"])
  folder_id = var.folder_id
  role      = each.value
  member    = "serviceAccount:${yandex_iam_service_account.master.id}"
}

resource "yandex_resourcemanager_folder_iam_member" "nodes" {
  folder_id = var.folder_id
  role      = "container-registry.images.puller"
  member    = "serviceAccount:${yandex_iam_service_account.nodes.id}"
}

resource "yandex_kms_symmetric_key" "secrets" {
  name              = "${var.name}-k8s-secrets"
  default_algorithm = "AES_256"
  rotation_period   = "8760h"
}

resource "yandex_kms_symmetric_key_iam_member" "master" {
  symmetric_key_id = yandex_kms_symmetric_key.secrets.id
  role             = "kms.keys.encrypterDecrypter"
  member           = "serviceAccount:${yandex_iam_service_account.master.id}"
}
