import pytest

from feishu_notify.config import Settings


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        app_id="cli_test_only",
        app_secret="test-secret-only",
        api_base_url="https://feishu.invalid/open-apis",
    )
