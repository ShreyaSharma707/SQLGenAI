from groq import Groq
from groq import APIError, RateLimitError
import os
import logging

_logger = logging.getLogger(__name__)


class AIServiceError(Exception):
    pass


class AIService:
    _instance = None
    _client = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._client = None
        return cls._instance

    def __init__(self):
        if self._client is None:
            api_key = os.getenv("GROQ_API_KEY")
            if not api_key:
                return
            self._client = Groq(api_key=api_key)
            self._model = "llama-3.1-8b-instant"

    def generate(self, prompt):
        if self._client is None:
            raise AIServiceError("GROQ_API_KEY not configured")

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=2000
            )
            return response.choices[0].message.content
        except RateLimitError as e:
            _logger.error("Rate limit exceeded")
            raise AIServiceError("Rate limit exceeded. Please try again later.")
        except APIError as e:
            _logger.error(f"API error: {e}")
            raise AIServiceError(f"API error: {str(e)}")
        except Exception as e:
            _logger.error(f"Unexpected error: {e}")
            raise AIServiceError("Failed to generate response")