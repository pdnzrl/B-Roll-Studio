# -*- coding: utf-8 -*-
"""Conexão com Gemini, OpenAI e Claude, geração de termos e leitura de roteiros.

Recursos:
- Identificação automática do PROVEDOR e do MODELO a partir da chave de API.
- Lista de modelos atualizada em tempo real a partir da API oficial do provedor
  (nada de lista pré-pronta; modelos novos aparecem automaticamente).
- Teste de conexão robusto (nunca derruba o app).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import APP_VERSION

PROVIDERS = ("gemini", "openai", "claude")

PROVIDER_LABEL_KEY = {
    "gemini": "provider_gemini",
    "openai": "provider_openai",
    "claude": "provider_claude",
}

# Marca oficial de cada provedor (nome + ícone).
PROVIDER_INFO = {
    "gemini": {
        "label": "Google Gemini",
        "vendor": "Google",
        "icon": "gemini",
        "key_prefixes": ("aiza", "gemini", "aq."),
        "console": "https://aistudio.google.com/app/apikey",
    },
    "openai": {
        "label": "OpenAI",
        "vendor": "OpenAI",
        "icon": "openai",
        "key_prefixes": ("sk-proj-", "sk-svcacct-", "sk-admin-", "sk-", "openai"),
        "console": "https://platform.openai.com/api-keys",
    },
    "claude": {
        "label": "Anthropic Claude",
        "vendor": "Anthropic",
        "icon": "claude",
        "key_prefixes": ("sk-ant-", "sk-ant", "anthropic", "claude"),
        "console": "https://console.anthropic.com/settings/keys",
    },
}

PROVIDER_ICON = {k: v["icon"] for k, v in PROVIDER_INFO.items()}

# Modelo preferido quando o provedor não informa lista (fallback mínimo,
# NUNCA é uma lista pré-pronta fechada — a lista real vem da API ao vivo).
_DEFAULT_MODEL = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "claude": "claude-haiku-4-5",
}


class AIError(Exception):
    """Erro de API já traduzido para uma mensagem legível."""


def provider_info(provider: str) -> dict:
    return PROVIDER_INFO.get((provider or "").strip().lower(), {})


def provider_label(provider: str) -> str:
    info = provider_info(provider)
    return info.get("label") or (provider or "").strip() or "IA"


def _extract_error(body: str) -> str:
    try:
        data = json.loads(body)
        err = data.get("error", data) if isinstance(data, dict) else data
        if isinstance(err, dict):
            return str(err.get("message") or err)[:400]
        return str(err)[:400]
    except Exception:
        return (body or "").strip()[:300]


def http_json(url: str, method: str = "GET", headers: dict | None = None,
              payload: dict | None = None, timeout: int = 60, attempts: int = 3):
    hdrs = {"Content-Type": "application/json", "User-Agent": f"BrollStudio/{APP_VERSION}"}
    if headers:
        hdrs.update(headers)
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    last_error = ""
    for i in range(max(1, attempts)):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                if not raw.strip():
                    return {}
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                body = ""
            message = _extract_error(body) or str(e.reason)
            if e.code in (401, 403):
                raise AIError(f"HTTP {e.code}: chave inválida ou sem permissão — {message}")
            if e.code == 404:
                raise AIError(f"HTTP 404: modelo ou endpoint não encontrado — {message}")
            if e.code in (429, 500, 502, 503, 504) and i < attempts - 1:
                try:
                    wait = float(e.headers.get("Retry-After", ""))
                except (TypeError, ValueError):
                    wait = 2 ** (i + 1)
                time.sleep(min(wait, 20))
                last_error = f"HTTP {e.code}: {message}"
                continue
            raise AIError(f"HTTP {e.code}: {message}")
        except json.JSONDecodeError:
            raise AIError("O servidor devolveu uma resposta inválida.")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last_error = f"{type(e).__name__}: {e}"
            if i < attempts - 1:
                time.sleep(1.5 * (i + 1))
                continue
            raise AIError(f"Falha de conexão — {last_error}")
    raise AIError(last_error or "Falha desconhecida")


# Modelos
_EXCLUDE_GEMINI = (
    "embedding", "imagen", "veo", "aqa", "tts", "image", "live", "audio",
    "robotics", "learnlm", "gemma",
)
_EXCLUDE_OPENAI = (
    "audio", "realtime", "transcribe", "tts", "image", "embedding", "moderation",
    "instruct", "search", "codex", "whisper", "dall-e", "sora", "computer-use",
    "deep-research", "-pro", "davinci", "babbage",
)


def _recommend(ids: list[str], preferences: list[str], avoid=()) -> str | None:
    for pref in preferences:
        found = [m for m in ids if pref in m.lower() and not any(a in m.lower() for a in avoid)]
        if found:
            latest = [m for m in found if "latest" in m.lower()]
            return latest[0] if latest else sorted(found)[-1]
    return ids[0] if ids else None


def list_models(provider: str, key: str, timeout: int = 45) -> tuple[list[str], str | None]:
    """Lista modelos AO VIVO da API oficial do provedor (não usa lista pré-pronta)."""
    provider = (provider or "").strip().lower()
    key = (key or "").strip()

    if provider == "gemini":
        ids: list[str] = []
        token = None
        for _ in range(5):
            query = {"pageSize": 1000}
            if token:
                query["pageToken"] = token
            data = http_json(
                "https://generativelanguage.googleapis.com/v1beta/models?"
                + urllib.parse.urlencode(query),
                headers={"x-goog-api-key": key}, timeout=timeout,
            )
            for model in data.get("models", []):
                methods = model.get("supportedGenerationMethods") or []
                name = str(model.get("name") or "").replace("models/", "").strip()
                if not name or (methods and "generateContent" not in methods):
                    continue
                if any(x in name.lower() for x in _EXCLUDE_GEMINI):
                    continue
                ids.append(name)
            token = data.get("nextPageToken")
            if not token:
                break
        ids = list(dict.fromkeys(ids))
        rec = _recommend(ids, ["flash-lite", "flash", "pro"], avoid=("preview", "exp", "thinking"))
        return sorted(ids, reverse=True), rec

    if provider == "openai":
        data = http_json(
            "https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"},
            timeout=timeout,
        )
        pairs = [
            (str(m.get("id") or ""), m.get("created") or 0)
            for m in data.get("data", [])
        ]
        pairs = [
            (i, c) for i, c in pairs
            if re.match(r"^(gpt-|o\d|chatgpt-)", i)
            and not any(x in i.lower() for x in _EXCLUDE_OPENAI)
        ]
        no_date = [(i, c) for i, c in pairs if not re.search(r"-\d{4}(-\d{2}-\d{2})?$", i)]
        pairs = no_date or pairs
        ids = [i for i, _ in sorted(pairs, key=lambda x: x[1], reverse=True)]
        minis = [i for i in ids if "mini" in i.lower()]
        return ids, (minis[0] if minis else (ids[0] if ids else None))

    if provider == "claude":
        data = http_json(
            "https://api.anthropic.com/v1/models?limit=100",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=timeout,
        )
        ids = [str(m.get("id")) for m in data.get("data", []) if m.get("id")]
        haikus = [i for i in ids if "haiku" in i.lower()]
        return ids, (haikus[0] if haikus else (ids[0] if ids else None))

    raise AIError(f"Provedor não suportado: {provider}")


def complete(session: dict, prompt: str, max_tokens: int = 2048, timeout: int = 90) -> str:
    provider = (session.get("provider") or "").strip().lower()
    key = session.get("key")
    model = session.get("model")
    if provider == "gemini":
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + urllib.parse.quote(model or "", safe="")
            + ":generateContent"
        )
        data = http_json(
            url, "POST", {"x-goog-api-key": key},
            {"contents": [{"parts": [{"text": prompt}]}]}, timeout=timeout,
        )
        candidates = data.get("candidates") or []
        if not candidates:
            block = (data.get("promptFeedback") or {}).get("blockReason")
            raise AIError("Resposta vazia" + (f" (bloqueada: {block})" if block else ""))
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(str(p.get("text") or "") for p in parts).strip()
        if not text:
            raise AIError("Resposta vazia")
        return text

    if provider == "openai":
        data = http_json(
            "https://api.openai.com/v1/chat/completions", "POST",
            {"Authorization": f"Bearer {key}"},
            {"model": model, "messages": [{"role": "user", "content": prompt}]},
            timeout=timeout,
        )
        choices = data.get("choices") or [{}]
        text = str((choices[0].get("message") or {}).get("content") or "").strip()
        if not text:
            raise AIError("Resposta vazia")
        return text

    if provider == "claude":
        data = http_json(
            "https://api.anthropic.com/v1/messages", "POST",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": model,
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=timeout,
        )
        text = "".join(
            str(block.get("text") or "")
            for block in (data.get("content") or [])
            if block.get("type") == "text"
        ).strip()
        if not text:
            raise AIError("Resposta vazia")
        return text

    raise AIError(f"Provedor não suportado: {provider}")


def test_connection(session: dict) -> str:
    """Testa a conexão com uma chamada mínima. Levanta AIError (nunca derruba o app)."""
    if not session or not session.get("key"):
        raise AIError("Nenhuma chave de API configurada.")
    if not session.get("provider"):
        raise AIError("Provedor não identificado.")
    if not session.get("model"):
        raise AIError("Modelo não identificado.")
    reply = complete(session, "Reply with the single word OK.", max_tokens=64, timeout=60)
    return (reply or "").strip()


def safe_test_connection(session: dict) -> tuple[bool, str]:
    """Versão que NUNCA levanta exceção: (ok, mensagem)."""
    try:
        reply = test_connection(session)
        return True, reply or "OK"
    except AIError as e:
        return False, str(e)
    except Exception as e:  # nunca deixar o app crashar
        return False, f"{type(e).__name__}: {e}"


def detect_provider(key: str) -> str | None:
    """Identifica o PROVEDOR a partir do formato da chave (offline)."""
    key = (key or "").strip()
    if not key:
        return None
    k = key.lower()
    # Ordem importa: 'sk-ant-' também começa com 'sk-'.
    if k.startswith("sk-ant-") or k.startswith("sk-ant"):
        return "claude"
    if k.startswith("aiza") or k.startswith("gemini"):
        return "gemini"
    if k.startswith("aq."):
        return "gemini"
    if k.startswith("sk-proj-") or k.startswith("sk-svcacct-") or k.startswith("sk-admin-"):
        return "openai"
    if k.startswith("sk-"):
        return "openai"
    # Chaves Gemini do Google AI Studio mais recentes / alternativas conhecidas.
    if k.startswith("google"):
        return "gemini"
    return None


def default_model(provider: str) -> str | None:
    return _DEFAULT_MODEL.get((provider or "").strip().lower())


def detect_session(key: str, timeout: int = 45, verify: bool = True) -> dict | None:
    """Identifica PROVEDOR + MODELO a partir da chave colada pelo usuário.

    1) Deduz o provedor pelo formato da chave.
    2) Consulta a API oficial do provedor (ao vivo) para listar os modelos.
    3) Escolhe o modelo recomendado / mais recente.
    Nunca levanta exceção.
    """
    key = (key or "").strip()
    if not key:
        return None

    prefix = detect_provider(key)
    order: list[str] = []
    if prefix:
        order.append(prefix)
    for p in PROVIDERS:
        if p not in order:
            order.append(p)

    best_fallback = None
    for provider in order:
        models: list[str] = []
        recommended = None
        if verify:
            try:
                models, recommended = list_models(provider, key, timeout=timeout)
            except AIError:
                models, recommended = [], None
            except Exception:
                models, recommended = [], None
        if models:
            model = recommended or models[0]
            info = provider_info(provider)
            return {
                "provider": provider,
                "key": key,
                "model": model,
                "models": models,
                "recommended": recommended,
                "label": info.get("label") or provider,
                "vendor": info.get("vendor") or provider,
                "icon": info.get("icon") or provider,
                "verified": True,
            }
        if prefix == provider and best_fallback is None:
            info = provider_info(provider)
            best_fallback = {
                "provider": provider,
                "key": key,
                "model": default_model(provider),
                "models": [],
                "recommended": None,
                "label": info.get("label") or provider,
                "vendor": info.get("vendor") or provider,
                "icon": info.get("icon") or provider,
                "verified": False,
            }

    return best_fallback


def refresh_models(provider: str, key: str, timeout: int = 45) -> tuple[list[str], str | None]:
    """Atualiza em tempo real a lista de modelos do provedor."""
    return list_models(provider, key, timeout=timeout)


def extract_json_list(text: str) -> list:
    """Extrai uma lista JSON mesmo com ```json, texto em volta ou objeto wrapper."""
    raw = (text or "").strip()
    raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw).strip()
    candidates = [raw]
    start, end = raw.find("["), raw.rfind("]")
    if start >= 0 and end > start:
        candidates.append(raw[start:end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except Exception:
            continue
        if isinstance(data, dict):
            for value in data.values():
                if isinstance(value, list):
                    return value
            continue
        if isinstance(data, list):
            return data
    raise ValueError("JSON inválido")


def language_instruction(lang: str) -> str:
    if lang == "en":
        return "Write every search query in English."
    return "Write every search query in the same language as the text provided."


def generate_queries(session: dict, topic: str, count: int = 4, lang: str = "same") -> list[str]:
    prompt = (
        "A video editor is looking for YouTube footage to use as b-roll about this subject:\n"
        f'"{topic}"\n\n'
        f"Generate {count} short, varied and effective YouTube search queries about the same subject "
        "(do not just copy the original text). "
        f"{language_instruction(lang)}\n"
        "Reply ONLY with a valid JSON array of strings, with no markdown and no commentary:\n"
        '["query 1", "query 2"]'
    )
    text = complete(session, prompt, max_tokens=600, timeout=60)
    queries = [str(x).strip() for x in extract_json_list(text) if str(x).strip()]
    return queries[:count]


def _normalize_script_item(raw) -> dict | None:
    if isinstance(raw, str):
        term, kind, excerpt = raw.strip(), "image", ""
    elif isinstance(raw, dict):
        term = str(raw.get("termo") or raw.get("term") or "").strip()
        kind = str(raw.get("tipo") or raw.get("kind") or "imagem").strip().lower()
        excerpt = str(raw.get("trecho") or raw.get("excerpt") or "").strip()
    else:
        return None
    if not term:
        return None
    return {
        "tipo": "video" if kind.startswith("v") else "image",
        "termo": term,
        "trecho": excerpt,
        "imgs": 0,
        "vids": 0,
    }


def extract_script_items(session: dict, excerpt: str, lang: str = "same") -> list[dict]:
    prompt = (
        "You are helping a video editor find b-roll for a script excerpt.\n"
        "Read the excerpt and list, in the exact order they appear, the visual elements that are "
        "mentioned or needed to illustrate the text.\n"
        "For each item return a JSON object with:\n"
        '- "tipo": "imagem" or "video"\n'
        '- "termo": a short, direct search query (2 to 6 words) to find related footage or images; '
        "broaden to the context, do not just copy the text\n"
        '- "trecho": the exact words (at most 12) from the excerpt that this item illustrates\n'
        f"{language_instruction(lang)} Keep \"trecho\" in the original language of the excerpt.\n"
        "Reply ONLY with a valid JSON array, with no markdown and no commentary:\n"
        '[{"tipo": "video", "termo": "example", "trecho": "example"}]\n\n'
        f"Excerpt:\n{excerpt}"
    )
    text = complete(session, prompt, max_tokens=1800, timeout=120)
    items = [_normalize_script_item(x) for x in extract_json_list(text)]
    return [i for i in items if i]
