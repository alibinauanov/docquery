import mimetypes
from datetime import timedelta, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from app.core.settings import settings


class S3Storage:
    def __init__(self) -> None:
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        self.bucket = settings.s3_bucket
        self._bucket_checked = False

    def _ensure_bucket(self) -> None:
        """
        Lazily ensure the target bucket exists. Avoids failing at import time if MinIO isn't ready yet.
        """
        if self._bucket_checked:
            return
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"404", "NoSuchBucket", "NotFound"}:
                self.client.create_bucket(Bucket=self.bucket)
            else:
                raise
        self._bucket_checked = True

    def presign_upload(self, object_key: str, content_type: str, expires_in: int = 3600) -> dict:
        """
        Generate a presigned POST so the frontend can upload directly to S3/MinIO.
        """
        self._ensure_bucket()
        fields = {"Content-Type": content_type}
        conditions = [["starts-with", "$Content-Type", content_type.split(";")[0]]]
        return self.client.generate_presigned_post(
            Bucket=self.bucket,
            Key=object_key,
            Fields=fields,
            Conditions=conditions,
            ExpiresIn=expires_in,
        )

    def presign_download(self, object_key: str, expires_in: int = 3600) -> str:
        self._ensure_bucket()
        return self.client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    def object_key(self, document_id: str, filename: str) -> str:
        import os

        safe_name = os.path.basename(filename or "file").replace(" ", "_")
        return f"documents/{document_id}/{safe_name}"

    def upload_bytes(self, data: bytes, object_key: str, content_type: str) -> None:
        self._ensure_bucket()
        fileobj = BytesIO(data)
        self.client.upload_fileobj(
            Fileobj=fileobj,
            Bucket=self.bucket,
            Key=object_key,
            ExtraArgs={"ContentType": content_type},
        )

    def download_bytes(self, object_key: str) -> bytes | None:
        self._ensure_bucket()
        try:
            res = self.client.get_object(Bucket=self.bucket, Key=object_key)
            return res["Body"].read()
        except ClientError:
            return None


class LocalStorage:
    """
    Simple filesystem-backed storage so uploads work even when MinIO/S3 is unavailable.
    """

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or settings.local_storage_path or "./data/uploads")
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, object_key: str) -> Path:
        path = self.root / object_key
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def presign_upload(self, object_key: str, content_type: str, expires_in: int = 3600) -> dict:
        # Presigned responses are not used by the current UI; return a placeholder
        return {"url": str(self._path(object_key)), "fields": {}, "headers": {"x-local": "1"}, "expires": expires_in}

    def presign_download(self, object_key: str, expires_in: int = 3600) -> str:
        return str(self._path(object_key))

    def object_key(self, document_id: str, filename: str) -> str:
        safe_name = Path(filename or "file").name.replace(" ", "_")
        return f"documents/{document_id}/{safe_name}"

    def upload_bytes(self, data: bytes, object_key: str, content_type: str) -> None:
        self._path(object_key).write_bytes(data)

    def download_bytes(self, object_key: str) -> bytes | None:
        path = self._path(object_key)
        return path.read_bytes() if path.exists() else None


class ResilientStorage:
    """
    Prefer S3/MinIO but transparently fall back to the filesystem when unavailable.
    """

    def __init__(self) -> None:
        self.primary: S3Storage | None = None
        if settings.s3_endpoint and not settings.local_dev_mode:
            try:
                self.primary = S3Storage()
            except Exception:
                self.primary = None
        self.fallback = LocalStorage()

    def _exec(self, method: str, *args: Any, **kwargs: Any) -> Any:
        if self.primary:
            try:
                return getattr(self.primary, method)(*args, **kwargs)
            except Exception:
                # Drop back to local storage if MinIO is down
                self.primary = None
        return getattr(self.fallback, method)(*args, **kwargs)

    def presign_upload(self, object_key: str, content_type: str, expires_in: int = 3600) -> dict:
        return self._exec("presign_upload", object_key, content_type, expires_in)

    def presign_download(self, object_key: str, expires_in: int = 3600) -> str:
        return self._exec("presign_download", object_key, expires_in)

    def object_key(self, document_id: str, filename: str) -> str:
        return self._exec("object_key", document_id, filename)

    def upload_bytes(self, data: bytes, object_key: str, content_type: str) -> None:
        return self._exec("upload_bytes", data, object_key, content_type)

    def download_bytes(self, object_key: str) -> bytes | None:
        return self._exec("download_bytes", object_key)


storage = ResilientStorage()
