terraform {
  required_providers {
    yandex = {
      source = "yandex-cloud/yandex"
    }
  }
}

variable "name" { type = string }
variable "admin_cidrs" { type = set(string) }
variable "client_cidrs" { type = set(string) }
variable "pod_cidr" { type = string }
variable "service_cidr" { type = string }

resource "yandex_vpc_network" "cluster" {
  name = var.name
}

resource "yandex_vpc_gateway" "nat" {
  name = "${var.name}-nat"
  shared_egress_gateway {}
}

resource "yandex_vpc_route_table" "private" {
  name       = "${var.name}-egress"
  network_id = yandex_vpc_network.cluster.id

  static_route {
    destination_prefix = "0.0.0.0/0"
    gateway_id         = yandex_vpc_gateway.nat.id
  }
}

resource "yandex_vpc_subnet" "private" {
  for_each = {
    ru-central1-a = "10.40.1.0/24"
    ru-central1-b = "10.40.2.0/24"
    ru-central1-d = "10.40.3.0/24"
  }

  name           = "${var.name}-${each.key}"
  network_id     = yandex_vpc_network.cluster.id
  zone           = each.key
  v4_cidr_blocks = [each.value]
  route_table_id = yandex_vpc_route_table.private.id
}

output "network_id" {
  value = yandex_vpc_network.cluster.id
}

output "subnets" {
  value = { for zone, subnet in yandex_vpc_subnet.private : zone => subnet.id }
}

output "master_groups" {
  value = [yandex_vpc_security_group.shared.id, yandex_vpc_security_group.master.id]
}

output "worker_groups" {
  value = [yandex_vpc_security_group.shared.id, yandex_vpc_security_group.nodes.id]
}
