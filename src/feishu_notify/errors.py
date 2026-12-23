"""Exceptions with deliberately safe, fixed diagnostic messages."""


class ConfigError(ValueError):
    """Invalid configuration or input. Messages must omit sensitive values."""


class FeishuClientError(RuntimeError):
    def __init__(
        self,
        message: str = "Feishu request failed",
        *,
        status_code: int | None = None,
        error_code: int | None = None,
        retryable: bool = False,
        retry_after: float = 0,
    ) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable
        self.retry_after = retry_after
        super().__init__(message)
