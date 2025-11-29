from __future__ import annotations

import httpx
from typing import Sequence

from openai import AsyncOpenAI

from backend.models.settings import AppSettings


class LLMClient:
    def __init__(self, settings: AppSettings):
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self.api_key = settings.openai_api_key
        self._groq_api_key = getattr(settings, 'groq_api_key', None)
        self._huggingface_api_key = getattr(settings, 'huggingface_api_key', None)
        self._client: AsyncOpenAI | None = None
        self._ollama_base_url = getattr(settings, 'ollama_base_url', 'http://localhost:11434')
        
        # Initialize based on provider
        if self.provider == 'openai' and self._is_valid_api_key(self.api_key):
            self._client = AsyncOpenAI(api_key=self.api_key)
        elif self.provider == 'groq':
            # Groq can work without API key for some endpoints, but better with key
            if self._is_valid_api_key(self._groq_api_key):
                self._client = 'groq'  # Mark as enabled
            # Note: Groq free tier may have changed, so we'll try Hugging Face as default
        elif self.provider == 'huggingface':
            # Hugging Face can work without API key for public models
            # But API key gives better rate limits
            self._client = 'huggingface'  # Mark as enabled (works without key)
        elif self.provider == 'ollama':
            # Ollama doesn't need API key, just check if it's available
            self._client = 'ollama'  # Mark as enabled
    
    @staticmethod
    def _is_valid_api_key(key: str | None) -> bool:
        """Check if API key is a real key, not a placeholder."""
        if not key:
            return False
        key_lower = key.lower().strip()
        # Ignore common placeholder values
        placeholders = ['your_openai_api_key', 'your_key_here', 'your_openai_key', 'your_groq_key', 'your_huggingface_key']
        if any(key_lower == ph or key_lower.startswith(ph + '_') for ph in placeholders):
            return False
        # Real API keys are usually longer than 20 characters
        # OpenAI keys start with 'sk-', Groq keys start with 'gsk_' or 'xai-', HuggingFace tokens start with 'hf_'
        return len(key) > 20

    @property
    def enabled(self) -> bool:
        return self._client is not None

    async def generate(self, messages: Sequence[dict[str, str]], temperature: float = 0.2) -> str:
        if not self._client:
            raise RuntimeError('LLM provider is not configured')
        
        if self._client == 'groq':
            return await self._generate_groq(messages, temperature)
        elif self._client == 'huggingface':
            return await self._generate_huggingface(messages, temperature)
        elif self._client == 'ollama':
            return await self._generate_ollama(messages, temperature)
        else:
            # Use OpenAI
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=list(messages),
                temperature=temperature,
            )
            return response.choices[0].message.content.strip()
    
    async def _generate_ollama(self, messages: Sequence[dict[str, str]], temperature: float) -> str:
        """Generate response using Ollama (free, local model)."""
        # Convert messages to Ollama format
        prompt = ""
        for msg in messages:
            role = msg.get('role', 'user')
            content = msg.get('content', '')
            if role == 'system':
                prompt += f"System: {content}\n\n"
            elif role == 'user':
                prompt += f"User: {content}\n\n"
            elif role == 'assistant':
                prompt += f"Assistant: {content}\n\n"
        prompt += "Assistant:"
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self._ollama_base_url}/api/generate",
                    json={
                        "model": self.model,  # e.g., "llama3.2", "mistral", etc.
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": temperature,
                        }
                    }
                )
                response.raise_for_status()
                result = response.json()
                return result.get('response', '').strip()
            except httpx.RequestError:
                # Fallback: if Ollama not available, return a simple response
                raise RuntimeError('Ollama is not running. Please start Ollama or set up OpenAI API key.')
    
    async def _generate_groq(self, messages: Sequence[dict[str, str]], temperature: float) -> str:
        """Generate response using Groq API (free, fast, cloud-based)."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._groq_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,  # e.g., "llama-3.1-8b-instant", "mixtral-8x7b-32768"
                        "messages": list(messages),
                        "temperature": temperature,
                    }
                )
                response.raise_for_status()
                result = response.json()
                return result['choices'][0]['message']['content'].strip()
            except httpx.RequestError as e:
                raise RuntimeError(f'Groq API error: {e}')
    
    async def _generate_huggingface(self, messages: Sequence[dict[str, str]], temperature: float) -> str:
        """Generate response using Hugging Face Inference API (free, cloud-based, no API key needed)."""
        # Convert messages to a single prompt
        prompt = ""
        for msg in messages:
            role = msg.get('role', 'user')
            content = msg.get('content', '')
            if role == 'system':
                prompt += f"System: {content}\n\n"
            elif role == 'user':
                prompt += f"User: {content}\n\n"
            elif role == 'assistant':
                prompt += f"Assistant: {content}\n\n"
        prompt += "Assistant:"
        
        # Build headers (API key is optional for public models)
        headers = {"Content-Type": "application/json"}
        if self._huggingface_api_key:
            headers["Authorization"] = f"Bearer {self._huggingface_api_key}"
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                # Use the new router endpoint
                api_url = f"https://router.huggingface.co/hf-inference/models/{self.model}"
                response = await client.post(
                    api_url,
                    headers=headers,
                    json={
                        "inputs": prompt,
                        "parameters": {
                            "temperature": temperature,
                            "max_new_tokens": 300,
                            "return_full_text": False,
                        }
                    }
                )
                
                # Handle rate limiting (model might be loading)
                if response.status_code == 503:
                    # Model is loading, wait a bit and retry
                    import asyncio
                    await asyncio.sleep(5)
                    response = await client.post(
                        api_url,
                        headers=headers,
                        json={
                            "inputs": prompt,
                            "parameters": {
                                "temperature": temperature,
                                "max_new_tokens": 300,
                                "return_full_text": False,
                            }
                        }
                    )
                
                response.raise_for_status()
                result = response.json()
                
                # Hugging Face returns different formats depending on the model
                if isinstance(result, list) and len(result) > 0:
                    text = result[0].get('generated_text', '')
                    # Remove the prompt if it's included
                    if prompt in text:
                        text = text.replace(prompt, '').strip()
                    if not text:
                        raise RuntimeError("Empty response from Hugging Face")
                    return text
                elif isinstance(result, dict):
                    if 'generated_text' in result:
                        text = result['generated_text']
                        if prompt in text:
                            text = text.replace(prompt, '').strip()
                        if not text:
                            raise RuntimeError("Empty response from Hugging Face")
                        return text
                    elif 'error' in result:
                        error_msg = result.get('error', 'Unknown error')
                        raise RuntimeError(f"Hugging Face error: {error_msg}")
                    elif 'estimated_time' in result:
                        # Model is loading, wait and retry
                        import asyncio
                        wait_time = result.get('estimated_time', 10)
                        await asyncio.sleep(min(wait_time, 20))
                        raise RuntimeError("Model is loading, please try again in a moment")
                
                return str(result)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 503:
                    raise RuntimeError("Hugging Face model is loading. Please wait a moment and try again.")
                raise RuntimeError(f'Hugging Face API error: {e.response.status_code} - {e.response.text}')
            except httpx.RequestError as e:
                raise RuntimeError(f'Hugging Face API error: {e}')
