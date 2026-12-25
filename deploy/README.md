# Развёртывание в Managed Kubernetes

Приложение использует два отдельных пространства имён. Helm устанавливает по два Deployment, Service, PodDisruptionBudget, HPA и NetworkPolicy, а также общий ConfigMap и Ingress. Секреты создаются до установки релиза и остаются за пределами Git.

## Проверка без кластера

```bash
helm lint deploy/chart
helm template scoring deploy/chart --namespace scoring-staging -f deploy/staging.yaml
helm template scoring deploy/chart --namespace scoring-production -f deploy/production.yaml
```

## Подготовка стендов

После [настройки Terraform](../infra/terraform/README.md) выполните следующие команды при наличии прав в целевом кластере. Установка контроллера с сервисом LoadBalancer создаёт оплачиваемый балансировщик.

```bash
kubectl config current-context
kubectl create namespace scoring-staging
kubectl create namespace scoring-production
helm repo add traefik https://traefik.github.io/charts
helm repo update traefik
helm upgrade --install traefik traefik/traefik -n ingress --create-namespace \
  --set ports.web.nodePort=30080 --set ports.websecure.nodePort=30443 \
  --set service.type=LoadBalancer --wait
kubectl -n ingress get svc traefik
```

Укажите адрес балансировщика в DNS обоих стендов. Доступ клиентов ограничивается группами безопасности и сетями из `client_cidrs`. Веб-форма доступна всем в разрешённой сети. Для обслуживания сотрудников привяжите разрешённые сети к корпоративному VPN. API_KEY аутентифицирует внутренний запрос Nginx к FastAPI. Внешняя авторизация пользователей в приложение не входит.

Подготовьте `scoring-tls`, `scoring-credentials` и при необходимости ключ загрузки образов из GHCR по [инструкции CI/CD](../docs/ci-cd.md). При использовании S3 до создания Secret установите STORE_BUCKET и ключи читателя AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY. Для этого предназначен отдельный выход Terraform reader_sa_id. Права чтения бакета и расшифровки задают роли [Object Storage](https://yandex.cloud/ru/docs/storage/security/index) и [KMS](https://yandex.cloud/ru/docs/kms/security/index). Не передавайте API ключ учётной записи, которая публикует версии моделей.

После создания пространств имён выполните [установку мониторинга](../monitoring/README.md). При ручной установке укажите хост, полный Git SHA опубликованных образов, имя секрета загрузки и опциональный бакет через переменные окружения.

```bash
target=staging
ns="scoring-$target"
helm upgrade --install scoring deploy/chart -n "$ns" -f "deploy/$target.yaml" \
  --set-string "host=${INGRESS_HOST:?}" --set-string "tag=${IMAGE_TAG:?}" \
  --set-string "bucket=${STORE_BUCKET:-}" --set-string "pullSecret=${PULL_SECRET:-}" \
  --atomic --timeout 7m
kubectl -n "$ns" get deploy,svc,ingress,hpa,pdb
python scripts/smoke.py --url "https://$INGRESS_HOST"
```

Для production меняются target, хост и секреты. При автоматической установке переход на production разрешён только после проверки staging. Helm ждёт готовности подов, затем скрипт вызывает публичные endpoints и сверяет новые поды API с целями Prometheus. Для ротации API_KEY обновите Secret и выполните согласованное обновление обоих Deployment в окне обслуживания.

## Лимиты и изоляция

Контейнеры работают без root, с файловой системой только для чтения и временным томом в /tmp. У приложений нет токена Kubernetes. Во время rolling update допускается один дополнительный под, недоступных подов быть не должно. Минимум две реплики каждого компонента распределяются по узлам с меткой workload=cpu. PDB сохраняет хотя бы одну реплику при плановом обслуживании. HPA использует среднюю загрузку CPU 65% и стабилизацию снижения на 300 секунд. Панель HPA требует Metrics Server.

Ingress принимает HTTPS, направляет POST /api/predict на nginx и не открывает метрики API наружу. Сетевые политики разрешают запросы от контроллера к фронтенду, от фронтенда и Prometheus к API, DNS и исходящий HTTPS к публичным адресам при подключённом S3. Для прямой отладки используйте `kubectl -n scoring-staging port-forward svc/backend 8000:8000`. Прямому POST требуется X-API-Key.
