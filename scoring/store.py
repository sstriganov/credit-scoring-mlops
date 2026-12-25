import json
import os
import tempfile
from pathlib import Path


class Store:
    def __init__(self):
        self.bucket = os.getenv("STORE_BUCKET")
        self.prefix = os.getenv("STORE_PREFIX", "local").strip("/")
        self.root = Path(os.getenv("STORE_DIR", "runtime")) / self.prefix
        if self.bucket:
            import boto3
            from botocore.config import Config

            self.client = boto3.client(
                "s3",
                endpoint_url=os.getenv("AWS_ENDPOINT_URL", "https://storage.yandexcloud.net"),
                region_name=os.getenv("AWS_DEFAULT_REGION", "ru-central1"),
                config=Config(connect_timeout=3, read_timeout=10, retries={"max_attempts": 2}),
            )

    def read(self, key):
        if self.bucket:
            try:
                reply = self.client.get_object(Bucket=self.bucket, Key=f"{self.prefix}/{key}")
            except self.client.exceptions.NoSuchKey as error:
                raise FileNotFoundError(key) from error
            return reply["Body"].read()
        return (self.root / key).read_bytes()

    def write(self, key, data):
        if self.bucket:
            self.client.put_object(Bucket=self.bucket, Key=f"{self.prefix}/{key}", Body=data)
            return
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            handle.write(data)
        Path(handle.name).replace(path)

    def json(self, key, default=None):
        try:
            return json.loads(self.read(key))
        except FileNotFoundError:
            if default is None:
                raise
            return default

    def save(self, key, obj):
        self.write(key, json.dumps(obj, indent=2, allow_nan=False).encode())
