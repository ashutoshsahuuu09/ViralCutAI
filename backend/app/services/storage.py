import hashlib
import hmac
import shutil
import time
from pathlib import Path, PurePosixPath
from urllib.parse import urlencode

import boto3
from botocore.config import Config
from fastapi import HTTPException

from app.core.config import Settings


class LocalFileStorage:
    def __init__(self, directory: str):
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        relative = PurePosixPath(key)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Invalid local storage key")
        path = self.root.joinpath(*relative.parts).resolve()
        if path != self.root and self.root not in path.parents:
            raise ValueError("Storage key escapes the configured local directory")
        return path

    def upload_file(self, filename: str, bucket: str, key: str, ExtraArgs: dict | None = None) -> None:
        destination = self.path_for(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(filename, destination)

    def download_file(self, bucket: str, key: str, filename: str) -> None:
        source = self.path_for(key)
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, filename)

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.path_for(Key).unlink(missing_ok=True)


def storage_client(settings: Settings):
    if settings.storage_backend == "local":
        return LocalFileStorage(settings.local_storage_directory)
    return s3_client(settings)


def s3_client(settings: Settings):
    if not settings.s3_bucket:
        raise HTTPException(status_code=503, detail="Video storage is not configured. Set S3_BUCKET and AWS credentials.")
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key.get_secret_value() if settings.aws_secret_access_key else None,
        config=Config(signature_version="s3v4"),
    )


def local_file_url(base_url: str, path: str, resource_id: str, user_id: str, settings: Settings) -> str:
    expires = int(time.time()) + 900
    message = f"{path}|{resource_id}|{user_id}|{expires}".encode()
    signature = hmac.new(settings.jwt_secret.get_secret_value().encode(), message, hashlib.sha256).hexdigest()
    return f"{base_url.rstrip('/')}{path}?{urlencode({'expires': expires, 'signature': signature})}"


def verify_local_file_signature(
    path: str, resource_id: str, user_id: str, expires: int, signature: str, settings: Settings,
) -> bool:
    if expires < int(time.time()):
        return False
    message = f"{path}|{resource_id}|{user_id}|{expires}".encode()
    expected = hmac.new(settings.jwt_secret.get_secret_value().encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
