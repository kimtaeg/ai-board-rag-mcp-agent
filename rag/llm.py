"""OpenAI 연결: 채팅 답변과 임베딩. 키는 .env의 OPENAI_API_KEY에서 읽는다."""
import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")
EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
TEMPERATURE = 0  # 같은 입력이면 같은 판단이 나오게 (글 점검 결과가 실행마다 바뀌던 문제)
TIMEOUT = 30  # 초. 응답이 늦으면 화면이 무한정 기다리지 않고 502로 끝나게

_client = None


class LLMNotConfigured(RuntimeError):
    pass


def client():
    global _client
    if _client is None:
        if not os.getenv("OPENAI_API_KEY"):
            raise LLMNotConfigured(".env에 OPENAI_API_KEY가 없습니다.")
        _client = OpenAI(timeout=TIMEOUT)
    return _client


def chat(messages, **kwargs):
    """messages: [{"role": "system"|"user"|"assistant", "content": str}] -> 답변 문자열"""
    kwargs.setdefault("temperature", TEMPERATURE)
    res = client().chat.completions.create(model=CHAT_MODEL, messages=messages, **kwargs)
    return res.choices[0].message.content


def chat_with_tools(messages, tools, json_mode=False):
    """tool 호출이 가능한 채팅 한 번. -> {"content": str|None, "tool_calls": [{"id", "name", "arguments"}]}
    tools가 비어 있으면 tool 없이 답만 받는다. json_mode면 답을 JSON 객체로 받는다."""
    kwargs = {"temperature": TEMPERATURE, **({"tools": tools} if tools else {})}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    msg = client().chat.completions.create(model=CHAT_MODEL, messages=messages, **kwargs).choices[0].message
    return {
        "content": msg.content,
        "tool_calls": [
            {"id": c.id, "name": c.function.name, "arguments": c.function.arguments} for c in (msg.tool_calls or [])
        ],
    }


def embed(texts):
    """문자열 리스트 -> 벡터 리스트 (입력 순서 유지)"""
    if not texts:
        return []
    res = client().embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in sorted(res.data, key=lambda d: d.index)]


if __name__ == "__main__":
    # 연결 확인: python -m rag.llm
    print("chat:", chat([{"role": "user", "content": "한 단어로 인사해 줘"}]))
    print("embed dim:", len(embed(["안녕하세요"])[0]))
