from uuid import uuid4

import boto3
from loguru import logger

from app.attachments.utils import validate_attachment
from app.core.config import settings

_s3_client = None

def get_s3_client():
    global _s3_client
    if _s3_client is None:
        key_id = settings.aws_access_key_id
        secret = settings.aws_secret_access_key
        _s3_client = boto3.client(
            's3',
            aws_access_key_id=key_id.get_secret_value() if key_id else None,
            aws_secret_access_key=secret.get_secret_value() if secret else None,
            region_name=settings.aws_default_region,
        )
    return _s3_client

def validate_and_upload_attachment(filename: str, file_data: bytes, mime_type: str) -> dict:
    """Validate the file, upload it to S3 and return its metadata."""
    magic_mime = validate_attachment(filename, file_data, mime_type)

    bucket_name = settings.aws_s3_bucket_name
    if not bucket_name:
        raise Exception("AWS_S3_BUCKET_NAME is not configured.")

    s3_client = get_s3_client()

    safe_filename = "".join([c for c in filename if c.isalpha() or c.isdigit() or c in '._-']).rstrip()
    s3_key = f"attachments/{uuid4()}_{safe_filename}"

    try:
        s3_client.put_object(
            Bucket=bucket_name,
            Key=s3_key,
            Body=file_data,
            ContentType=magic_mime
        )
    except Exception as e:
        raise Exception(f"Failed to upload to S3: {str(e)}")

    region = s3_client.meta.region_name
    s3_url = f"https://{bucket_name}.s3.{region}.amazonaws.com/{s3_key}"

    return {
        "filename": filename,
        "file_type": magic_mime,
        "size": len(file_data),
        "s3_key": s3_key,
        "s3_url": s3_url
    }

def generate_presigned_url(s3_key: str, expiration: int = 3600) -> str:
    """Temporary, signed download URL for an S3 object."""
    bucket_name = settings.aws_s3_bucket_name
    if not bucket_name or not s3_key:
        return None
        
    s3_client = get_s3_client()
    try:
        response = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket_name, 'Key': s3_key},
            ExpiresIn=expiration
        )
        return response
    except Exception as e:
        logger.error(f"Error generating presigned URL: {e}")
        return None
