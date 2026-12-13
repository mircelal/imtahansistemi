from pydantic import BaseModel, Field


class AIProviderInfo(BaseModel):
    id: str
    label: str
    models: list[str] = Field(default_factory=list)
    default_model: str
    default_base_url: str


class AISettingsOut(BaseModel):
    enabled: bool
    provider: str
    model: str
    base_url: str
    api_key_hint: str | None = None
    configured: bool = False
    providers: list[AIProviderInfo] = Field(default_factory=list)


class AISettingsUpdate(BaseModel):
    enabled: bool | None = None
    provider: str | None = None
    model: str | None = Field(default=None, max_length=128)
    api_key: str | None = Field(default=None, max_length=512)
    base_url: str | None = Field(default=None, max_length=512)
