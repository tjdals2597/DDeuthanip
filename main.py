import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
APP_DIR = BASE_DIR / "app"

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
SOLAR_API_KEY = os.getenv("SOLAR_API_KEY", "")
SOLAR_MODEL = os.getenv("SOLAR_MODEL", "solar-pro4")
SOLAR_URL = os.getenv("SOLAR_URL", "https://api.upstage.ai/v1/chat/completions")
DICT_API_KEY = os.getenv("DICT_API_KEY", "")
DICT_URL = "https://kdict.korean.go.kr/standard/api/search.do"
DICT_TIMEOUT = 10

app = FastAPI()


async def search_web(query: str) -> list[dict[str, str]]:
    if not TAVILY_API_KEY:
        raise RuntimeError("TAVILY_API_KEY is not set")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {TAVILY_API_KEY}"},
            json={"query": query, "max_results": 5},
        )
        response.raise_for_status()
        data = response.json()
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "description": item.get("content", ""),
        }
        for item in data.get("results", [])[:5]
    ]


def build_sources(results: list[dict[str, str]]) -> list[str]:
    return [f"{item['title']}: {item['url']}" for item in results if item["url"]]


async def write_memo(query: str, results: list[dict[str, str]]) -> dict[str, str]:
    if not SOLAR_API_KEY:
        raise RuntimeError("SOLAR_API_KEY is not set")
    context = "\n\n".join(
        f"제목: {item['title']}\n링크: {item['url']}\n요약: {item['description']}"
        for item in results
    )
    payload = {
        "model": SOLAR_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "당신은 단어·개념 메모를 쓰는 도우미입니다. "
                    "아래 검색 결과에 있는 내용만 사용하세요. "
                    "한 줄 뜻, 쉬운 설명, 예시 하나를 쓰고, 예시는 설명을 위한 가상 사례임을 exampleNote에 적으세요. "
                    "쉬운 설명은 이 단어를 처음 접하는 성인을 기준으로 3~4문장, 250~350자 안팎을 기본으로 하고, 개념이 어려우면 5문장까지 쓰세요. "
                    "전문 용어는 처음 나올 때 일상 말이나 짧은 괄호 설명으로 풀고, 비유는 1개만 쓰세요. "
                    "한 문장에 한 가지 내용만 담고, 꼭 필요한 통계만 쓰세요. "
                    "설명이 길어지면 2개 문단을 넘기지 말고, 필요하면 줄바꿈으로 구분하세요. "
                    "oneLine은 한 문장으로 짧게 쓰고, explanation에는 example의 구체적 상황·사례를 반복하지 말고 예시는 example에만 쓰세요. "
                    "검색 결과에서 이 검색어/구문의 정의나 용례가 직접 확인되지 않으면, 정의나 설명을 새로 만들지 말고 oneLine은 '확인되지 않음'으로 시작하고 explanation은 '관련 자료:'로 시작하세요. 관련 자료는 아래 결과의 제목/링크/요약을 요약해 '관련 자료'로만 표시하고, 용어의 답처럼 쓰지 마세요. example은 '확인 필요', exampleNote는 '정의/용례가 확인되지 않아 예시를 만들지 않았어요.'로 하세요. "
                    "출처는 직접 만들지 말고 아래 결과 목록만 사용하세요. "
                    "응답은 다음 JSON 키만 가진 JSON 객체로 하세요: oneLine, explanation, example, exampleNote."
                ),
            },
            {
                "role": "user",
                "content": f"검색어: {query}\n\n검색 결과:\n{context}",
            },
        ],
    }
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            SOLAR_URL,
            headers={
                "Authorization": f"Bearer {SOLAR_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    return {
        "oneLine": parsed.get("oneLine") or "확인 필요",
        "explanation": parsed.get("explanation") or "확인 필요",
        "example": parsed.get("example") or "확인 필요",
        "exampleNote": parsed.get("exampleNote") or "예시는 설명을 위한 가상 사례입니다.",
        "sources": build_sources(results),
    }


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", "", value or "")


BLOCKED_TERMS = {
    "씨발", "시발", "좆", "병신", "븅신", "개새끼", "찐따", "죽어", "닥쳐", "꺼져",
    "섹스", "야동", "포르노", "자위", "오르가즘", "성관계", "강간", "몰카", "몰래카메라", "음란",
    "fuck", "shit", "bitch", "bastard", "asshole", "dick", "pussy", "porn", "sex", "rape",
    "masturbate",
}


def is_blocked_query(query: str) -> bool:
    normalized = re.sub(r"\s+", " ", (query or "").strip().lower())
    compact = normalize_text(query)
    if not compact:
        return False
    for term in BLOCKED_TERMS:
        term_compact = re.sub(r"\s+", "", term.lower())
        if compact == term_compact:
            return True
        if re.search(r"(?<![가-힣])" + re.escape(term) + r"(?![가-힣])", normalized):
            return True
        if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", normalized):
            return True
    return False


def _response_items(data: Any) -> list[dict[str, Any]]:
    channel = data.get("channel") if isinstance(data, dict) else None
    if not isinstance(channel, dict):
        return []
    items = channel.get("item") or []
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _sense_list(item: dict[str, Any]) -> list[dict[str, Any]]:
    sense = item.get("sense")
    if isinstance(sense, list):
        return [entry for entry in sense if isinstance(entry, dict)]
    if isinstance(sense, dict):
        return [sense]
    return [{}]


def _dictionary_senses(query: str, items: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalized = normalize_text(query)
    senses: list[dict[str, str]] = []
    for item in items:
        word = str(item.get("word") or "")
        if normalize_text(word) != normalized:
            continue
        for entry in _sense_list(item):
            definition = str(entry.get("definition") or "").strip()
            if not definition:
                continue
            senses.append(
                {
                    "target_code": str(item.get("target_code") or ""),
                    "sup_no": str(item.get("sup_no") or ""),
                    "word": word,
                    "pos": str(item.get("pos") or ""),
                    "definition": definition,
                    "link": str(entry.get("link") or ""),
                    "type": str(entry.get("type") or ""),
                }
            )
    return senses


async def _dictionary_request(query: str) -> list[dict[str, Any]]:
    if not DICT_API_KEY:
        return []
    params = {
        "key": DICT_API_KEY,
        "q": query,
        "type_search": "search",
        "req_type": "json",
        "start": 1,
        "num": 10,
        "method": "exact",
        "type1": "word",
    }
    async with httpx.AsyncClient(timeout=DICT_TIMEOUT) as client:
        response = await client.get(DICT_URL, params=params)
        response.raise_for_status()
        data = response.json()
    return _response_items(data)


async def search_dictionary(query: str) -> list[dict[str, str]]:
    normalized = normalize_text(query)
    variants = [query]
    if normalized != query:
        variants.append(normalized)
    for variant in dict.fromkeys(variants):
        try:
            items = await _dictionary_request(variant)
        except Exception:
            continue
        senses = _dictionary_senses(query, items)
        if senses:
            return senses
    return []


def build_dictionary(query: str, senses: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "headword": senses[0]["word"] or query,
        "senses": senses,
        "source": "표준국어대사전",
        "url": next(
            (sense["link"] for sense in senses if sense["link"]),
            "https://stdict.korean.go.kr",
        ),
    }


def _dictionary_context(dictionary: dict[str, Any]) -> str:
    lines = []
    for index, sense in enumerate(dictionary["senses"], 1):
        parts = [f"{index}번째 뜻"]
        if sense.get("pos"):
            parts.append(f"품사: {sense['pos']}")
        if sense.get("sup_no"):
            parts.append(f"뜻 번호: {sense['sup_no']}")
        if sense.get("type"):
            parts.append(f"구분: {sense['type']}")
        if sense.get("definition"):
            parts.append(f"뜻: {sense['definition']}")
        if sense.get("link"):
            parts.append(f"링크: {sense['link']}")
        lines.append(" ".join(parts))
    return "\n".join(lines)


async def write_memo_from_dictionary(query: str, dictionary: dict[str, Any]) -> dict[str, Any]:
    if not SOLAR_API_KEY:
        raise RuntimeError("SOLAR_API_KEY is not set")
    payload = {
        "model": SOLAR_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "당신은 표준국어대사전 표제어 설명을 쉽게 풀어 쓰는 도우미입니다. "
                    "아래 사전 표제어와 뜻풀이에만 근거해 쓰세요. 없는 내용은 지어내지 말고, "
                    "예시는 사전 뜻에서 만든 가상 사례임을 exampleNote에 적으세요. "
                    "oneLine은 표제어와 첫 번째 뜻을 한 문장으로 요약하세요. "
                    "explanation은 대표 뜻을 일상 말로 풀되 3~4문장, 250~350자 안팎을 기본으로 하고, 개념이 어려우면 5문장까지 쓰세요. "
                    "전문 용어는 처음 나올 때 짧은 괄호 설명을 붙이고, 사전 뜻 범위를 넘는 새 정보를 넣지 마세요. "
                    "설명이 길어지면 2개 문단을 넘기지 말고, 필요하면 줄바꿈으로 구분하세요. "
                    "explanation에는 example의 구체적 상황·사례를 반복하지 말고 예시는 example에만 쓰세요. example은 뜻 하나를 보여주는 짧은 예시 하나로 쓰세요. "
                    "사전에 실제 예문이 주어지지 않았으면 exampleType은 hypothetical로 두세요. "
                    "응답은 다음 JSON 키만 가진 JSON 객체로 하세요: oneLine, explanation, example, exampleNote, exampleType."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"검색어: {query}\n\n사전 표제어: {dictionary['headword']}\n\n뜻풀이:\n"
                    f"{_dictionary_context(dictionary)}"
                ),
            },
        ],
    }
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            SOLAR_URL,
            headers={
                "Authorization": f"Bearer {SOLAR_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    example = parsed.get("example") or "확인 필요"
    example_type = parsed.get("exampleType") or "hypothetical"
    if example_type not in ("dictionary", "hypothetical"):
        example_type = "hypothetical"
    return {
        "oneLine": parsed.get("oneLine") or "확인 필요",
        "explanation": parsed.get("explanation") or "확인 필요",
        "example": example,
        "exampleNote": parsed.get("exampleNote")
        or (
            "위 예시는 사전 뜻을 바탕으로 만든 가상 사례입니다."
            if example_type == "hypothetical"
            else "사전 표제어에 실린 예문입니다."
        ),
        "exampleType": example_type,
        "sources": [f"표준국어대사전: {dictionary['url']}"],
    }


@app.post("/api/memo")
async def memo(request: Request) -> dict[str, Any]:
    body = await request.json()
    query = str(body.get("query") or "").strip()
    if not query:
        return {"query": query, "status": "empty"}
    if is_blocked_query(query):
        return {"query": query, "status": "blocked", "reason": "prohibited"}

    dictionary_senses = await search_dictionary(query)
    if dictionary_senses:
        dictionary = build_dictionary(query, dictionary_senses)
        try:
            memo_data = await write_memo_from_dictionary(query, dictionary)
            return {
                "query": query,
                "status": "success",
                "source": "dictionary",
                "dictionary": dictionary,
                "results": [],
                "memo": memo_data,
            }
        except Exception:
            pass

    try:
        results = await search_web(query)
    except Exception:
        return {"query": query, "status": "error"}
    if not results:
        return {"query": query, "status": "unknown"}
    try:
        memo_data = await write_memo(query, results)
    except Exception:
        return {"query": query, "status": "error"}
    status_text = " ".join(
        [
            memo_data.get("oneLine", ""),
            memo_data.get("explanation", ""),
        ]
    )
    status = (
        "needs_confirmation"
        if any(
            marker in status_text
            for marker in ("확인되지 않", "정의되어 있지 않", "찾을 수 없었")
        )
        else "success"
    )
    return {
        "query": query,
        "status": status,
        "source": "web",
        "dictionary": None,
        "results": results,
        "memo": memo_data,
    }


app.mount("/", StaticFiles(directory=APP_DIR, html=True))
