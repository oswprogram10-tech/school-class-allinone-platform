"""Small, fixed-endpoint clients for teacher-configured structured AI calls.

Credentials are only sent in provider headers, redirects are refused, request
and response sizes are bounded, and provider error bodies are never surfaced.
"""
import json
import re
import urllib.error
import urllib.request

from .identity import IdentityError


PROVIDERS = {
    "openai": {
        "name": "OpenAI", "default_model": "gpt-4o-mini",
        "key_url": "https://api.openai.com/v1/models",
    },
    "anthropic": {
        "name": "Claude", "default_model": "claude-sonnet-4-6",
        "key_url": "https://api.anthropic.com/v1/models?limit=1",
    },
    "gemini": {
        "name": "Gemini", "default_model": "gemini-3.5-flash-lite",
        "key_url": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
    },
}
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _provider(provider):
    if provider not in PROVIDERS:
        raise IdentityError("AI 제공자를 확인해 주세요.", 400, "AI_PROVIDER_UNSUPPORTED")
    return PROVIDERS[provider]


def _request_json(url, headers, body=None, timeout=40):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    if data is not None and len(data) > 600_000:
        raise IdentityError("AI 요청 자료가 너무 큽니다.", 413, "REQUEST_TOO_LARGE")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise IdentityError("AI 응답이 너무 큽니다.", 502, "AI_RESPONSE_TOO_LARGE")
        return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as error:
        if error.code in {301, 302, 303, 307, 308}:
            raise IdentityError("AI 제공자가 안전하지 않은 주소로 연결을 바꾸려 했습니다.", 502, "AI_REDIRECT_REFUSED") from None
        if error.code == 401 or error.code == 403:
            raise IdentityError("AI 제공자 인증에 실패했습니다. 해당 서비스의 키와 계정 권한을 확인해 주세요.", 401, "AI_INVALID_KEY") from None
        if error.code == 429:
            raise IdentityError("AI 제공자 사용 한도 또는 요청 한도에 도달했습니다.", 429, "AI_RATE_LIMITED") from None
        raise IdentityError(f"AI 제공자 요청이 실패했습니다 (HTTP {error.code}). 모델·요금·한도를 확인해 주세요.", 502, "AI_PROVIDER_ERROR") from None
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise IdentityError("AI 제공자와 통신하지 못했거나 응답 형식을 확인할 수 없습니다.", 503, "AI_UNAVAILABLE") from None


def _gemini_schema(schema):
    if not isinstance(schema, dict):
        if isinstance(schema, list):
            return [_gemini_schema(item) for item in schema]
        return schema
    out = {}
    for key, value in schema.items():
        if key in {"$schema", "strict", "name"}:
            continue
        out[key] = _gemini_schema(value) if isinstance(value, (dict, list)) else value
    return out


def generate_json(provider, model, api_key, system, payload, schema, name="structured_result", max_tokens=3000):
    """Return ``(parsed_object, normalized_usage)`` from one provider call."""
    _provider(provider)
    if not isinstance(api_key, str) or not api_key:
        raise IdentityError("선택한 AI 서비스의 개인 API 키를 등록해 주세요.", 409, "AI_NOT_CONFIGURED")
    if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}", model):
        raise IdentityError("AI 모델 이름을 확인해 주세요.", 400, "AI_MODEL_INVALID")
    payload_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    if provider == "openai":
        body = {"model": model, "store": False, "max_output_tokens": max_tokens,
                "instructions": system, "input": payload_text,
                "text": {"format": {"type": "json_schema", "name": name[:64], "strict": True, "schema": schema}}}
        result = _request_json("https://api.openai.com/v1/responses",
                               {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}, body)
        text = "".join(content.get("text", "") for item in result.get("output", [])
                       for content in item.get("content", []) if content.get("type") == "output_text")
        if not text:
            raise IdentityError("AI가 구조화된 결과를 반환하지 않았습니다.", 502, "AI_FORMAT_ERROR")
        usage = result.get("usage", {})
        normalized = {"prompt_tokens": usage.get("input_tokens", 0),
                      "completion_tokens": usage.get("output_tokens", 0),
                      "total_tokens": usage.get("total_tokens", 0)}
    elif provider == "anthropic":
        body = {"model": model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": payload_text}],
                "tools": [{"name": "return_json", "description": "Return the requested structured result.",
                           "input_schema": schema}],
                "tool_choice": {"type": "tool", "name": "return_json"}}
        result = _request_json("https://api.anthropic.com/v1/messages",
                               {"x-api-key": api_key, "anthropic-version": "2023-06-01",
                                "Content-Type": "application/json"}, body)
        text = None
        for content in result.get("content", []):
            if content.get("type") == "tool_use" and content.get("name") == "return_json":
                text = content.get("input")
                break
        usage = result.get("usage", {})
        normalized = {"prompt_tokens": usage.get("input_tokens", 0),
                      "completion_tokens": usage.get("output_tokens", 0),
                      "total_tokens": (usage.get("input_tokens", 0) or 0) + (usage.get("output_tokens", 0) or 0)}
        if text is None:
            raise IdentityError("Claude가 구조화된 결과를 반환하지 않았습니다.", 502, "AI_FORMAT_ERROR")
    else:
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": payload_text}]}],
                "generationConfig": {"maxOutputTokens": max_tokens,
                                     "responseFormat": {"text": {"mimeType": "APPLICATION_JSON",
                                                                   "schema": _gemini_schema(schema)}}}}
        result = _request_json(url, {"x-goog-api-key": api_key, "Content-Type": "application/json"}, body)
        parts = (result.get("candidates", [{}])[0].get("content", {}) or {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        usage = result.get("usageMetadata", {})
        normalized = {"prompt_tokens": usage.get("promptTokenCount", 0),
                      "completion_tokens": usage.get("candidatesTokenCount", 0),
                      "total_tokens": usage.get("totalTokenCount", 0)}
        if not text:
            raise IdentityError("Gemini가 구조화된 결과를 반환하지 않았습니다.", 502, "AI_FORMAT_ERROR")

    if isinstance(text, str):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            raise IdentityError("AI의 구조화된 결과를 해석할 수 없습니다.", 502, "AI_FORMAT_ERROR") from None
    else:
        parsed = text
    if not isinstance(parsed, dict):
        raise IdentityError("AI 응답은 JSON 객체여야 합니다.", 502, "AI_FORMAT_ERROR")
    normalized = {key: max(0, int(value or 0)) for key, value in normalized.items()}
    return parsed, normalized


def test_connection(provider, api_key):
    config = _provider(provider)
    if not isinstance(api_key, str) or not api_key:
        return {"provider_id": provider, "status": "key_required", "available": False,
                "message": "개인 API 키를 먼저 등록해 주세요."}
    headers = {"Accept": "application/json"}
    if provider == "openai":
        headers["Authorization"] = "Bearer " + api_key
    elif provider == "anthropic":
        headers.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
    else:
        headers["x-goog-api-key"] = api_key
    try:
        _request_json(config["key_url"], headers, timeout=8)
        return {"provider_id": provider, "status": "connected", "available": True,
                "message": config["name"] + " 연결에 성공했습니다."}
    except IdentityError as error:
        if error.code == "AI_INVALID_KEY":
            return {"provider_id": provider, "status": "invalid_key", "available": False, "message": str(error)}
        return {"provider_id": provider, "status": "unavailable", "available": False, "message": str(error)}
