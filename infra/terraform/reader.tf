resource "yandex_iam_service_account" "reader" {
  name = "${var.project}-scoring-reader"
}

resource "yandex_storage_bucket_iam_binding" "reader" {
  bucket  = module.storage.bucket
  role    = "storage.viewer"
  members = ["serviceAccount:${yandex_iam_service_account.reader.id}"]
}

resource "yandex_kms_symmetric_key_iam_member" "reader" {
  symmetric_key_id = module.storage.key_id
  role             = "kms.keys.decrypter"
  member           = "serviceAccount:${yandex_iam_service_account.reader.id}"
}

output "reader_sa_id" {
  value = yandex_iam_service_account.reader.id
}
