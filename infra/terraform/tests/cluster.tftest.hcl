mock_provider "yandex" {}

variables {
  cloud_id    = "b1g00000000000000000"
  folder_id   = "b1g11111111111111111"
  admin_cidrs = ["192.0.2.10/32"]
}

run "cpu_only" {
  command = plan

  assert {
    condition     = toset(keys(output.node_group_ids)) == toset(["cpu-a", "cpu-b", "cpu-d"])
    error_message = "В каждой из трех зон должна быть группа CPU."
  }

  assert {
    condition     = output.dvc_remote == "s3://credit-artifacts-b1g11111111111111111/dvc"
    error_message = "Проверьте путь DVC и имя бакета."
  }
}

run "with_gpu" {
  command = plan

  variables {
    enable_gpu = true
  }

  assert {
    condition     = length(output.node_group_ids) == 4 && contains(keys(output.node_group_ids), "gpu")
    error_message = "После включения GPU ожидаются четыре группы."
  }
}

run "block_public_admin" {
  command = plan

  variables {
    admin_cidrs = ["0.0.0.0/0"]
  }

  expect_failures = [var.admin_cidrs]
}

run "private_bucket" {
  command = plan
  module {
    source = "./modules/storage"
  }

  variables {
    name = "credit-artifacts"
    role = "storage.uploader"
  }

  assert {
    condition = (
      yandex_storage_bucket.private.versioning[0].enabled &&
      !yandex_storage_bucket.private.force_destroy &&
      !one(yandex_storage_bucket.private.anonymous_access_flags).read &&
      !one(yandex_storage_bucket.private.anonymous_access_flags).list &&
      !one(yandex_storage_bucket.private.anonymous_access_flags).config_read &&
      length(yandex_storage_bucket.private.server_side_encryption_configuration) == 1
    )
    error_message = "В бакете нужны версии, шифрование и запрет публичного доступа."
  }
}
