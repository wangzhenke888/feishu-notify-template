"""Register product-specific payload provider classes here."""

from feishu_notify.provider import PayloadProvider
from providers.example_provider import ExampleProvider

PROVIDERS: dict[str, type[PayloadProvider]] = {"example": ExampleProvider}
