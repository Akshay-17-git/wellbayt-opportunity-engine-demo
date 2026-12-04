"""One swappable chat adapter. Default: GLM 5.3 Flash on the Jarvis Labs OpenAI-compatible gateway. Fallback: Claude."""
import json, re
from ..config import env, has, ledger, Timer, GLM_IN, GLM_OUT, demo_mode

def _jarvis(
    system: str,
    user: str,
    temperature: float,
    messages: list | None = None,
    response_format: dict | None = None,
) -> tuple[str, dict]:
    from openai import OpenAI
    client = OpenAI(base_url=env("JARVISLABS_BASE_URL", "https://models.jarvislabs.net/v1"), api_key=env("JARVISLABS_API_KEY"), timeout=120)
    model = env("JARVISLABS_MODEL_ID", "glm-5.3-flash")
    kwargs = dict(model=model, temperature=temperature, max_tokens=4000,
                  messages=messages or [{"role": "system", "content": system}, {"role": "user", "content": user}])
    if response_format:
        kwargs["response_format"] = response_format
    if env("LLM_DISABLE_THINKING", "true").lower() in ("1", "true", "yes"):
        # GLM is a reasoning model; on the vLLM-style gateway this switches the hidden reasoning off so the budget goes to the answer.
        kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
    with Timer() as t:
        try:
            resp = client.chat.completions.create(**kwargs)
        except Exception as e:
            # Some OpenAI-compatible gateways do not implement JSON mode. Fall
            # back only when the error names that parameter; preserve all other
            # provider failures instead of retrying them as ordinary text.
            if not response_format or "response_format" not in str(e).lower():
                raise
            kwargs.pop("response_format", None)
            resp = client.chat.completions.create(**kwargs)
    u = resp.usage
    msg = resp.choices[0].message
    text = msg.content or ""
    if not text.strip():
        # Never turn hidden reasoning into user-visible draft text.
        raise RuntimeError("Model returned no visible answer; refusing reasoning-only output")
    cost = (u.prompt_tokens * GLM_IN + u.completion_tokens * GLM_OUT) if u else 0
    rt = getattr(getattr(u, "completion_tokens_details", None), "reasoning_tokens", None) if u else None
    ledger("jarvislabs", model, "chat", 200, t.ms, cost, note=f"in={u.prompt_tokens if u else '?'} out={u.completion_tokens if u else '?'} reasoning={rt} finish={resp.choices[0].finish_reason}")
    return text, {"model": model, "in": u.prompt_tokens if u else None, "out": u.completion_tokens if u else None, "reasoning_tokens": rt, "finish": resp.choices[0].finish_reason}

def _claude(system: str, user: str, temperature: float, messages: list | None = None) -> tuple[str, dict]:
    import anthropic
    client = anthropic.Anthropic(api_key=env("ANTHROPIC_API_KEY"))
    msgs = [m for m in (messages or []) if m["role"] != "system"] or [{"role": "user", "content": user}]
    with Timer() as t:
        m = client.messages.create(model="claude-sonnet-5-5", max_tokens=2000, temperature=temperature, system=system, messages=msgs)
    ledger("anthropic", "claude-sonnet-5-5", "chat", 200, t.ms, note="fallback")
    return "".join(b.text for b in m.content if getattr(b, "text", None)), {"model": "claude-sonnet-5-5"}

def chat(
    system: str,
    user: str,
    temperature: float = 0.1,
    provider: str | None = None,
    messages: list | None = None,
    response_format: dict | None = None,
) -> tuple[str, dict]:
    if demo_mode():
        raise RuntimeError("External model calls are disabled while DEMO_MODE=true.")
    provider = provider or env("LLM_PROVIDER", "jarvislabs")
    if provider == "jarvislabs" and has("JARVISLABS_API_KEY"):
        try:
            return _jarvis(system, user, temperature, messages, response_format)
        except Exception as e:
            if not has("ANTHROPIC_API_KEY"):
                raise
            ledger("jarvislabs", "chat", "error", "ERR", 0, note=f"falling back to claude: {e}")
    return _claude(system, user, temperature, messages)

def extract_json(text: str):
    """Extract one unambiguous JSON object from a model reply."""
    raw = (text or "").strip()
    if raw.startswith("```"):
        m = re.search(r"```(?:json)?\s*(.*?)\s*```", raw, re.I | re.S)
        if m:
            raw = m.group(1).strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        try:  # tolerate literal newlines inside a JSON string, but no surrounding prose
            parsed = json.loads(raw, strict=False)
        except json.JSONDecodeError:
            # Some compatible model gateways wrap an otherwise valid JSON object
            # in a short preamble, code-fence suffix, or trailing sentence. Extract
            # one balanced object only; multiple objects remain ambiguous and fail.
            candidates = []
            i = 0
            while i < len(raw):
                if raw[i] != "{":
                    i += 1
                    continue
                start = i
                depth = 0
                in_string = False
                escaped = False
                end = None
                for j in range(i, len(raw)):
                    char = raw[j]
                    if in_string:
                        if escaped:
                            escaped = False
                        elif char == "\\":
                            escaped = True
                        elif char == '"':
                            in_string = False
                        continue
                    if char == '"':
                        in_string = True
                    elif char == "{":
                        depth += 1
                    elif char == "}":
                        depth -= 1
                        if depth == 0:
                            end = j + 1
                            break
                if end is None:
                    i += 1
                    continue
                try:
                    candidate = json.loads(raw[start:end], strict=False)
                except json.JSONDecodeError:
                    try:
                        # The active GLM-compatible runtime includes json5. This
                        # safely parses common JSON-mode drift (single quotes,
                        # trailing commas) without evaluating Python expressions.
                        import json5
                        candidate = json5.loads(raw[start:end])
                    except Exception:
                        i = end
                        continue
                if isinstance(candidate, dict):
                    candidates.append(candidate)
                i = end
            if len(candidates) == 1:
                parsed = candidates[0]
            elif len(candidates) > 1:
                raise ValueError("model reply contained multiple JSON objects") from None
            else:
                raise ValueError("model reply did not contain one valid JSON object") from None
    if not isinstance(parsed, dict):
        raise ValueError("model reply must be a JSON object")
    return parsed

def chat_json(system: str, user: str, temperature: float = 0.1, repair: bool = True) -> tuple[dict, dict]:
    json_format = {"type": "json_object"}
    text, meta = chat(system, user, temperature, response_format=json_format)
    try:
        return extract_json(text), meta
    except Exception:
        if not repair:
            raise
        retry_request = (
            "The prior response did not match the required JSON format. Re-read the system instructions "
            "and the data below. Return only the requested JSON object, with no analysis or code fence.\n\n"
            + user
        )
        text2, meta2 = chat(system, retry_request, 0.0, response_format=json_format)
        return extract_json(text2), meta2
