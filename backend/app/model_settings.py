from __future__ import annotations

import base64
import hashlib
import os
import time
from dataclasses import dataclass
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.engine_settings import app_secret, settings
from app.judgment.jev_client import DEFAULT_JEV_MODEL, DEFAULT_JEV_URL
from app.llm.client import DEFAULT_BASE_URL, DEFAULT_MODEL

ROLES: dict[str, dict[str, Any]] = {
    "llm": {
        "model": (("LLM_MODEL", "DEEPSEEK_MODEL"), DEFAULT_MODEL),
        "base_url": (("LLM_BASE_URL", "DEEPSEEK_BASE_URL"), DEFAULT_BASE_URL),
        "api_key": ("OLLAMA_API_KEY", "DEEPSEEK_API_KEY", "NETRA_API_KEY"),
        "enabled": (("LLM_ENABLED",), "1"),
    },
    "jev": {
        "model": (("JEV_MODEL",), DEFAULT_JEV_MODEL),
        "base_url": (("JEV_URL",), DEFAULT_JEV_URL),
        "api_key": ("JEV_API_KEY",),
        "enabled": (("JEV_ENABLED",), "1"),
    },
}

OCR_ENGINES = ("vision", "rapid")
DEFAULT_OCR_ENGINE = "vision"
PREFIX = "model."


@dataclass(frozen=True)
class ModelConfig:
    role: str
    model: str
    base_url: str
    api_key: str | None
    enabled: bool
    model_source: str
    base_url_source: str
    key_source: str


def cipher() -> Fernet:
    """Build the Fernet cipher used to encrypt saved API keys.

    Returns:
        A Fernet keyed by the app secret.
    """
    digest = hashlib.sha256(app_secret(settings())).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(value: str) -> str:
    """Encrypt an API key for storage in app_settings.

    Args:
        value: The plaintext key.

    Returns:
        The Fernet token as text.
    """
    token: bytes = cipher().encrypt(value.encode())
    return token.decode()


def decrypt(value: str) -> str | None:
    """Decrypt a stored API key.

    Args:
        value: The stored token.

    Returns:
        The plaintext key, or None when the token cannot be read.
    """
    try:
        decrypted: bytes = cipher().decrypt(value.encode())
        return decrypted.decode()
    except (InvalidToken, ValueError):
        return None


def saved_values(store: Any) -> dict[str, str]:
    """Read the model settings saved in app_settings.

    Args:
        store: The engine store, or None when nothing is saved.

    Returns:
        Keys without the `model.` prefix.
    """
    if store is None or not hasattr(store, "connection"):
        return {}
    from app.ledger.repository import ensure_schema, rows

    ensure_schema(store)
    found = rows(
        store, "SELECT key, value FROM app_settings WHERE key LIKE ?", (PREFIX + "%",)
    )
    return {r["key"].removeprefix(PREFIX): r["value"] for r in found}


def _first_env(names: tuple[str, ...]) -> str:
    return next((os.environ[name] for name in names if os.environ.get(name)), "")


def resolve(store: Any, role: str) -> ModelConfig:
    """Resolve one role's model configuration: saved settings, then env, then defaults.

    Args:
        store: The engine store holding app_settings.
        role: "llm" or "jev".

    Returns:
        The effective configuration plus where each value came from.
    """
    spec = ROLES[role]
    saved = saved_values(store)

    def pick(field: str) -> tuple[str, str]:
        env_names, default = spec[field]
        if saved.get(f"{role}.{field}"):
            return saved[f"{role}.{field}"], "saved"
        env_value = _first_env(env_names)
        if env_value:
            return env_value, "env"
        return default, "default"

    model, model_source = pick("model")
    base_url, base_url_source = pick("base_url")
    enabled, _ = pick("enabled")
    key = decrypt(saved[f"{role}.api_key"]) if saved.get(f"{role}.api_key") else None
    key_source = "saved" if key else "none"
    env_key = _first_env(spec["api_key"])
    if not key and env_key:
        key, key_source = env_key, "env"
    return ModelConfig(
        role,
        model,
        base_url,
        key,
        enabled not in ("0", "false", "off"),
        model_source,
        base_url_source,
        key_source,
    )


def ocr_engine(store: Any) -> str:
    """Return the OCR engine chosen in settings, then OCR_ENGINE, then the default.

    Args:
        store: The engine store holding app_settings.

    Returns:
        "vision" or "rapid".
    """
    value = (
        saved_values(store).get("ocr.engine")
        or os.environ.get("OCR_ENGINE")
        or DEFAULT_OCR_ENGINE
    )
    return value if value in OCR_ENGINES else DEFAULT_OCR_ENGINE


def key_hint(key: str | None) -> str | None:
    """Render a saved API key as a masked hint.

    Args:
        key: The plaintext key, or None.

    Returns:
        The masked hint, or None when no key is set.
    """
    return f"•••• {key[-4:]}" if key and len(key) >= 8 else ("••••" if key else None)


def public_view(store: Any, role: str) -> dict[str, Any]:
    """Describe one role's configuration without exposing the key.

    Args:
        store: The engine store.
        role: "llm" or "jev".

    Returns:
        The settings payload used by the Settings page.
    """
    config = resolve(store, role)
    spec = ROLES[role]
    return {
        "role": role,
        "model": config.model,
        "base_url": config.base_url,
        "enabled": config.enabled,
        "model_source": config.model_source,
        "base_url_source": config.base_url_source,
        "key_source": config.key_source,
        "key_hint": key_hint(config.api_key),
        "defaults": {
            "model": _first_env(spec["model"][0]) or spec["model"][1],
            "base_url": _first_env(spec["base_url"][0]) or spec["base_url"][1],
            "has_env_key": bool(_first_env(spec["api_key"])),
        },
    }


def update(
    store: Any,
    role: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    clear_api_key: bool = False,
    enabled: bool | None = None,
) -> None:
    """Save one role's model configuration.

    Args:
        store: The engine store.
        role: "llm" or "jev".
        model: New model name; blank removes the override.
        base_url: New base URL; blank removes the override.
        api_key: New API key, encrypted before storage.
        clear_api_key: Remove the saved key instead of setting one.
        enabled: Turn the role on or off.
    """
    from app.ledger.repository import delete_settings, save_settings

    values: dict[str, str] = {}
    removed: list[str] = []
    for field, value in (("model", model), ("base_url", base_url)):
        if value is None:
            continue
        if value.strip():
            values[PREFIX + f"{role}.{field}"] = value.strip()
        else:
            removed.append(PREFIX + f"{role}.{field}")
    if enabled is not None:
        values[PREFIX + f"{role}.enabled"] = "1" if enabled else "0"
    if clear_api_key:
        removed.append(PREFIX + f"{role}.api_key")
    elif api_key and api_key.strip():
        values[PREFIX + f"{role}.api_key"] = encrypt(api_key.strip())
    if values:
        save_settings(store, values)
    if removed:
        delete_settings(store, removed)


def set_ocr_engine(store: Any, engine: str | None) -> None:
    """Save the chosen OCR engine, or clear it back to the default.

    Args:
        store: The engine store.
        engine: "vision", "rapid", or None to reset.
    """
    from app.ledger.repository import delete_settings, save_settings

    if engine in OCR_ENGINES:
        save_settings(store, {PREFIX + "ocr.engine": engine})
    else:
        delete_settings(store, [PREFIX + "ocr.engine"])


def test_connection(config: ModelConfig) -> dict[str, Any]:
    """Send one tiny request to prove the configured model answers.

    Args:
        config: The resolved role configuration.

    Returns:
        {ok, detail, model, latency_ms} without ever echoing the key.
    """
    from app.judgment.jev_client import JevClient, Question
    from app.llm.client import OllamaClient

    if not config.api_key:
        return {
            "ok": False,
            "detail": "API key belum diisi",
            "latency_ms": 0,
            "model": config.model,
        }
    started = time.perf_counter()
    try:
        if config.role == "llm":
            llm_client = OllamaClient(
                config.api_key, config.model, config.base_url, timeout=60, retries=0
            )
            result = llm_client.complete(
                [{"role": "user", "content": "Reply with the single word OK."}],
                max_tokens=400,
            )
            detail = f"jawaban: {result.text[:60] or '(kosong)'}"
        else:
            judge_client = JevClient(
                config.api_key, config.model, config.base_url, timeout=30, retries=0
            )
            judgment = judge_client.judge(
                "Ini cuma tes koneksi.",
                [
                    Question(
                        "ok",
                        "Is this text a connection test?",
                        {"yes": "it is a test", "no": "it is not a test"},
                    )
                ],
            )
            answer = judgment.answers.get("ok")
            detail = (
                f"jawaban: {answer.choice} ({answer.confidence:.2f})"
                if answer
                else "tidak ada jawaban"
            )
        return {
            "ok": True,
            "detail": detail,
            "model": config.model,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    except Exception as error:
        message = str(error).replace(config.api_key, "••••")[:300]
        return {
            "ok": False,
            "detail": f"{type(error).__name__}: {message}",
            "model": config.model,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }


def list_models(config: ModelConfig) -> list[str]:
    """List the models the provider offers for the role.

    Args:
        config: The resolved role configuration.

    Returns:
        Model names, always including the configured one.
    """
    import json
    import urllib.request

    if config.role == "jev":
        return sorted({DEFAULT_JEV_MODEL, config.model})
    if not config.api_key:
        return [config.model]
    request = urllib.request.Request(
        f"{config.base_url.rstrip('/')}/models",
        headers={"Authorization": f"Bearer {config.api_key}"},
    )
    names: set[str] = set()
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
            data = json.load(response)
        names = {
            str(item.get("id"))
            for item in data.get("data", [])
            if isinstance(item, dict) and item.get("id")
        }
    except Exception:
        names = set()
    return sorted(names | {config.model})
