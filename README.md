# 뜻의입

**모르는 말·개념, 한입 크기로.**

검색어를 넣으면 그 말이나 개념의 뜻을 찾아 한 줄 뜻, 쉬운 설명, 예시, 출처까지 정리해 주는 메모 앱이에요. 표준국어대사전 키가 설정되어 있으면 사전 뜻풀이를 먼저 확인하고, 없으면 웹 검색 결과를 바탕으로 메모를 만들어요. 확인한 자료가 없으면 빈칸을 '확인 필요'나 '아직'으로 남겨요.

## 이런 분께

- 공부나 일상에서 만난 낯선 단어·개념을 빠르게 정리하고 싶은 분
- AI 검색 결과를 그대로 읽기보다 한 줄 요약과 예시까지 함께 보고 싶은 분
- 근거가 되는 출처를 함께 확인하고 싶은 분

공식 사전이나 전문 자료를 대신하는 도구는 아니에요. 표시된 출처를 함께 확인하세요.

## 기능

- 검색어 한 번으로 메모 생성
- `DICT_API_KEY`가 있으면 표준국어대사전 뜻풀이를 먼저 확인
- 사전이 없거나 사전 조회가 실패하면 Tavily 웹 검색 결과로 메모 생성
- 한 줄 뜻, 쉬운 설명, 예시, 예시 설명, 출처 표시
- 검색어가 비었거나 결과가 없거나 오류가 나면 상태를 구분해 표시
- 최근 검색어를 브라우저에 저장 (`localStorage`)

사전 연동은 선택이에요. `DICT_API_KEY`가 없으면 웹 검색 경로만 사용해요.

## 폴더 구성

```text
app_dev/
├── main.py              # FastAPI 백엔드와 /api/memo
├── requirements.txt
├── .env                 # 로컬 전용. 절대 커밋하지 마세요.
├── .gitignore
├── app/
│   ├── index.html       # 화면
│   ├── style.css
│   └── favicon.svg
└── README.md
```

`.venv/`와 `__pycache__/`는 로컬 실행 부산물이고 `.gitignore`에 있어요.

## 준비물

- Python 3.12 이상 (로컬에서는 3.13 사용)
- Tavily API 키
- Upstage Solar API 키
- 선택: 표준국어대사전 API 키 (`DICT_API_KEY`)

## 설치 및 실행

```bash
cd app_dev

# 이미 .venv가 있으면 이 단계는 건너뛰세요.
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

`.env` 파일에 필요한 키를 넣으세요. 실제 키는 여기에 직접 쓰고, 저장소에는 올리지 마세요.

```dotenv
TAVILY_API_KEY=your-tavily-key
SOLAR_API_KEY=your-upstage-key
SOLAR_MODEL=solar-pro4

# 선택: 표준국어대사전 API 키
# DICT_API_KEY=your-dict-key
```

`SOLAR_MODEL`을 비우거나 넣지 않으면 기본값 `solar-pro4`를 사용해요.

실행:

```bash
uvicorn main:app --reload
```

브라우저에서 http://127.0.0.1:8000/ 을 열면 돼요. 포트를 바꾸려면 `--port 8001`처럼 옵션을 추가하세요.

## API 확인

`POST /api/memo`에 검색어를 JSON으로 보내면 메모를 만들어요.

```bash
curl -X POST http://127.0.0.1:8000/api/memo \
  -H "Content-Type: application/json" \
  -d '{"query":"모르는 단어"}'
```

응답의 `status`는 대략 이렇게 구분해요.

- `success`: 메모를 생성함
- `empty`: 검색어가 비었음
- `unknown`: 검색 결과가 없거나 자료를 확인하지 못함
- `error`: 키나 외부 API 문제로 실패함

성공한 응답에는 `source`(dictionary 또는 web), `dictionary`, `results`, `memo`가 들어 있어요. `memo`에는 `oneLine`, `explanation`, `example`, `exampleNote`, `sources`가 있어요.

## 배포

Vercel 같은 서버리스에 올릴 때는 FastAPI 런타임으로 배포하고, API 키는 코드나 `.env`가 아니라 호스팅 서비스의 환경 변수에 넣으세요. `.env`는 저장소에 커밋하지 마세요.

## 참고

- 외부 API(Tavily, Upstage)를 사용하므로 사용량과 요금이 발생할 수 있어요.
- 사전 결과는 `DICT_API_KEY`가 있을 때만 시도하고, 실패하면 웹 검색으로 넘어가요.
- 이 앱은 학습·정리를 돕는 프로토타입이에요. 중요한 판단에는 공식 출처와 원문을 확인하세요.
