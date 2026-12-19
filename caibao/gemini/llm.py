from core.providers.llm.openai.openai import LLMProvider as OpenAIProvider
from gemini import api


class LLMProvider(OpenAIProvider):
    def __init__(self, config):
        super().__init__({**config, "base_url": api.ROOT + "/openai/", "api_key": api.key()})
