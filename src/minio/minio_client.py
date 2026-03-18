import io
import mimetypes
import uuid
from datetime import timedelta

import aiohttp

from fastapi import HTTPException, status

from miniopy_async import Minio
from miniopy_async.error import S3Error

from src.config import settings


class MinIOClient:
    def __init__(
            self,
            endpoint: str = settings.MINIO_ENDPOINT,
            access_key: str = settings.MINIO_ACCESS_KEY,
            secret_key: str = settings.MINIO_SECRET_KEY,
            secure: bool = False
    ) -> None:
        """
        Initialize MinIO client with connection parameters.

        Args:
            endpoint (str): MinIO server endpoint
            (e.g., 'minio.example.com:9000')
            access_key (str): Access key for MinIO
            secret_key (str): Secret key for MinIO
            secure (bool): Use HTTPS if True, HTTP if False
        """
        self.local_endpoint = endpoint
        self.web_endpoint = settings.WEB_MINIO_ENDPOINT
        self.client = Minio(
            endpoint=endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure
        )

    async def _ensure_bucket_exists(self, bucket: str) -> None:
        """Ensure the specified bucket exists"""
        bucket_exists = await self.client.bucket_exists(bucket)
        if not bucket_exists:
            await self.client.make_bucket(bucket)

    async def put(
            self,
            bucket: str,
            file_data: io.BytesIO,
            file_name: str
    ) -> str:
        """
        Upload a file to MinIO using the provided file name.

        Args:
            bucket (str): Bucket name
            file_data (bytes or file-like object): File content to upload
            file_name (str): File name to use in MinIO

        Returns:
            str: ID of the uploaded file (bucket:filename format)
        """
        if not file_name:
            file_name = f"file_{str(uuid.uuid4())}"

        await self._ensure_bucket_exists(bucket)

        if isinstance(file_data, bytes):
            file_data = io.BytesIO(file_data)

        # Get file size
        file_data.seek(0, io.SEEK_END)
        file_size = file_data.tell()
        file_data.seek(0)

        content_type = mimetypes.guess_type(file_name)[0]
        if not content_type:
            if file_name.endswith('.xlsx'):
                content_type = ('application/vnd.openxmlformats-'
                                'officedocument.spreadsheetml.sheet')
            elif file_name.endswith('.xls'):
                content_type = 'application/vnd.ms-excel'
            else:
                content_type = 'application/octet-stream'

        await self.client.put_object(
            bucket_name=bucket,
            object_name=file_name,
            data=file_data,
            length=file_size,
            content_type=content_type
        )

        file_id = f"{bucket}:{file_name}"
        return file_id

    async def get(self, file_id: str) -> io.BytesIO:
        """
        Retrieve a file from MinIO by its ID.

        Args:
            file_id (str): ID of the file to retrieve (bucket:filename format)

        Returns:
            io.BytesIO: BytesIO object containing file data
        """
        try:
            parts = file_id.split(':', 1)
            if len(parts) != 2:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Неверный формат ID файла. "
                           "Ожидается: 'bucket:filename'"
                )

            bucket, object_name = parts

            async with aiohttp.ClientSession() as session:
                response = await self.client.get_object(
                    bucket_name=bucket,
                    object_name=object_name,
                    session=session
                )

                data = await response.read()

                return io.BytesIO(data)

        except S3Error as e:
            if e.code == 'NoSuchKey':
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Файл '{object_name}' не найден "
                           f"в бакете '{bucket}'"
                )
            elif e.code == 'NoSuchBucket':
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Бакет '{bucket}' не существует"
                )
            raise

    async def remove(self, file_id: str) -> None:
        """
        Remove a file from MinIO by its ID.

        Args:
            file_id (str): ID of the file to remove (bucket:filename format)

        Raises:
            HTTPException: If the file ID format is invalid or deletion fails.
        """
        try:
            # Split the file_id into bucket and object_name
            parts = file_id.split(':', 1)
            if len(parts) != 2:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid file ID format. Expected 'bucket:name'."
                )

            bucket, object_name = parts

            # Remove the object from MinIO
            await self.client.remove_object(
                bucket_name=bucket,
                object_name=object_name
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to remove file: {str(e)}"
            )

    async def put_presign_links(
            self,
            bucket: str,
            path: str,
            photo_names: list[str],
            expires: int = 3600
    ) -> list[str]:
        links = []
        for name in photo_names:
            object_name = f'{path}/{name}'
            link = await self.client.presigned_put_object(
                bucket_name=bucket,
                object_name=object_name,
                expires=timedelta(seconds=expires)
            )
            link = link.replace(
                f'http://{self.local_endpoint}',
                self.web_endpoint
            )
            links.append(link)
        return links

    async def get_presign_links(
            self,
            bucket: str,
            path: str,
            expires: int = 3600
    ) -> list[str]:
        links = []
        photos = await self.client.list_objects(
            bucket_name=bucket,
            prefix=path,
            recursive=True
        )
        for photo in photos:
            link = await self.client.presigned_get_object(
                bucket_name=bucket,
                object_name=photo.object_name,
                expires=timedelta(seconds=expires)
            )
            link = link.replace(
                f'http://{self.local_endpoint}',
                self.web_endpoint
            )
            links.append(link)
        return links

    async def delete_minio_photo(self, bucket: str, path: str) -> None:
        objects = await self.client.list_objects(
            bucket_name=bucket,
            prefix=path
        )
        for obj in objects:
            await self.remove(f'{bucket}:{path}/{obj.object_name}')


minio_client = MinIOClient()
