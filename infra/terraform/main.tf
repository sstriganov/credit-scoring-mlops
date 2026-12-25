locals {
  pod_cidr     = "10.96.0.0/16"
  service_cidr = "10.112.0.0/16"
}

module "vpc" {
  source       = "./modules/vpc"
  name         = var.project
  admin_cidrs  = var.admin_cidrs
  client_cidrs = setunion(var.admin_cidrs, var.client_cidrs)
  pod_cidr     = local.pod_cidr
  service_cidr = local.service_cidr
}

module "kubernetes" {
  source             = "./modules/kubernetes"
  name               = var.project
  folder_id          = var.folder_id
  kubernetes_version = var.kubernetes_version
  enable_gpu         = var.enable_gpu
  pod_cidr           = local.pod_cidr
  service_cidr       = local.service_cidr
  network_id         = module.vpc.network_id
  subnets            = module.vpc.subnets
  master_groups      = module.vpc.master_groups
  worker_groups      = module.vpc.worker_groups
}

module "storage" {
  source    = "./modules/storage"
  name      = "${var.project}-artifacts"
  folder_id = var.folder_id
  role      = "storage.uploader"
}

module "monitoring" {
  source     = "./modules/monitoring"
  name       = var.project
  folder_id  = var.folder_id
  cluster_id = module.kubernetes.cluster_id
}
