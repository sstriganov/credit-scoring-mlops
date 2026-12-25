output "cluster_id" {
  value = module.kubernetes.cluster_id
}

output "cluster_name" {
  value = module.kubernetes.cluster_name
}

output "node_group_ids" {
  value = module.kubernetes.node_group_ids
}

output "artifacts_bucket" {
  value = module.storage.bucket
}

output "dvc_remote" {
  value = "s3://${module.storage.bucket}/dvc"
}

output "artifacts_sa_id" {
  value = module.storage.sa_id
}

output "monitoring_dashboard_id" {
  value = module.monitoring.dashboard_id
}
