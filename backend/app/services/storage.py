from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from minio import Minio
from minio.deleteobjects import DeleteObject

from app.config import get_settings

settings = get_settings()


@dataclass
class StoredObject:
    name: str
    size: int


class StorageService:
    def __init__(self) -> None:
        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_root_user,
            secret_key=settings.minio_root_password,
            secure=settings.minio_secure,
        )

    def ensure_bucket(self, bucket: str) -> None:
        if not self.client.bucket_exists(bucket):
            self.client.make_bucket(bucket)

    def upload_bytes(self, bucket: str, object_name: str, data: bytes, content_type: str) -> str:
        self.ensure_bucket(bucket)
        self.client.put_object(
            bucket_name=bucket,
            object_name=object_name,
            data=BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return object_name

    def get_bytes(self, bucket: str, object_name: str) -> bytes:
        response = self.client.get_object(bucket, object_name)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def list_object_names(self, bucket: str, prefix: str) -> list[str]:
        return [o.name for o in self.list_objects(bucket, prefix)]

    def list_objects(self, bucket: str, prefix: str) -> list[StoredObject]:
        out: list[StoredObject] = []
        for obj in self.client.list_objects(bucket_name=bucket, prefix=prefix, recursive=True):
            if not obj.object_name or obj.is_dir:
                continue
            out.append(StoredObject(name=obj.object_name, size=int(obj.size or 0)))
        return out

    def delete_object(self, bucket: str, object_name: str) -> None:
        self.client.remove_object(bucket, object_name)

    def delete_prefix(self, bucket: str, prefix: str) -> int:
        """Delete all objects under prefix. Returns number of deleted objects."""
        names = self.list_object_names(bucket, prefix)
        if not names:
            return 0
        errors = self.client.remove_objects(bucket, [DeleteObject(n) for n in names])
        err_count = 0
        for _err in errors:
            err_count += 1
        return max(0, len(names) - err_count)
