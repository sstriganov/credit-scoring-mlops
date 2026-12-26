# Кредитный скоринг. Доставка и мониторинг моделей

[![CI](https://github.com/sstriganov/credit-scoring-mlops/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/sstriganov/credit-scoring-mlops/actions/workflows/ci-cd.yml)

Сервис оценивает риск дефолта в следующем месяце по лимиту карты и истории платежей за полгода. Веб-форма и FastAPI работают с двумя версиями нейросети. Изменения входных данных и качества проверяет ежедневный процесс Airflow. После проверок новая модель может получать часть трафика в группе B.

**Результаты на тестовой выборке.** При конвертации модели A в ONNX FP32 совпали все 6 000 решений. Медианное время одного запроса к модели на CPU снизилось с 0,0954 мс у scikit-learn до 0,0138 мс у ONNX Runtime. На локальном HTTP-стенде с восемью клиентами p95 составил 12,03 мс.

[Скачать интерактивный отчёт](https://github.com/sstriganov/credit-scoring-mlops/raw/refs/heads/main/reports/demo.html) · [Открыть таблицы замеров](reports/benchmark.md) · [Проверить запуски GitHub Actions](https://github.com/sstriganov/credit-scoring-mlops/actions/workflows/ci-cd.yml)

Сохраните файл demo.html и откройте его в браузере. Внутри есть графики, переключатель размера пакета, снимок работающего приложения и результаты проверки дрифта. Подключение к облаку для просмотра не требуется.

## Состав проекта и подтверждение результатов

| Этап | Реализация | Результат проверки |
|---|---|---|
| 1. Подготовка модели | [Обучение](pipeline/train.py), [конвертация](pipeline/convert.py), [валидация](pipeline/validate.py) | [Качество до и после INT8](models/quality.json), [sklearn и ONNX](reports/sklearn_cpu.json), [CPU и GPU](reports/benchmark.json) |
| 2. Облако | [Terraform для Yandex Cloud](infra/terraform/README.md), [модули](infra/terraform/modules) | [Пять тестов конфигурации](infra/terraform/tests) с имитацией провайдера |
| 3. Контейнеры и оркестрация | [Docker Compose](compose.yaml), [манифесты Helm](deploy/chart/templates) | [Проверка работающего сервиса](scripts/smoke.py), [нагрузка HTTP](reports/http.json) |
| 4. CI/CD | [GitHub Actions](.github/workflows/ci-cd.yml), [доставка и откат](deploy/release.sh) | [Проверяемые шаги и условия запуска](docs/ci-cd.md) |
| 5. Наблюдаемость | [Prometheus, Loki и Grafana](monitoring/README.md) | [Три панели Grafana](monitoring/dashboards), [инструкции по девяти алертам](docs/runbook.md) |
| 6. Дрифт и A/B | [Evidently](pipeline/monitor.py), [выбор модели](scoring/registry.py) | [Контроль](reports/control.json), [искусственный сдвиг](reports/shift.json) |
| 7. Переобучение | [DAG Airflow](airflow/dags/credit.py), [правила обновления](pipeline/jobs.py) | [Проверка новой версии B и повторного запуска](reports/retraining.json) |

[Архитектура и поток данных](docs/architecture.md) · [Данные и лицензия](data/README.md) · [Инструкция для Kubernetes](deploy/README.md)

Проверки GitHub Actions включают контейнерные тесты, воспроизведение DVC, выполнение DAG Airflow, проверку инфраструктурного кода и сканирование Trivy. Облачные задания publish, staging и production по умолчанию отключены. Облачный кластер для замеров не создавался.

![Пример расчёта на данных UCI](reports/interface.png)

## Локальная демонстрация

Обе модели уже находятся в `models/`. Из корня проекта в Python 3.12 выполните команды ниже. Если проект получен архивом, достаточно распаковать его и открыть терминал в каталоге с Dockerfile.

```bash
git clone https://github.com/sstriganov/credit-scoring-mlops.git
cd credit-scoring-mlops
python -m venv .venv
```

Активируйте окружение через `.\.venv\Scripts\Activate.ps1` в PowerShell или `source .venv/bin/activate` в Bash. Для демонстрации без Docker установите `python -m pip install -r requirements.txt`. Команда запуска в PowerShell выглядит так.

```powershell
$env:LOCAL_DEMO = "1"
python -m uvicorn scoring.api:app --host 127.0.0.1 --port 8000 --no-access-log
```

В Bash достаточно `LOCAL_DEMO=1 python -m uvicorn scoring.api:app --host 127.0.0.1 --port 8000 --no-access-log`. Откройте [интерфейс](http://127.0.0.1:8000), выберите пример с просрочкой и нажмите «Рассчитать риск». Затем сравните его со вторым примером. Режим LOCAL_DEMO отключает проверку ключа и раздаёт статику из FastAPI. Используйте его только на loopback и в отдельном терминале.

## Запуск в контейнерах

```bash
python scripts/init_env.py
docker compose up -d --build backend frontend
python scripts/smoke.py
docker compose ps
```

Скрипт создаёт локальный `.env` со случайным ключом и рабочие каталоги. В Linux запускайте его без sudo. Скрипт задаёт единый UID для обмена файлами между контейнерами и хостом. Веб-приложение доступно на [порту 8080](http://127.0.0.1:8080), Swagger на [порту 8000](http://127.0.0.1:8000/docs). Nginx добавляет служебный заголовок X-API-Key при проксировании. На стороне браузера ключ не хранится. Для прямого обращения к API передайте ключ из окружения в этом заголовке. Остановка стенда выполняется командой `docker compose --profile scheduler down`.

| URL на backend | Назначение |
|---|---|
| `POST /api/predict` | [Пример JSON](examples/request.json). Возвращает probability, prediction, threshold, variant и model_version |
| `GET /health` | Проверка процесса |
| `GET /ready` | Версии загруженных моделей |
| `GET /metrics` | Метрики для Prometheus во внутренней сети |

Массивы `status`, `bill`, `paid` содержат по шесть целочисленных значений от последнего месяца к самому раннему. Для лимита и платежей используются NT$. Код клиента нужен только для выбора варианта A/B. Для примера demo-001 при стандартной доле B 20% обслуживающая модель B вернула 0,72569 при пороге 0,30. Заявка направляется на дополнительную проверку.

## Обучение и проверка

```bash
python -m pip install -r requirements-dev.txt
dvc repro
dvc status
python -m pipeline.validate --models build/models
python -m pipeline.validate
python -m pytest
ruff check scoring pipeline tests scripts airflow/dags
python -m pipeline.demo
```

Первая стадия [DVC](dvc.yaml) проверяет таблицу и готовит разбиение 21 000 / 3 000 / 6 000. Вторая обучает модели и сохраняет веса NumPy, ONNX FP32, INT8 и результаты в `build/models`. Для контейнерного воспроизведения используйте `docker compose --profile training run --rm --build ml`. Образ API содержит только служебные модули, манифест и два файла ONNX FP32. Рабочие версии из `models` отделены от результатов повторного обучения.

Исходный проект использовал градиентный бустинг. Для этого проекта на той же таблице [UCI](data/README.md) обучены две сети MLP. Разбиение стратифицировано с seed 42. Все 19 исходных признаков и семь производных описаны в [модуле преобразований](scoring/features.py). Возраст, пол, образование, семейное положение и ID в признаки не входят.

| Модель | Скрытые слои | ROC AUC, FP32 | F1, FP32 | Размер FP32 | Размер INT8 |
|---|---|---:|---:|---:|---:|
| A | 96 и 48 | 0,7739 | 0,5331 | 29 877 байт | 10 715 байт |
| B | 64 и 32 | 0,7710 | 0,5339 | 16 050 байт | 6 875 байт |

На 6 000 контрольных примерах конвертация обеих сетей в FP32 сохранила все решения. Квантизация изменила 13 решений у A и 15 у B. Для одиночных запросов на стенде быстрее всего работал CPU с ONNX FP32. При восьми параллельных клиентах API обработал около 820 запросов/с с p95 12,03 мс. [Методика и ограничения](reports/benchmark.md).

## Мониторинг и Airflow

`python -m pipeline.demo` выполняет изолированное сравнение двух потоков по 3 000 записей, проверяет качество кандидата, его подключение к B и повторный запуск. Демонстрация использует подвыборку обучения и искусственно изменённую копию. Метрики этих потоков служат проверкой детектора. Итоговое качество модели измерено на отдельном тесте.

| Сценарий | Сдвиг признаков | Изменение калибровки | Сигналы качества |
|---|---:|---|---|
| [Контроль](reports/control.json) | 0 из 19 | Нет | Нет |
| [Стресс-тест](reports/shift.json) | 6 из 19 | Есть | Падение ROC AUC у A и B |

Для постоянного локального стенда после установки зависимостей запустите команды из [инструкции Airflow](docs/architecture.md#airflow). Для Kubernetes предусмотрены [Prometheus, Grafana, Loki и Alertmanager](monitoring/README.md). Конфигурация содержит три дашборда и девять правил оповещения.

## Облачное развёртывание

1. Создать приватный бакет состояния и подготовить кластер по [инструкции Terraform](infra/terraform/README.md). Поддерживаются три зоны CPU и дополнительная GPU-группа.
2. Установить контроллер Ingress, создать пространства имён, TLS и секреты по [инструкции Helm](deploy/README.md).
3. Установить [мониторинг](monitoring/README.md) и подключить [Airflow](docs/architecture.md#airflow) к тому же хранилищу.
4. Настроить окружения GitHub Actions и разрешить доставку по [описанию CI/CD](docs/ci-cd.md). При выключенной переменной DEPLOY_ENABLED проверяются сборка, контейнеры, модели, конфигурация инфраструктуры и безопасность. Публикация образов и изменение кластера отключены.

Terraform проверен на имитации провайдера, Kubernetes и мониторинг проверены рендером Helm. Платные ресурсы не создавались. Доступность узлов и квот, TLS, связь с бакетами, фактическое масштабирование и доставка оповещений в облаке требуют действующего стенда. Использовать оценки учебной модели для выдачи или отказа в кредите нельзя.
