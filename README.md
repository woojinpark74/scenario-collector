# shorts-scenario

실시간 Google Trends(대한민국) 급상승 키워드를 수집해 **저작권·명예훼손 위험이 없는 30초 분량의 지식·과학·생활 상식 쇼츠 대본**과 **9:16 세로형 이미지 생성 프롬프트**를 JSON 형태로 자동 생성·저장하는 Python 배치 도구입니다.

---

## 주요 기능

- **실시간 트렌드 수집**: Google Trends KR RSS 피드에서 급상승 키워드, 대략적 트래픽, 관련 뉴스 헤드라인(최대 3건)을 자동 수집합니다.
- **안전성·저작권 필터링**: 연예인 사생활, 정당·정치 갈등, 강력 범죄의 구체적 묘사, 특정 기업·제품 비방 요소를 제외하고, 지식·상식으로 전환하기 어려운 순수 가십·정치 이슈는 `is_valid: false`로 자동 필터링합니다.
- **구조화된 30초 쇼츠 대본 생성**:
  - 공백 포함 220~260자 내외(성우 낭독 기준 25~30초), 정확히 **5개 문장** 구성
    - 1문장: 뉴스 현상과 연결되는 후킹 질문/반전 상식
    - 2~4문장: 핵심 과학·생물·심리·경제·생활 원리 설명
    - 5문장: 일상 대처법 또는 여운이 남는 결론
  - 지문·괄호·이모지·특수기호·해시태그 없는 순수 한글 나레이션 텍스트 출력
- **이미지 프롬프트 동시 생성**: 각 문장(`scenes`)마다 특정 인물이나 브랜드 로고가 배제된 시네마틱 9:16 세로형 영어 `image_prompt`를 함께 생성합니다.
- **OpenAI 호환 API 지원**: `OPENAI_BASE_URL`과 `LLM_MODEL` 설정으로 OpenAI 및 OpenAI 호환 엔드포인트를 유연하게 사용할 수 있으며, `gpt-5`·`o1`·`o3`·`o4` 계열 추론 모델 사용 시 커스텀 `temperature`를 생략하고 `gpt-5` 계열에는 `reasoning_effort: "low"`를 자동 적용합니다.
- **중복 생성 방지**: `senario/.processed_history.json`에 처리된 키워드를 최대 500개까지 기록하여 동일 키워드의 반복 처리를 방지합니다.
- **영상 파이프라인 연동 대비**: 생성된 각 JSON에 `created_at`과 `status: "pending"` 필드를 포함해 추후 자동 렌더링 파이프라인에서 상태(`rendered` 등)를 추적할 수 있도록 설계되어 있습니다.

---

## 프로젝트 구조

```text
shorts-scenario/
├── pyproject.toml                       # 프로젝트 메타데이터, 의존성, 빌드 설정 (uv_build)
├── uv.lock                              # uv 의존성 락 파일
├── .python-version                      # Python 버전 지정 (3.13)
├── .env                                 # LLM API 환경 변수 (Git 추적 제외)
├── README.md
├── src/
│   └── shorts_scenario/
│       ├── __init__.py                  # 패키지 엔트리포인트 (shorts-scenario CLI 스캐폴드)
│       └── scenario_collector.py        # 트렌드 수집, LLM 대본 생성, 파일 저장 배치 모듈
└── senario/                             # 배치 실행 시 자동 생성되는 결과 디렉터리
    ├── .processed_history.json          # 처리 완료 키워드 이력 (최근 500개 유지)
    └── YYYYMMDD_HHMMSS_01_<키워드>.json # 생성된 쇼츠 대본 JSON 파일
```

---

## 요구 사항

- Python `>= 3.13`
- [uv](https://docs.astral.sh/uv/) (권장 패키지 관리자)
- OpenAI 호환 Chat Completions API 키 및 엔드포인트

### 주요 의존성

| 패키지 | 버전 | 용도 |
| --- | --- | --- |
| `requests` | `>= 2.34.2` | Google Trends RSS 조회 및 LLM Chat Completions API 호출 |
| `python-dotenv` | `>= 1.2.4` | 프로젝트 루트 `.env` 파일 로드 |

---

## 설치 및 설정

### 1. 의존성 설치

```bash
uv sync
```

### 2. 환경 변수 설정 (`.env`)

프로젝트 루트에 `.env` 파일을 생성하고 아래 3개의 필수 값을 설정합니다.

```env
OPENAI_API_KEY=your_api_key_here
OPENAI_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
```

| 변수명 | 필수 여부 | 설명 |
| --- | --- | --- |
| `OPENAI_API_KEY` | 필수 | Bearer 인증에 사용할 API 키 |
| `OPENAI_BASE_URL` | 필수 | Chat Completions API 기본 URL (`{OPENAI_BASE_URL}/chat/completions`로 요청) |
| `LLM_MODEL` | 필수 | 사용할 LLM 모델명 (`gpt-5`, `o1`, `o3`, `o4` 접두사 모델은 `temperature` 미전송 및 `gpt-5`는 `reasoning_effort: "low"` 적용, 그 외 `temperature: 0.6`) |

> **참고**: `.env` 파일은 `.gitignore`에 포함되어 있어 Git에 커밋되지 않습니다.

---

## 사용 방법

### 기본 배치 실행

프로젝트 루트에서 아래 명령을 실행하면 Google Trends KR 상위 20개 키워드 중 미처리 항목을 순차 분석하여 유효한 쇼츠 대본 **최대 3개**를 `senario/` 폴더에 저장합니다.

```bash
uv run scenario
```

또는 모듈/스크립트 경로로 직접 실행할 수 있습니다.

```bash
uv run python -m shorts_scenario.scenario_collector
# 또는
uv run python src/shorts_scenario/scenario_collector.py
```

### 생성 개수 변경

Python 코드에서 `run_batch(target_count=...)`를 직접 호출해 목표 생성 개수를 조정할 수 있습니다.

```bash
uv run python -c "from shorts_scenario.scenario_collector import run_batch; run_batch(target_count=5)"
```

> **참고**: `pyproject.toml`에 정의된 `uv run shorts-scenario` (`shorts_scenario:main`)는 현재 `"Hello from shorts-scenario!"`를 출력하는 초기 스캐폴드 상태입니다. 실제 대본 수집 배치는 `uv run scenario` (`shorts_scenario.scenario_collector:run`)를 사용합니다.

---

## 동작 흐름

1. **트렌드 수집**: `https://trends.google.com/trending/rss?geo=KR`에서 최신 급상승 키워드 최대 20개와 관련 뉴스 헤드라인(항목당 최대 3개)을 파싱합니다.
2. **이력 확인**: `senario/.processed_history.json`을 읽어 이미 처리된 키워드는 건너뜁니다.
3. **LLM 대본 변환**: 시스템 프롬프트(`SYSTEM_PROMPT`)와 함께 `{OPENAI_BASE_URL}/chat/completions`에 `response_format: {"type": "json_object"}`로 요청합니다(타임아웃 120초). `401/403` 인증 오류 시 즉시 중단하며, 일시적 오류나 JSON 파싱 실패 시 1초 간격으로 최대 2회 재시도합니다.
4. **이력 기록 및 필터링**: 정상 응답을 받은 키워드만 이력에 기록되며(호출 실패 키워드는 기록하지 않음), 그중 `is_valid: true`인 결과만 저장 대상이 됩니다.
5. **파일 저장**: 유효한 대본을 `senario/YYYYMMDD_HHMMSS_{순번2자리}_{정제된_키워드}.json` 경로에 저장하며, `target_count`(기본 3개)에 도달하면 배치를 종료합니다.

---

## 출력 결과 형식

### 파일명 규칙

```text
senario/YYYYMMDD_HHMMSS_01_<정제된_키워드>.json
```

- 파일명에 사용할 수 없는 문자(`\ / * ? : " < > |`)와 공백은 `_`로 치환되며, 키워드 부분은 최대 30자로 잘립니다.

### JSON 스키마 예시

```json
{
  "created_at": "2026-12-02T11:30:00",
  "status": "pending",
  "is_valid": true,
  "original_keyword": "입력받은 원본 키워드",
  "pivot_angle": "전환한 과학/상식 주제 요약",
  "title": "클릭을 유도하는 유튜브 쇼츠 제목 (#Shorts 포함)",
  "scenes": [
    {
      "sentence": "1번 후킹 문장",
      "image_prompt": "vertical 9:16 cinematic photography, ..."
    },
    {
      "sentence": "2번 원리 설명 문장",
      "image_prompt": "vertical 9:16 cinematic photography, ..."
    }
  ]
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| `created_at` | `string` | 파일 생성 시각 (ISO 8601, 초 단위) |
| `status` | `string` | 후속 처리 상태 (기본값 `"pending"`, 렌더링 완료 시 `"rendered"` 등으로 활용) |
| `is_valid` | `boolean` | 지식·상식 콘텐츠 적합 여부 |
| `original_keyword` | `string` | 수집된 원본 트렌드 키워드 |
| `pivot_angle` | `string` | 뉴스 이슈에서 전환한 과학·생활 상식 각도 요약 |
| `title` | `string` | `#Shorts`가 포함된 유튜브 쇼츠 제목 |
| `scenes` | `array` | 5개 문장별 나레이션(`sentence`)과 9:16 영어 이미지 프롬프트(`image_prompt`) 목록 |

---

## 주요 함수 요약 (`scenario_collector.py`)

| 함수 | 설명 |
| --- | --- |
| `fetch_google_trends_kr(limit=15)` | Google Trends KR RSS를 조회해 키워드·트래픽·뉴스 헤드라인 목록 반환 |
| `get_llm_config()` | `.env`에서 `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL` 검증 및 반환 |
| `generate_scenario_from_trend(trend, max_retries=2)` | 트렌드 정보를 LLM에 전달해 JSON 대본 생성 및 코드펜스 제거/파싱 재시도 |
| `load_history()` / `save_history(history)` | `senario/.processed_history.json` 읽기 및 최근 500개 키워드 저장 |
| `sanitize_filename(text)` | 키워드에서 특수문자·공백을 제거해 안전한 파일명 생성(최대 30자) |
| `save_scenario_file(scenario, seq)` | `created_at`, `status` 메타데이터를 추가해 `senario/` 디렉터리에 JSON 저장 |
| `run_batch(target_count=3)` | 트렌드 수집부터 대본 저장까지의 전체 배치 파이프라인 실행 |
| `run()` | `scenario` CLI 스크립트 엔트리포인트 (`run_batch(target_count=10)` 호출) |

---

## 참고 사항

- **실행 경로**: 결과 디렉터리(`senario/`)는 현재 작업 디렉터리 기준 상대 경로(`Path("senario")`)로 생성되므로, 프로젝트 루트에서 실행하는 것을 권장합니다.
- **이력 초기화**: `is_valid: false`로 제외된 키워드도 중복 호출을 막기 위해 `senario/.processed_history.json`에 등록됩니다(일시적 LLM 호출 실패 키워드는 기록되지 않음). 특정 키워드를 다시 처리하려면 해당 파일에서 키워드를 제거하거나 파일을 삭제하세요.
- **결과물 버전 관리**: 현재 `.gitignore`에는 `senario/` 디렉터리가 포함되어 있지 않으므로, 생성된 대본 JSON을 Git 추적에서 제외하려면 `.gitignore`에 `senario/`를 추가하세요.
