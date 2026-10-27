"""Build the /api/meta payload describing available run options."""

from __future__ import annotations

import os

from cli.models import AnalystType
from cli.utils import _llm_provider_table
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients.api_key_env import PROVIDER_API_KEY_ENV
from tradingagents.llm_clients.model_catalog import get_model_options
from tradingagents.llm_clients.openai_client import OPENAI_COMPATIBLE_PROVIDERS

# Dual-region providers the CLI reaches via a secondary "region" prompt; the web
# surfaces them as explicit entries so the user can pick the endpoint directly.
_REGIONAL_PROVIDERS = [
    ("Qwen (China)", "qwen-cn", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    ("GLM (China · BigModel)", "glm-cn", "https://open.bigmodel.cn/api/paas/v4/"),
    ("MiniMax (China)", "minimax-cn", "https://api.minimaxi.com/v1"),
]


def _provider_rows() -> list[tuple[str, str, str | None]]:
    """(label, key, default_url) for every provider the form should offer."""
    return _llm_provider_table() + _REGIONAL_PROVIDERS


def _key_info(provider: str) -> dict:
    env = PROVIDER_API_KEY_ENV.get(provider)
    spec = OPENAI_COMPATIBLE_PROVIDERS.get(provider)
    key_optional = bool(spec is not None and spec.key_optional)
    present = None if (env is None or key_optional) else bool(os.environ.get(env))
    return {
        "key_env": env,
        "key_optional": key_optional or env is None,
        "key_present": present,
    }


def _models(provider: str) -> dict:
    try:
        quick = get_model_options(provider, "quick")
    except Exception:
        quick = []
    try:
        deep = get_model_options(provider, "deep")
    except Exception:
        deep = []
    return {
        "quick": [{"label": label, "value": value} for label, value in quick],
        "deep": [{"label": label, "value": value} for label, value in deep],
    }


def build_meta() -> dict:
    providers = []
    models = {}
    for label, key, url in _provider_rows():
        providers.append({"key": key, "label": label, "default_url": url, **_key_info(key)})
        models[key] = _models(key)

    return {
        "providers": providers,
        "models": models,
        "analysts": [
            {"key": AnalystType.MARKET.value, "label": "Market Analyst"},
            {"key": AnalystType.SOCIAL.value, "label": "Sentiment Analyst"},
            {"key": AnalystType.NEWS.value, "label": "News Analyst"},
            {"key": AnalystType.FUNDAMENTALS.value, "label": "Fundamentals Analyst"},
        ],
        "languages": [
            "English", "Chinese", "Japanese", "Korean", "Spanish",
            "French", "German", "Russian", "Arabic", "Portuguese", "Hindi",
        ],
        "depth_options": [
            {"label": "Shallow", "value": 1},
            {"label": "Medium", "value": 3},
            {"label": "Deep", "value": 5},
        ],
        "defaults": {
            "llm_provider": DEFAULT_CONFIG["llm_provider"],
            "quick_think_llm": DEFAULT_CONFIG["quick_think_llm"],
            "deep_think_llm": DEFAULT_CONFIG["deep_think_llm"],
            "output_language": DEFAULT_CONFIG["output_language"],
            "analysts": ["market", "social", "news", "fundamentals"],
            "research_depth": DEFAULT_CONFIG["max_debate_rounds"],
        },
    }
