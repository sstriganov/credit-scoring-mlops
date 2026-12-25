from datetime import datetime, timedelta, timezone

from airflow.operators.bash import BashOperator

from airflow import DAG

with DAG(
    "credit_retraining",
    start_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
    schedule="0 3 * * *",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    dagrun_timeout=timedelta(hours=2),
    tags=["credit", "onnx"],
) as dag:

    def step(name):
        return BashOperator(
            task_id=name,
            bash_command=f"/opt/training/bin/python -m pipeline.jobs {name}",
            cwd="/opt/scoring",
            skip_on_exit_code=99,
            execution_timeout=timedelta(minutes=30),
        )

    step("monitor") >> step("decide") >> step("train")
