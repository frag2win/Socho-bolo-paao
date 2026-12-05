"""Centralized, typed configuration using Pydantic v2."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr, field_validator

from app.core.exceptions import ConfigurationError

Environment = Literal["development", "test", "production"]
AGENT_ROOT = Path(__file__).resolve().parents[2]


def _resolve_agent_path(raw: str) -> Path:
    """Resolve relative paths against the agent project root."""
    p = Path(raw)
    return p if p.is_absolute() else AGENT_ROOT / p


@lru_cache(maxsize=1)
def get_kb_defaults() -> dict[str, object]:
    """Read clinic name, timezone, and default provider from kb.json (or KB_PATH)."""
    kb_env = os.getenv("KB_PATH", "").strip()
    kb_path = (
        _resolve_agent_path(kb_env)
        if kb_env
        else AGENT_ROOT / "app" / "infrastructure" / "knowledge" / "data" / "kb.json"
    )
    defaults: dict[str, object] = {
        "business_name": "Smile Dental Clinic",
        "timezone": "Asia/Kolkata",
        "default_provider": "Dr. Anil Sharma",
        "provider_names": ["Dr. Anil Sharma", "Priya Rao"],
    }
    try:
        if kb_path.exists():
            raw = json.loads(kb_path.read_text(encoding="utf-8"))
            biz = raw.get("business") or {}
            if isinstance(biz, dict):
                if biz.get("name"):
                    defaults["business_name"] = str(biz["name"])
                if biz.get("timezone"):
                    defaults["timezone"] = str(biz["timezone"])
            providers = raw.get("providers") or []
            if isinstance(providers, list):
                names = [str(p["name"]) for p in providers if isinstance(p, dict) and p.get("name")]
                if names:
                    defaults["provider_names"] = names
                    defaults["default_provider"] = names[0]
    except Exception:
        pass
    return defaults


def get_default_provider() -> str:
    """Return the configured default provider (DEFAULT_PROVIDER env or kb.json providers[0])."""
    env_provider = os.getenv("DEFAULT_PROVIDER", "").strip()
    if env_provider:
        return env_provider
    return str(get_kb_defaults()["default_provider"])


class AppSettings(BaseModel):
    """Application-level settings."""

    env: Environment = "development"
    service_name: str = "socho-bolo-pao-agent"
    log_level: str = "INFO"


class LiveKitSettings(BaseModel):
    """LiveKit connection and agent dispatch settings."""

    url: str = ""
    api_key: SecretStr = SecretStr("")
    api_secret: SecretStr = SecretStr("")
    agent_name: str = "scheduler"
    max_call_seconds: int = Field(default=300, ge=30, le=3600)

    @property
    def is_configured(self) -> bool:
        return bool(
            self.url and self.api_key.get_secret_value() and self.api_secret.get_secret_value()
        )


class VoiceProviderSettings(BaseModel):
    """LiveKit Inference STT / LLM / TTS model settings."""

    stt_model: str = "deepgram/nova-3"
    stt_language: str = "multi"
    llm_model: str = "google/gemini-2.5-flash"
    tts_model: str = "cartesia/sonic-3"
    tts_voice: str = ""
    stt_endpointing_ms: int = Field(default=2500, ge=200, le=10000)
    min_endpointing_delay: float = Field(default=2.5, ge=0.2, le=10.0)
    max_endpointing_delay: float = Field(default=6.0, ge=0.5, le=30.0)


class GoogleCalendarSettings(BaseModel):
    """Google Calendar integration settings (aligned with Smile Dental Clinic kb.json)."""

    timezone: str = "Asia/Kolkata"
    calendar_id: str = "primary"
    credentials_file: Path = Path("credentials.json")
    token_file: Path = Path("token.json")
    token_json: SecretStr = SecretStr("")
    open_hour: int = Field(default=9, ge=0, le=23)
    close_hour: int = Field(default=18, ge=1, le=24)
    saturday_open_hour: int | None = Field(default=10, ge=0, le=23)
    saturday_close_hour: int | None = Field(default=14, ge=1, le=24)
    slot_minutes: int = Field(default=30, ge=5, le=240)
    simulate_timeout: bool = False

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid IANA timezone: {value}") from exc
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


class DatabaseSettings(BaseModel):
    """Persistence settings for single-instance SQLite storage."""

    sqlite_path: Path = Path("data/socho_bolo_pao.db")
    busy_timeout_ms: int = Field(default=5000, ge=100, le=60000)


class McpSettings(BaseModel):
    """Optional MCP integration settings."""

    enabled: bool = False
    server_url: str = ""
    timeout_seconds: float = Field(default=10.0, gt=0.0, le=120.0)


class ObservabilitySettings(BaseModel):
    """Logging and correlation settings."""

    structured_logs: bool = True
    redact_sensitive: bool = True


class Settings(BaseModel):
    """Root settings object composed of logical configuration sections."""

    app: AppSettings = Field(default_factory=AppSettings)
    livekit: LiveKitSettings = Field(default_factory=LiveKitSettings)
    voice: VoiceProviderSettings = Field(default_factory=VoiceProviderSettings)
    calendar: GoogleCalendarSettings = Field(default_factory=GoogleCalendarSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    mcp: McpSettings = Field(default_factory=McpSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)

    @classmethod
    def from_env(cls, env_file: str | Path | None = ".env.local") -> Settings:
        """Load configuration from environment variables (and optional dotenv file)."""
        if env_file is not None:
            if Path(env_file).exists():
                load_dotenv(env_file, override=False)
            if env_file == ".env.local" and Path(".env").exists():
                load_dotenv(".env", override=False)

        env_raw = os.getenv("APP_ENV", "development").lower()
        if env_raw not in ("development", "test", "production"):
            env_raw = "development"

        return cls(
            app=AppSettings(
                env=env_raw,  # type: ignore[arg-type]
                service_name=os.getenv("SERVICE_NAME", "socho-bolo-pao-agent"),
                log_level=os.getenv("LOG_LEVEL", "INFO"),
            ),
            livekit=LiveKitSettings(
                url=os.getenv("LIVEKIT_URL", ""),
                api_key=SecretStr(os.getenv("LIVEKIT_API_KEY", "")),
                api_secret=SecretStr(os.getenv("LIVEKIT_API_SECRET", "")),
                agent_name=os.getenv("AGENT_NAME", "scheduler"),
                max_call_seconds=int(os.getenv("MAX_CALL_SECONDS", "300")),
            ),
            voice=VoiceProviderSettings(
                stt_model=os.getenv("STT_MODEL", "deepgram/nova-3"),
                stt_language=os.getenv("STT_LANGUAGE", "multi"),
                llm_model=os.getenv("LLM_MODEL", "google/gemini-2.5-flash"),
                tts_model=os.getenv("TTS_MODEL", "cartesia/sonic-3"),
                tts_voice=os.getenv("TTS_VOICE", ""),
                stt_endpointing_ms=int(os.getenv("STT_ENDPOINTING_MS", "2500")),
                min_endpointing_delay=float(os.getenv("MIN_ENDPOINTING_DELAY", "2.5")),
                max_endpointing_delay=float(os.getenv("MAX_ENDPOINTING_DELAY", "6.0")),
            ),
            calendar=GoogleCalendarSettings(
                timezone=os.getenv("TIMEZONE", str(get_kb_defaults()["timezone"])),
                calendar_id=os.getenv("CALENDAR_ID", "primary"),
                credentials_file=_resolve_agent_path(
                    os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
                ),
                token_file=_resolve_agent_path(os.getenv("GOOGLE_TOKEN_FILE", "token.json")),
                token_json=SecretStr(os.getenv("GOOGLE_TOKEN_JSON", "")),
                open_hour=int(os.getenv("BUSINESS_OPEN_HOUR", "9")),
                close_hour=int(os.getenv("BUSINESS_CLOSE_HOUR", "18")),
                saturday_open_hour=int(os.getenv("SATURDAY_OPEN_HOUR", "10")),
                saturday_close_hour=int(os.getenv("SATURDAY_CLOSE_HOUR", "14")),
                slot_minutes=int(os.getenv("SLOT_MINUTES", "30")),
                simulate_timeout=os.getenv("SIMULATE_CALENDAR_TIMEOUT", "false").lower()
                in ("1", "true", "yes"),
            ),
            database=DatabaseSettings(
                sqlite_path=_resolve_agent_path(
                    os.getenv("DATABASE_PATH", "data/socho_bolo_pao.db")
                ),
                busy_timeout_ms=int(os.getenv("DATABASE_BUSY_TIMEOUT_MS", "5000")),
            ),
            mcp=McpSettings(
                enabled=os.getenv("MCP_ENABLED", "false").lower() in ("1", "true", "yes"),
                server_url=os.getenv("MCP_SERVER_URL", ""),
                timeout_seconds=float(os.getenv("MCP_TIMEOUT_SECONDS", "10.0")),
            ),
            observability=ObservabilitySettings(
                structured_logs=os.getenv("STRUCTURED_LOGS", "true").lower()
                in ("1", "true", "yes"),
                redact_sensitive=os.getenv("REDACT_SENSITIVE_LOGS", "true").lower()
                in ("1", "true", "yes"),
            ),
        )

    def validate_production_secrets(self) -> None:
        """Ensure required secrets are present when running in production."""
        if self.app.env != "production":
            return
        missing: list[str] = []
        if not self.livekit.url:
            missing.append("LIVEKIT_URL")
        if not self.livekit.api_key.get_secret_value():
            missing.append("LIVEKIT_API_KEY")
        if not self.livekit.api_secret.get_secret_value():
            missing.append("LIVEKIT_API_SECRET")
        if missing:
            raise ConfigurationError(
                f"Missing required production configuration: {', '.join(missing)}"
            )
