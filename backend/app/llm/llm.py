import os
import json
import tempfile
import time
from abc import ABC, abstractmethod
from functools import lru_cache

from google import genai
from loguru import logger

from app.attachments.storage import get_s3_client
from app.core.config import settings
from app.llm.models import ExtractionResult
from app.llm.prompts import (
    EXTRACTION_SYSTEM_PROMPT,
    REVIEW_DRAFT_SYSTEM_PROMPT,
    build_extraction_prompt,
    build_review_draft_prompt,
)

MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2

def _retry(fn, description: str):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return fn()
        except Exception as e:
            if attempt == MAX_RETRIES:
                logger.error(f"{description} failed after {MAX_RETRIES} attempts: {e}")
                raise
            wait = RETRY_BACKOFF_BASE ** attempt
            logger.warning(f"{description} attempt {attempt}/{MAX_RETRIES} failed: {e}. Retrying in {wait}s")
            time.sleep(wait)


class LLMProvider(ABC):
    @abstractmethod
    def extract_intent_and_sentiment(self, text: str, attachments: list = None) -> ExtractionResult:
        pass

    @abstractmethod
    def draft_reply(self, text: str, intent: str, sentiment: str) -> str:
        pass

class GeminiProvider(LLMProvider):
    def __init__(self):
        self.model = settings.gemini_model
        self.client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())

    def extract_intent_and_sentiment(self, text: str, attachments: list = None) -> ExtractionResult:
        uploaded_files = []
        if attachments and settings.storage_enabled:
            s3_client = get_s3_client()
            bucket_name = settings.aws_s3_bucket_name
            
            for att in attachments:
                s3_key = att.get("s3_key")
                if s3_key and bucket_name:
                    tmp_path = None
                    try:
                        suffix = os.path.splitext(att.get("filename", ""))[1]
                        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp_file:
                            tmp_path = tmp_file.name
                            
                        s3_client.download_file(bucket_name, s3_key, tmp_path)
                        
                        gemini_file = self.client.files.upload(file=tmp_path, mime_type=att.get("file_type"))
                        uploaded_files.append(gemini_file)
                    except Exception as e:
                        logger.warning(f"Failed to process attachment for Gemini: {e}")
                    finally:
                        if tmp_path and os.path.exists(tmp_path):
                            try:
                                os.remove(tmp_path)
                            except Exception as e:
                                logger.warning(f"Failed to clean up temp file {tmp_path}: {e}")
        
        prompt = build_extraction_prompt(text)
        
        contents = [prompt]
        if uploaded_files:
            contents.extend(uploaded_files)
            
        def _call():
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=genai.types.GenerateContentConfig(
                    system_instruction=EXTRACTION_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                )
            )
            cleaned = response.text.strip().strip('```json').strip('```')
            return ExtractionResult.model_validate(json.loads(cleaned))

        return _retry(_call, "Intent extraction")

    def draft_reply(self, text: str, intent: str, sentiment: str) -> str:
        def _call():
            response = self.client.models.generate_content(
                model=self.model,
                contents=build_review_draft_prompt(text, intent, sentiment),
                config=genai.types.GenerateContentConfig(
                    system_instruction=REVIEW_DRAFT_SYSTEM_PROMPT,
                ),
            )
            return response.text.strip()

        return _retry(_call, "Draft reply")

@lru_cache
def get_llm() -> LLMProvider:
    return GeminiProvider()
