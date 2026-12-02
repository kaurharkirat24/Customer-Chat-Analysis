import os
from uuid import uuid4

import boto3
import filetype

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Allowlist configuration
ALLOWED_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg', '.csv', '.txt'}
ALLOWED_MIME_TYPES = {
    'application/pdf',
    'image/png',
    'image/jpeg',
    'text/csv',
    'text/plain'
}
MAX_FILE_SIZE_MB = 10
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

class SecurityValidationException(Exception):
    pass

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
    """
    Validates the attachment for size, extension, and magic bytes.
    If valid, uploads to S3 and returns metadata.
    Raises SecurityValidationException if invalid.
    """
    # 1. Size Validation
    if len(file_data) > MAX_FILE_SIZE_BYTES:
        raise SecurityValidationException(f"File size exceeds {MAX_FILE_SIZE_MB}MB limit.")

    # 2. Extension Validation
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise SecurityValidationException(f"File extension '{ext}' is not allowed.")

    # 3. Mime Type Validation (Basic)
    if mime_type not in ALLOWED_MIME_TYPES:
        raise SecurityValidationException(f"MIME type '{mime_type}' is not allowed.")

    # 4. Magic Bytes Validation
    # Use filetype which is pure python and works flawlessly on Windows
    kind = filetype.guess(file_data[:2048])
    
    # Note: text files (like csv, txt) often don't have standard magic bytes
    # So if kind is None but it's a known text extension, we can allow it, OR we just strictly enforce.
    # Actually, filetype returns None for plain text/CSV. So we need to handle that.
    if kind is None:
        if ext not in ['.csv', '.txt']:
             raise SecurityValidationException("Unable to determine file type from magic bytes.")
        magic_mime = mime_type # Trust the mime_type for plain text files as they have no headers
    else:
        magic_mime = kind.mime
        if magic_mime not in ALLOWED_MIME_TYPES:
            raise SecurityValidationException(f"Detected MIME type '{magic_mime}' does not match allowed types.")

    # Upload to S3
    bucket_name = settings.aws_s3_bucket_name
    if not bucket_name:
        raise Exception("AWS_S3_BUCKET_NAME is not configured.")

    s3_client = get_s3_client()

    # Generate unique key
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
    """
    Generate a presigned URL for secure, temporary access to an S3 object.
    """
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
        logger.error("Error generating presigned URL: %s", e)
        return None
