from src.models.factory import ModelConfig, get_chat_model


class GoogleModel:
    def get_model(self):
        return get_chat_model(ModelConfig(provider="google"))
