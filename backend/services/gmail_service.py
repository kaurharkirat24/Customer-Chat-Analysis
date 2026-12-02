import os
import base64
from email.message import EmailMessage
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

SCOPES = ['https://www.googleapis.com/auth/gmail.modify']

def get_gmail_service():
    """Initializes and returns the Gmail API service object."""
    token_path = settings.gmail_token_path

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            raise Exception("Gmail token is invalid or missing. Run `python -m scripts.setup_gmail_auth` from the backend folder.")
            
    return build('gmail', 'v1', credentials=creds)

def _system_address(service) -> str:
    """The mailbox we send from. Configured explicitly, or read from the Gmail profile."""
    if settings.system_email_address:
        return settings.system_email_address.lower()
    return service.users().getProfile(userId='me').execute()['emailAddress'].lower()


def fetch_unread_emails():
    """Fetches unread emails from the inbox and marks them as read."""
    service = get_gmail_service()
    try:
        system_address = _system_address(service)
        # Get unread messages in INBOX
        results = service.users().messages().list(userId='me', labelIds=['INBOX', 'UNREAD']).execute()
        messages = results.get('messages', [])
        
        parsed_emails = []
        for msg in messages:
            msg_data = service.users().messages().get(userId='me', id=msg['id'], format='full').execute()
            
            # Extract headers (From, Subject)
            headers = msg_data['payload'].get('headers', [])
            sender = next((h['value'] for h in headers if h['name'] == 'From'), "Unknown")
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), "No Subject")
            
            # Helper to recursively extract body and attachments
            def extract_parts(parts, body_text="", extracted_attachments=None):
                if extracted_attachments is None:
                    extracted_attachments = []
                for part in parts:
                    mime_type = part.get('mimeType')
                    filename = part.get('filename')
                    
                    # Nested parts (e.g., multipart/alternative)
                    if 'parts' in part:
                        body_text, extracted_attachments = extract_parts(part['parts'], body_text, extracted_attachments)
                    
                    if mime_type == 'text/plain' and not filename:
                        data = part['body'].get('data')
                        if data:
                            body_text += base64.urlsafe_b64decode(data).decode('utf-8') + "\n"
                    elif filename:
                        attachment_id = part['body'].get('attachmentId')
                        if attachment_id:
                            try:
                                attachment_obj = service.users().messages().attachments().get(
                                    userId='me', messageId=msg['id'], id=attachment_id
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
                                logger.error("Error fetching attachment %s: %s", filename, e)
                return body_text, extracted_attachments

            body = ""
            raw_attachments = []
            
            if 'parts' in msg_data['payload']:
                body, raw_attachments = extract_parts(msg_data['payload']['parts'])
            else:
                data = msg_data['payload']['body'].get('data')
                if data:
                    body = base64.urlsafe_b64decode(data).decode('utf-8')
                    
            from services.security_service import validate_and_upload_attachment, SecurityValidationException
            
            processed_attachments = []
            if raw_attachments and not settings.storage_enabled:
                logger.warning(
                    "Attachment storage not configured; skipping %d attachment(s) on message %s",
                    len(raw_attachments), msg['id'],
                )
                raw_attachments = []
            for att in raw_attachments:
                try:
                    meta = validate_and_upload_attachment(att['filename'], att['file_data'], att['mime_type'])
                    processed_attachments.append(meta)
                except SecurityValidationException as e:
                    logger.warning("Attachment %s failed security validation: %s", att['filename'], e)
                except Exception as e:
                    logger.error("Attachment %s failed to upload: %s", att['filename'], e)

            # Mark as read (remove UNREAD label)
            service.users().messages().modify(
                userId='me', id=msg['id'],
                body={'removeLabelIds': ['UNREAD']}
            ).execute()
            
            # Prevent infinite loops: ignore emails sent by our own system account
            if system_address in sender.lower():
                logger.info("Skipping email from our own mailbox to prevent a reply loop: %s", subject)
                continue

            parsed_emails.append({
                "id": msg['id'],
                "sender": sender,
                "subject": subject,
                "body": body.strip(),
                "attachments": processed_attachments
            })
            
        return parsed_emails
    except HttpError as error:
        logger.error("An error occurred fetching emails: %s", error)
        return []

def send_email(to_address: str, subject: str, content: str, attachments: list = None):
    """Sends an email using the Gmail API, optionally with attachments (list of file paths)."""
    service = get_gmail_service()
    try:
        message = EmailMessage()
        message.set_content(content)
        message['To'] = to_address
        message['From'] = 'me'  # Gmail API automatically uses the authenticated user's address
        message['Subject'] = subject

        if attachments:
            import mimetypes
            for attachment_path in attachments:
                if os.path.exists(attachment_path):
                    mime_type, _ = mimetypes.guess_type(attachment_path)
                    mime_type = mime_type or 'application/octet-stream'
                    maintype, subtype = mime_type.split('/', 1)
                    
                    with open(attachment_path, 'rb') as fp:
                        file_data = fp.read()
                        
                    filename = os.path.basename(attachment_path)
                    message.add_attachment(file_data, maintype=maintype, subtype=subtype, filename=filename)

        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        create_message = {'raw': encoded_message}

        send_message = service.users().messages().send(userId="me", body=create_message).execute()
        return send_message
    except HttpError as error:
        logger.error("An error occurred sending email: %s", error)
        return None
