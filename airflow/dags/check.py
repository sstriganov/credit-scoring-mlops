import subprocess
from pathlib import Path

if __name__ == "__main__":
    from airflow.models import DagBag

    bag = DagBag(dag_folder=str(Path(__file__).with_name("credit.py")), include_examples=False)
    assert not bag.import_errors, bag.import_errors
    graph = bag.dags["credit_retraining"]
    assert graph.get_task("decide").upstream_task_ids == {"monitor"}
    assert graph.get_task("train").upstream_task_ids == {"decide"}
    subprocess.run(
        ["/opt/training/bin/python", "-m", "pipeline.jobs", "--help"],
        cwd="/opt/scoring",
        check=True,
    )
    print("credit_retraining OK")
