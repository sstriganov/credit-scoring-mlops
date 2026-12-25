# Мониторинг скорингового сервиса

Стек работает в пространстве имён `monitoring`. Один экземпляр Prometheus собирает метрики из `scoring-staging` и `scoring-production`. Дашборды разделяют события по окружению. Обе среды используют один Alertmanager, поэтому в уведомлениях сохраняется метка `namespace`.

| Компонент | Назначение | Конфигурация |
| --- | --- | --- |
| kube-prometheus-stack | Prometheus, Alertmanager, Grafana, kube-state-metrics, node exporter и сбор метрик kubelet | [stack.yaml](stack.yaml) |
| Prometheus Operator | Поиск API через ServiceMonitor и восемь правил для сервиса и моделей | [scoring.yaml](scoring.yaml) |
| Grafana Alloy | Чтение stdout и stderr через Kubernetes API по правам двух пространств имён | [alloy.yaml](alloy.yaml) |
| Loki | Хранение журналов и вычисление правила по ошибкам API | [loki.yaml](loki.yaml), [logs.yaml](logs.yaml) |
| Grafana | Дашборды API, качества моделей и журналов | [dashboards](dashboards/) |

## Проверка без кластера

Команды выполняются из корня репозитория в Bash. Для рендера нужен Helm 3 и доступ к репозиториям чартов. В CI можно использовать Helm 3.19.0.

```bash
bash -n monitoring/install.sh
bash monitoring/install.sh --render
```

Скрипт загружает закреплённые версии чартов и проверяет их шаблоны с параметрами Kubernetes 1.32. Успешный запуск выводит три строки с пометкой `OK`. Для этого режима не нужны kubeconfig и адрес получателя. Рендер не проверяет наличие StorageClass, правила сетевого доступа и доставку уведомлений.

## Установка в Kubernetes

Нужны Linux с Bash, Helm 3, kubectl, права на создание CRD и RBAC, поддержка NetworkPolicy и StorageClass по умолчанию. Оба пространства имён приложения должны существовать до установки Alloy.

```bash
kubectl config current-context
kubectl get namespace scoring-staging scoring-production
kubectl get storageclass
```

Проверьте контекст и ёмкость дисков. Prometheus запрашивает 30 GiB, Loki 20 GiB, Alertmanager 2 GiB. Метрики хранятся до 15 суток с ограничением по размеру 24 GB, журналы до 7 суток. Для этого стенда Loki работает в одном экземпляре с файловым хранилищем. Во время перезапуска пода приём и поиск логов могут быть недоступны.

Укажите HTTPS-адрес обработчика, принимающего стандартный JSON Alertmanager. В CI задайте `ALERT_WEBHOOK_URL` защищённой переменной. В интерактивном терминале введите адрес без записи в историю команд.

```bash
read -rsp 'Адрес получателя Alertmanager: ' ALERT_WEBHOOK_URL
printf '\n'
export ALERT_WEBHOOK_URL
bash monitoring/install.sh
unset ALERT_WEBHOOK_URL
```

Скрипт создаёт Secret `scoring-receiver`, настраивает ограничение входящего трафика к компонентам мониторинга, устанавливает или обновляет три Helm-релиза, загружает правила и дашборды. Для каждого Helm-релиза включён `--atomic`. Ошибка одного релиза не откатывает другие релизы и ресурсы, созданные командой kubectl. После устранения причины повторите установку с тем же адресом получателя.

```bash
helm list -n monitoring
kubectl -n monitoring get pods,pvc
kubectl -n monitoring get servicemonitor/scoring prometheusrule/scoring
kubectl -n monitoring get configmap/scoring-log-alerts configmap/scoring-dashboards
```

## Доступ к интерфейсам

Сервисы доступны внутри кластера. Каждую команду проброса порта запустите в отдельном терминале и остановите после работы.

```bash
kubectl -n monitoring port-forward svc/metrics-grafana 3000:80
kubectl -n monitoring port-forward svc/metrics-prometheus 9090:9090
kubectl -n monitoring port-forward svc/metrics-alertmanager 9093:9093
```

Откройте [Grafana](http://127.0.0.1:3000), войдите как `admin`. Получите пароль из Secret в закрытом терминале. Не сохраняйте вывод в журнал CI.

```bash
kubectl -n monitoring get secret metrics-grafana -o jsonpath='{.data.admin-password}' | base64 --decode
printf '\n'
```

Найдите дашборды по тегу `credit-scoring` и выберите нужное окружение вверху страницы.

* **API и ресурсы** показывает число доступных реплик, RPS, коды ответа, p50, p95 и p99, CPU, память и перезапуски. Два графика узлов относятся ко всему кластеру.
* **Дрейф и A/B** показывает долю признаков с изменившимся распределением, сигнал концептуального дрейфа, ROC AUC, число известных исходов и долю трафика B. Счётчики запросов суммируются по репликам. Для показателей из общего отчёта берётся максимум, чтобы число меток не умножалось на число подов.
* **Журнал событий** показывает ошибки и прогнозы за пятиминутные окна. Для поиска отдельного события в нижней панели введите фрагмент `request_id`. Идентификаторы запросов не используются как метки временных рядов.

## Приёмочная проверка

1. Убедитесь, что у Service `backend` порт называется `http`, а метки `app.kubernetes.io/name=backend` и `app.kubernetes.io/part-of=credit-scoring` совпадают с селектором ServiceMonitor. Сетевые политики приложения должны пропускать TCP 8000 от подов Prometheus из `monitoring`.
2. В [Prometheus Targets](http://127.0.0.1:9090/targets) дождитесь опроса `/metrics` с интервалом 15 секунд. В запросе ниже ожидается по одной строке для каждой среды. Значение равно числу доступных реплик API.
3. Выполните несколько штатных запросов к staging. После двух опросов проверьте рост `scoring_requests_total` и наличие `predict` в Grafana. При отсутствии трафика процентили длительности могут оставаться пустыми.
4. После расчёта отчёта убедитесь, что его возраст меньше 26 часов. До появления отчёта значение времени может быть нулевым. Значения ROC AUC требуют меток обоих классов.
5. В [Prometheus Rules](http://127.0.0.1:9090/rules) проверьте группы `scoring.api` и `scoring.quality`. Правило по журналам выполняет Loki Ruler. Активные уведомления обоих источников видны в [Alertmanager](http://127.0.0.1:9093). Порядок диагностики описан в [инструкции для дежурного](../docs/runbook.md).

```bash
curl -fsSG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query=sum by (namespace) (up{namespace=~"scoring-(staging|production)",service="backend"})'
curl -fsSG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query=time() - max by (namespace) (scoring_monitor_timestamp_seconds)'
```

Для проверки журнала через Grafana Explore выберите источник Loki и выполните LogQL.

```logql
{namespace="scoring-staging",app="backend"} | json | __error__="" | event="predict"
```

Справочные материалы по настройке [Prometheus Operator](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack), [сбора логов Alloy](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.kubernetes/), [локальных правил Loki](https://grafana.com/docs/loki/latest/alert/) и [получателей Alertmanager](https://prometheus.io/docs/alerting/latest/configuration/).
