resource "yandex_vpc_security_group" "shared" {
  name       = "${var.name}-internal"
  network_id = yandex_vpc_network.cluster.id

  ingress {
    protocol          = "TCP"
    predefined_target = "loadbalancer_healthchecks"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    protocol       = "ICMP"
    v4_cidr_blocks = ["10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12"]
  }

  egress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }

  egress {
    protocol       = "ANY"
    v4_cidr_blocks = [var.pod_cidr]
    from_port      = 0
    to_port        = 65535
  }
}

resource "yandex_vpc_security_group" "master" {
  name       = "${var.name}-api"
  network_id = yandex_vpc_network.cluster.id

  dynamic "ingress" {
    for_each = [443, 6443]
    content {
      protocol       = "TCP"
      port           = ingress.value
      v4_cidr_blocks = var.admin_cidrs
    }
  }

  egress {
    protocol       = "UDP"
    port           = 123
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "yandex_vpc_security_group" "nodes" {
  name       = "${var.name}-nodes"
  network_id = yandex_vpc_network.cluster.id

  ingress {
    protocol       = "ANY"
    v4_cidr_blocks = [var.pod_cidr, var.service_cidr]
    from_port      = 0
    to_port        = 65535
  }

  dynamic "ingress" {
    for_each = [30080, 30443]
    content {
      protocol       = "TCP"
      port           = ingress.value
      v4_cidr_blocks = var.client_cidrs
    }
  }

  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
    from_port      = 0
    to_port        = 65535
  }
}
