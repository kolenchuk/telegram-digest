from src.models.factory import ModelConfig, get_chat_model


class GroqModel:
    def get_model(self):
        return get_chat_model(ModelConfig(provider="groq"))
