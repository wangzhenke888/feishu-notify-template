"""Provider interface and optional per-template configuration."""

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from feishu_notify.config import read_json_object
from feishu_notify.errors import ConfigError


class PayloadProvider(ABC):
    @abstractmethod
    async def collect(self, context: dict) -> dict:
        """Return an object that can be rendered by the selected template."""


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    provider: str
    params: dict = Field(default_factory=dict)


def load_providers(path: Path) -> dict[str, PayloadProvider]:
    from feishu_notify.templates import TEMPLATES
    from providers import PROVIDERS

    if not path.exists():
        return {}
    data = read_json_object(path, "providers.json")
    result = {}
    for template, raw in data.items():
        if template not in TEMPLATES:
            raise ConfigError("providers.json references an unknown template")
        try:
            config = ProviderConfig.model_validate(raw)
            factory = PROVIDERS.get(config.provider)
            if factory is None:
                raise ConfigError("Unknown provider in providers.json")
            result[template] = factory(**config.params)
        except (TypeError, ValidationError):
            raise ConfigError("Invalid provider configuration") from None
    return result
