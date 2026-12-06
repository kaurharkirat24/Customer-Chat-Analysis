import os

import filetype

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


def validate_attachment(filename: str, file_data: bytes, mime_type: str) -> str:
    """Check size, extension, MIME type and magic bytes; return the detected MIME type.
    Raises SecurityValidationException if the file is rejected."""
    if len(file_data) > MAX_FILE_SIZE_BYTES:
        raise SecurityValidationException(f"File size exceeds {MAX_FILE_SIZE_MB}MB limit.")

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise SecurityValidationException(f"File extension '{ext}' is not allowed.")

    if mime_type not in ALLOWED_MIME_TYPES:
        raise SecurityValidationException(f"MIME type '{mime_type}' is not allowed.")

    kind = filetype.guess(file_data[:2048])
    
    # Plain text has no magic bytes, so .csv/.txt fall back to the declared MIME type.
    if kind is None:
        if ext not in ['.csv', '.txt']:
             raise SecurityValidationException("Unable to determine file type from magic bytes.")
        magic_mime = mime_type
    else:
        magic_mime = kind.mime
        if magic_mime not in ALLOWED_MIME_TYPES:
            raise SecurityValidationException(f"Detected MIME type '{magic_mime}' does not match allowed types.")

    return magic_mime
