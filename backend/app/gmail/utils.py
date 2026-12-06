import base64

from loguru import logger


def parse_sender(sender: str) -> tuple[str, str]:
    """Split a From header like 'Jane Doe <jane@x.com>' into (email, name)."""
    if "<" in sender and ">" in sender:
        email = sender.split("<")[1].split(">")[0]
    else:
        email = sender
    return email, sender.split("<")[0].strip()


def extract_parts(service, message_id: str, parts: list, body_text: str = "", extracted_attachments: list | None = None):
    """Walk MIME parts, returning the plain-text body and downloaded attachments."""
    if extracted_attachments is None:
        extracted_attachments = []
    for part in parts:
        mime_type = part.get('mimeType')
        filename = part.get('filename')

        if 'parts' in part:
            body_text, extracted_attachments = extract_parts(service, message_id, part['parts'], body_text, extracted_attachments)

        if mime_type == 'text/plain' and not filename:
            data = part['body'].get('data')
            if data:
                body_text += base64.urlsafe_b64decode(data).decode('utf-8') + "\n"
        elif filename:
            attachment_id = part['body'].get('attachmentId')
            if attachment_id:
                try:
                    attachment_obj = service.users().messages().attachments().get(
                        userId='me', messageId=message_id, id=attachment_id
                    ).execute()
                    data = attachment_obj.get('data')
                    if data:
                        file_data = base64.urlsafe_b64decode(data)
                        extracted_attachments.append({
                            "filename": filename,
                            "mime_type": mime_type,
                            "file_data": file_data
                        })
                except Exception as e:
                    logger.error(f"Error fetching attachment {filename}: {e}")
    return body_text, extracted_attachments
