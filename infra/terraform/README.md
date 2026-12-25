# Кластер скоринга в Yandex Cloud

Один кластер обслуживает два пространства имён, `scoring-staging` и `scoring-production`. Создание кластера, узлов, NAT, дисков, хранение объектов и операции KMS оплачиваются отдельно. Для проверки конфигурации без создания ресурсов достаточно первого раздела.

## Проверка без доступа к облаку

Из корня проекта в Bash выполните следующие команды. Для первого `init` нужен доступ к реестру провайдеров.

```bash
cd infra/terraform
terraform fmt -recursive -check
terraform -chdir=bootstrap init -backend=false
terraform -chdir=bootstrap validate
terraform init -backend=false
terraform validate
terraform test
```

Проверено на Terraform 1.17.3 и `yandex-cloud/yandex` 0.271.0. Форматирование и обе проверки `validate` прошли. Все пять тестов используют `mock_provider` и строят планы. Они проверяют размещение CPU по зонам, подключение GPU, отказ при открытии API всей сети, защиту бакета и параметры кластера. Облачный `apply` не выполнялся. Доступность платформы и квоты нужно проверить в целевом каталоге.

## Устройство инфраструктуры

| Модуль | Ресурсы и назначение |
| --- | --- |
| `vpc` | Подсети `10.40.1.0/24`, `10.40.2.0/24` и `10.40.3.0/24` в зонах `ru-central1-a`, `b`, `d`. Узлы выходят в интернет через общий NAT. Отдельные группы безопасности для внутреннего трафика, мастера и узлов. |
| `kubernetes` | Managed Kubernetes 1.35, канал STABLE, мастер в трёх зонах. Calico применяет NetworkPolicy. Сети подов и сервисов занимают `10.96.0.0/16` и `10.112.0.0/16`. Ключ KMS защищает Secrets. |
| `storage` | Два закрытых бакета с версиями объектов и отдельными ключами KMS. Один хранит состояние Terraform, другой предназначен для данных и моделей. |
| `monitoring` | Дашборд Monium с загрузкой CPU и памяти мастера, потреблением памяти и диска на узлах. В настройках мастера включены аудит, события кластера и логи API-сервера и автомасштабирования. |

У мастера есть роли `k8s.clusters.agent`, `vpc.publicAdmin`, `logging.writer` и доступ к ключу Secrets. Узлы используют отдельный аккаунт с ролью `container-registry.images.puller`. Для закрытых образов в другом реестре понадобится собственный секрет авторизации.

В каждой зоне постоянно работает минимум один узел `standard-v3` с 4 vCPU, 16 ГБ памяти и SSD 96 ГБ. При нехватке ресурсов группа растёт до трёх узлов. Для обновления каждой CPU-группы предусмотрен один дополнительный узел. Учтите этот запас в квотах.

## Первое развёртывание

Команды ниже выполняются в `infra/terraform`. Понадобятся действующий профиль `yc`, платёжный аккаунт, `kubectl` и права оператора на создание сетей, кластера, бакетов, ключей KMS, дашборда, сервисных аккаунтов и назначение им ролей. В отдельном каталоге проверьте доступные квоты и [поддерживаемые версии Kubernetes](https://yandex.cloud/ru/docs/managed-kubernetes/concepts/k8s-supported-versions).

### 1. Создать хранилище состояния

```bash
export TF_VAR_cloud_id="$(yc config get cloud-id)"
export TF_VAR_folder_id="$(yc config get folder-id)"
export TF_VAR_project=credit
export YC_TOKEN="$(yc iam create-token)"
terraform -chdir=bootstrap init
terraform -chdir=bootstrap plan
terraform -chdir=bootstrap apply
terraform -chdir=bootstrap output
```

`bootstrap` хранит своё состояние локально. Сохраните защищённую резервную копию `bootstrap/terraform.tfstate` вне репозитория. При повторном запуске используйте тот же файл состояния и то же имя проекта.

Для аккаунта `state_sa_id` [выпустите статический ключ](https://yandex.cloud/ru/docs/iam/operations/authentication/manage-access-keys). Сохраните `key_id` и `secret` в хранилище секретов. У этого аккаунта есть `storage.editor` только на бакет состояния и доступ к его ключу KMS. Ключи доступа создаются отдельно от Terraform, поэтому их значения не попадают в конфигурацию и состояние.

### 2. Подключить S3 и настроить сети

```bash
read -r -p 'S3 key_id: ' AWS_ACCESS_KEY_ID
read -r -s -p 'S3 secret: ' AWS_SECRET_ACCESS_KEY
echo
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
bucket="$(terraform -chdir=bootstrap output -raw state_bucket)"
terraform init -reconfigure -backend-config="bucket=$bucket"
cp terraform.tfvars.example terraform.tfvars
```

Основное состояние находится в `s3://<state_bucket>/kubernetes/terraform.tfstate`. При записи Terraform создаёт блокировку через `use_lockfile`. При конфликте блокировок сначала проверьте, не выполняется ли другой запуск. Переменные окружения с ключами нужны также при последующих обращениях к этому состоянию.

Замените тестовые адреса в `terraform.tfvars` перед первым планированием.

* В `project` оставьте то же значение, что и в `TF_VAR_project`.
* В `admin_cidrs` укажите внешние IPv4-адреса оператора и CI-агента с фиксированным исходящим IP, например отдельные сети `/32`. Допустимы маски от `/24` до `/32`. Внешний доступ к Kubernetes API по TCP 443 и 6443 разрешён этим адресам.
* В `client_cidrs` перечислите сети пользователей. Сети администраторов добавляются автоматически. Для внешнего балансировщика Traefik нужны фиксированные NodePort `30080` и `30443`. Отдельное правило пропускает проверки балансировщика.
* При `enable_gpu = false` работают только CPU. Для замеров на GPU сначала запросите [квоту на GPU](https://yandex.cloud/en/docs/managed-kubernetes/concepts/node-group/node-group-gpu), затем укажите `enable_gpu = true`. В зоне `ru-central1-a` запускается один `gpu-standard-v3` с A100, 28 vCPU и 119 ГБ памяти. После первого запуска группа может уменьшиться до нуля. Для GPU-задачи задайте метку узла `workload: gpu`, допуск к taint `nvidia.com/gpu=present:NoSchedule` и лимит `nvidia.com/gpu: 1`.

### 3. Проверить план и создать кластер

```bash
terraform plan
terraform apply
yc managed-kubernetes cluster get-credentials "$(terraform output -raw cluster_id)" --external
kubectl get nodes -L topology.kubernetes.io/zone,workload
kubectl get pods -n kube-system
terraform output -raw monitoring_dashboard_id
```

Проверьте, что узлы в трёх зонах перешли в состояние `Ready`. Если запросы к API не проходят, сверьте исходящий IP с `admin_cidrs` и [правилами групп безопасности](https://yandex.cloud/ru/docs/managed-kubernetes/operations/connect/security-groups). Для установки приложений используйте [инструкцию развёртывания](../../deploy/README.md).

## Данные и модели

`terraform output -raw artifacts_bucket` возвращает имя бакета. Аккаунт `artifacts_sa_id` имеет роль `storage.uploader` на этот бакет и доступ к его ключу KMS. Он подходит для публикации артефактов. Для чтения моделей и отчётов из backend используйте отдельный аккаунт `reader_sa_id` с ролью `storage.viewer` на бакет и `kms.keys.decrypter` на соответствующий ключ. Его идентификатор возвращает `terraform output -raw reader_sa_id`. Включая интеграцию с S3, передавайте в Secret приложения только ключи этого аккаунта.

Откройте отдельный терминал в корне проекта. Для DVC задайте `AWS_ACCESS_KEY_ID` и `AWS_SECRET_ACCESS_KEY` от аккаунта публикации. В переменную `DVC_REMOTE` перенесите значение `terraform output -raw dvc_remote` из терминала Terraform.

```bash
dvc remote add --local yc-artifacts "$DVC_REMOTE"
dvc remote modify --local yc-artifacts endpointurl https://storage.yandexcloud.net
dvc remote modify --local yc-artifacts region ru-central1
dvc push -r yc-artifacts
```

## Завершение работы

Сначала удалите релизы приложений, внешние балансировщики и ненужные тома. Перед освобождением ресурсов проверьте план удаления. Для бакетов и их ключей включён `prevent_destroy`, поэтому попытка удалить всю конфигурацию одной командой будет отклонена. Если данные нужно сохранить, выведите из эксплуатации только модули `monitoring`, `kubernetes` и `vpc` вместе с их выходами, проверьте изменения через `terraform plan` и примените их. Сохраните доступ к обоим бакетам и ключам KMS до завершения срока хранения данных.
