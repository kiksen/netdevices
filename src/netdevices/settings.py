"""Settings read from environment variables and the .env file."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Login data of the device, from NETDEVICE_* variables.

    The .env file is looked up in the current directory, real environment
    variables take precedence over it.
    """

    model_config = SettingsConfigDict(
        env_prefix="NETDEVICE_", env_file=".env", extra="ignore"
    )

    host: str
    username: str
    password: SecretStr
