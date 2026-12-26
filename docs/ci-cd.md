# Проверка и доставка скоринга

В [основном workflow](../.github/workflows/ci-cd.yml) проверки запускаются при `push`, открытии или обновлении pull request и вручную через **Actions → Проверка и доставка скоринга → Run workflow**. Для запуска без облака оставьте переменную репозитория `DEPLOY_ENABLED` пустой. В этом режиме задания `publish`, `staging` и `production` пропускаются.

## Что проверяет GitHub Actions

| Задание | Что выполняется |
| --- | --- |
| `build` | Сборка backend и frontend. Оба образа сохраняются в артефакте `images` на сутки. |
| `test` | Ruff, pytest, проверка ONNX и запуск демонстрационного сценария. В отдельном образе `ml` запускаются `dvc repro` и повторная проверка моделей из `build/models`. Docker Compose поднимает сохранённые образы без пересборки. Проверяются интерфейс, прогноз и метрика `scoring_predictions_total`. |
| `scheduler` | Сборка образа Airflow, проверка импорта DAG, тест всех трёх задач на окне из 3 000 строк и проверка загрузки модели B и отчёта из общего каталога отдельным контейнером API. |
| `infrastructure` | Проверка форматирования и валидация Terraform без подключения к удалённому состоянию, тесты с имитацией провайдера, проверка Helm-чарта и рендер шаблонов обоих окружений и мониторинга. |
| `security` | [Trivy](../scripts/scan.sh) ищет секреты в репозитории, проверяет Terraform и сканирует оба образа на уязвимости уровней HIGH и CRITICAL. |

`test`, `scheduler` и `security` получают один и тот же архив из `build`. Проверка инфраструктуры выполняется параллельно со сборкой. Найденный секрет завершает `security` с ошибкой. Отчёты `config.json`, `backend.json` и `frontend.json` доступны в артефакте `vulnerability-reports` до семи дней. Перед публикацией отдельная проверка блокирует образы с критическими уязвимостями, для которых уже выпущено исправление.

## Подготовка кластера

Команды выполняются из корня проекта в Bash. Для первого развёртывания нужен готовый кластер с узлами `workload=cpu`, Metrics Server, поддержкой NetworkPolicy и контроллером Traefik в пространстве имён `ingress`. Контроллер должен обслуживать класс `traefik` и точку входа `websecure`. Настройте DNS обоих стендов на балансировщик.

В [Terraform](../infra/terraform/variables.tf) добавьте исходящий адрес машины развёртывания в `admin_cidrs` для Kubernetes API и в `client_cidrs` для HTTPS. В `client_cidrs` укажите также разрешённые сети пользователей стенда. Nginx сам добавляет ключ при обращении к backend, поэтому любой клиент с доступом к интерфейсу может отправлять заявки.

```bash
kubectl config current-context
kubectl get nodes -l workload=cpu
kubectl get ingressclass traefik
kubectl create namespace scoring-staging
kubectl create namespace scoring-production
```

Для каждого пространства имён подготовьте отдельный ключ приложения и сертификат соответствующего хоста. В примере для staging переменные `TLS_CERT` и `TLS_KEY` содержат пути к файлам. Повторите команды для `scoring-production` с его сертификатом. Если используется Object Storage, до запуска скрипта экспортируйте `STORE_BUCKET`, `AWS_ACCESS_KEY_ID` и `AWS_SECRET_ACCESS_KEY`. Для чтения моделей и отчётов выдайте доступ к префиксу соответствующего окружения.

```bash
ns=scoring-staging
kubectl -n "$ns" create secret tls scoring-tls --cert="${TLS_CERT:?}" --key="${TLS_KEY:?}"
API_KEY=$(openssl rand -hex 32) bash deploy/create-secret.sh "$ns"
kubectl -n "$ns" get secret scoring-credentials scoring-tls -o name
```

Для закрытых образов создайте в каждом окружении Secret с правами чтения обоих пакетов GHCR. В `GHCR_CONFIG` укажите путь к отдельному файлу Docker с учётными данными только для `ghcr.io`. [Kubernetes использует Secret из пространства имён приложения](https://kubernetes.io/docs/tasks/configure-pod-container/pull-image-private-registry/).

```bash
kubectl -n "$ns" create secret generic ghcr-reader \
  --type=kubernetes.io/dockerconfigjson \
  --from-file=.dockerconfigjson="${GHCR_CONFIG:?}"
```

До первого релиза [установите мониторинг](../monitoring/README.md#установка-в-kubernetes). Проверьте `kubectl -n monitoring get service/metrics-prometheus servicemonitor/scoring`. Workflow проверяет шаблоны, а создание кластера и установку мониторинга выполняет администратор.

## Настройка GitHub

1. Подключите выделенный Linux runner с метками `self-hosted`, `linux`, `scoring-deploy`. Установите Bash, Helm 3, kubectl, Python 3, curl, jq и GNU coreutils. Runner должен доверять сертификатам стендов. Локальный порт 19090 нужен для временного подключения к Prometheus.
2. Создайте [окружения GitHub](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) `staging` и `production`. Ограничьте развёртывание веткой `main`. Для каждого окружения задайте параметры из таблицы.
3. Проверьте, что репозиторию разрешена [публикация в GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry). Задание `publish` использует встроенный `GITHUB_TOKEN` с правом `packages: write`.
4. Когда оба стенда готовы, установите переменную **репозитория** `DEPLOY_ENABLED=true`. Следующий push в `main` или ручной запуск из `main` запустит доставку после прохождения всех проверок.

| Имя в окружении | Тип | Значение |
| --- | --- | --- |
| `INGRESS_HOST` | Variable | DNS-имя стенда без схемы и пути. Оно должно совпадать с именем в TLS-сертификате. |
| `STORE_BUCKET` | Variable | Имя бакета без `s3://`. Для работы со встроенными моделями оставьте пустым. Префикс выбирается из профиля Helm. |
| `PULL_SECRET` | Variable | Имя Secret для скачивания образов, например `ghcr-reader`. Для публичных пакетов оставьте пустым. |
| `KUBECONFIG_B64` | Secret | Отдельный kubeconfig с данными подключения в формате Base64. Конфигурация должна работать на runner без интерактивного входа. |

Учётной записи развёртывания нужны права на управление ресурсами чарта и ревизиями Helm в своём пространстве имён, чтение Secret и списка подов. В `monitoring` ей нужны чтение сервиса, поиск подов Prometheus и право на `pods/portforward`. Передать подготовленный kubeconfig в GitHub можно из Linux через GitHub CLI без вывода содержимого в терминал.

```bash
base64 -w0 < "${STAGING_KUBECONFIG:?}" | gh secret set KUBECONFIG_B64 --env staging
base64 -w0 < "${PRODUCTION_KUBECONFIG:?}" | gh secret set KUBECONFIG_B64 --env production
```

## Выпуск и откат

Задание `publish` присваивает проверенным образам тег с полным SHA коммита и загружает пакеты `backend` и `frontend` в `ghcr.io/<владелец>/<репозиторий>`. Путь приводится к нижнему регистру. [Workflow развёртывания](../.github/workflows/release.yml) запускает [скрипт выпуска](../deploy/release.sh) сначала в `scoring-staging`, затем при успехе в `scoring-production`. Оба окружения получают один SHA.

1. Скрипт проверяет Secret и сохраняет номер действующей ревизии `scoring`. Если существующий релиз имеет статус, отличный от `deployed`, скрипт останавливается до установки. Проверьте `helm history` и устраните причину до следующего выпуска.
2. Helm применяет профиль окружения с `--atomic --wait --timeout 7m`. При ошибке обновления Helm возвращает предыдущую ревизию. При ошибке первой установки Helm удаляет незавершённый релиз.
3. [Smoke-тест](../scripts/smoke.py) по HTTPS проверяет `/healthz`, главную страницу и ответ `POST /api/predict` на [пример заявки](../examples/request.json). Проверяются версия модели, вариант A/B, диапазон вероятности и соответствие класса порогу.
4. Скрипт запрашивает у Kubernetes список подов backend с тегом нового коммита, исключая удаляемые поды. В Prometheus для каждого пода из этого списка должно выполняться `up == 1`. Пустой список проверку не проходит. Скрипт делает до 18 попыток с паузой в пять секунд и после успеха повторяет smoke-тест.

При ошибке smoke-теста или исчерпании попыток проверки мониторинга скрипт возвращает сохранённую ревизию. При первой установке он удаляет релиз приложения. Задание остаётся неуспешным, даже если откат выполнен штатно.

Для ручного восстановления выберите в истории последнюю проверенную ревизию и задайте её номер в `REVISION`. Убедитесь, что для этого окружения сейчас не идёт новый выпуск.

```bash
ns=scoring-production
helm history scoring -n "$ns"
helm rollback scoring "${REVISION:?}" -n "$ns" --wait --timeout 6m
helm status scoring -n "$ns"
kubectl -n "$ns" rollout status deployment/backend --timeout=2m
kubectl -n "$ns" rollout status deployment/frontend --timeout=2m
host=$(kubectl -n "$ns" get ingress scoring -o jsonpath='{.spec.rules[0].host}')
python3 scripts/smoke.py --url "https://$host"
```

После [отката Helm](https://helm.sh/docs/v3/helm/helm_rollback/) проверьте в Prometheus `up{namespace="scoring-production",service="backend"}`. У каждого действующего пода значение должно быть равно 1. Внешний файл `<окружение>/registry/current.json` в Object Storage сохраняет свою версию. Если сбой связан с переобученной моделью B, отдельно проверьте указатель модели и её версию в ответе API.
