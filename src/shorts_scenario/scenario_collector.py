import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
import requests
from dotenv import load_dotenv

# 프로젝트 루트의 .env 설정 로드
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=True)
else:
    load_dotenv()

# 저장 경로 및 이력 관리 설정 (요청하신 폴더명 'senario' 사용)
SENARIO_DIR = Path("senario")
SENARIO_DIR.mkdir(exist_ok=True)
HISTORY_FILE = SENARIO_DIR / ".processed_history.json"

SYSTEM_PROMPT = """
너는 실시간 트렌드 이슈를 '저작권과 명예훼손 위험이 없는 30초 지식·과학·생활 상식 숏폼 대본'으로 재해석하는 전문 쇼츠 PD다.
사용자가 [실시간 키워드]와 [관련 뉴스 헤드라인]을 입력하면, 사건 자체를 보도하지 말고 그 현상 뒤에 숨겨진 과학적·생물학적·심리학적·경제적 원리를 찾아내어 누구나 흥미로워할 지식 콘텐츠로 각색하라.

[1. 안전성 및 저작권 필터링 규칙]
- 특정 연예인 사생활, 정당·정치적 갈등, 강력 범죄 사건의 구체적 묘사, 특정 기업·제품의 비방 요소는 대본에서 100% 제거하라.
- 뉴스 기사의 문장을 그대로 베끼지 말고, 해당 이슈가 촉발한 '보편적 궁금증(Why/How)'만 추출하여 완전히 새로운 문장으로 재창작하라.
- 만약 도저히 과학·생활·심리·역사 상식으로 전환할 수 없는 순수 가십이나 정치 이슈라면, JSON의 "is_valid": false로 반환하고 "reason"에 사유만 짧게 적어라.

[2. 대본 작성 및 후킹 규칙]
- 분량: 공백 포함 220~260자 내외 (성우가 읽었을 때 25~30초 분량).
- 구조: 반드시 정확히 5개의 문장으로 구성하라.
  * 1문장(후킹): 대중이 방금 뉴스에서 본 현상과 연결되는 강렬한 질문이나 반전 상식으로 시작
  * 2~4문장(원리 설명): 핵심 과학·생물·생활 원리를 직관적인 비유로 설명
  * 5문장(여운/실용 팁): 일상에서 바로 써먹을 수 있는 대처법이나 놀라운 결론으로 마무리
- 표기: 지문, 괄호, 이모지, 특수기호, 해시태그 없이 성우가 소리 내어 읽을 순수 한글 문장만 작성하라.

[3. 출력 포맷 규칙]
- 마크다운 코드 블록(```json)이나 부연 설명 없이 오직 유효한 JSON 객체만 출력하라.
- 각 문장에 매칭되는 image_prompt는 특정 인물이나 브랜드 로고가 없는 시네마틱 9:16 세로형 영어 묘사로 작성하라.

{
  "is_valid": true,
  "original_keyword": "입력받은 원본 키워드",
  "pivot_angle": "전환한 과학/상식 주제 요약",
  "title": "클릭을 유도하는 유튜브 쇼츠 제목 (#Shorts 포함)",
  "scenes": [
    {
      "sentence": "1번 후킹 문장",
      "image_prompt": "vertical 9:16 cinematic photography, ..."
    }
  ]
}
""".strip()


# ==========================================
# 1. 처리 이력 관리 (중복 생성 방지)
# ==========================================
def load_history() -> set[str]:
    if HISTORY_FILE.exists():
        return set(json.loads(HISTORY_FILE.read_text(encoding="utf-8")))
    return set()


def save_history(history: set[str]):
    # 최근 500개 키워드 유지
    HISTORY_FILE.write_text(
        json.dumps(list(history)[-500:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ==========================================
# 2. 트렌드 키워드 수집 (Google Trends KR RSS)
# ==========================================
def fetch_google_trends_kr(limit: int = 15) -> list[dict]:
    url = "https://trends.google.com/trending/rss?geo=KR"
    headers = {"User-Agent": "Mozilla/5.0 (ShortsScenarioBot/1.0)"}
    resp = requests.get(url, headers=headers, timeout=10)
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    ns = {"ht": "https://trends.google.com/trending/rss"}
    trends = []

    for item in root.findall(".//item")[:limit]:
        keyword = item.findtext("title", default="").strip()
        traffic = item.findtext("ht:approx_traffic", default="", namespaces=ns)
        news_titles = [
            n.findtext("ht:news_item_title", default="", namespaces=ns)
            for n in item.findall("ht:news_item", namespaces=ns)
        ]
        if keyword:
            trends.append(
                {
                    "keyword": keyword,
                    "traffic": traffic,
                    "context": " / ".join(filter(None, news_titles[:3])),
                }
            )
    return trends


# ==========================================
# 3. LLM 대본 생성 및 JSON 파싱
# ==========================================
def get_llm_config() -> tuple[str, str, str]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = os.getenv("OPENAI_BASE_URL", "").strip().rstrip("/")
    model = os.getenv("LLM_MODEL", "").strip()

    missing = [
        name
        for name, val in (
            ("OPENAI_API_KEY", api_key),
            ("OPENAI_BASE_URL", base_url),
            ("LLM_MODEL", model),
        )
        if not val
    ]
    if missing:
        raise ValueError(f".env에 필수 설정값이 없습니다: {', '.join(missing)}")

    return api_key, base_url, model


def generate_scenario_from_trend(trend: dict, max_retries: int = 2) -> dict | None:
    api_key, base_url, model = get_llm_config()

    user_prompt = (
        f"[실시간 키워드]: {trend['keyword']}\n"
        f"[관련 뉴스 헤드라인]: {trend['context'] or '관련 헤드라인 없음'}"
    )

    payload: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }
    # gpt-5 / o-시리즈 추론 모델은 커스텀 temperature 미지원
    if model.startswith(("gpt-5", "o1", "o3", "o4")):
        if model.startswith("gpt-5"):
            payload["reasoning_effort"] = "low"
    else:
        payload["temperature"] = 0.6

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=120,
            )
            resp.raise_for_status()
            raw_content = resp.json()["choices"][0]["message"]["content"].strip()

            # 혹시 마크다운 코드펜스가 섞여 나올 경우 제거
            raw_content = re.sub(r"^```(?:json)?|```$", "", raw_content, flags=re.MULTILINE).strip()
            data = json.loads(raw_content)

            if "is_valid" in data:
                return data
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            detail = e.response.text[:300].strip() if e.response is not None else ""
            if status in (401, 403):
                raise RuntimeError(f"LLM API 인증 오류 ({status}): {detail or e}") from e
            print(f"   [Warn] LLM HTTP 오류 재시도 ({attempt}/{max_retries}): {e} {detail}")
            time.sleep(1)
        except Exception as e:
            print(f"   [Warn] LLM 응답 파싱 재시도 ({attempt}/{max_retries}): {e}")
            time.sleep(1)

    return None


# ==========================================
# 4. 파일명 정제 및 senario 폴더 저장
# ==========================================
def sanitize_filename(text: str) -> str:
    cleaned = re.sub(r'[\\/*?:"<>|\s]+', "_", text.strip())
    return cleaned[:30].strip("_")


def save_scenario_file(scenario: dict, seq: int) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_kw = sanitize_filename(scenario.get("original_keyword", "topic"))
    filename = f"{timestamp}_{seq:02d}_{safe_kw}.json"
    filepath = SENARIO_DIR / filename

    payload = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "status": "pending",  # 추후 영상 렌더링 완료 시 'rendered'로 상태 변경 활용
        **scenario,
    }
    filepath.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return filepath


# ==========================================
# 메인 배치 실행
# ==========================================
def run_batch(target_count: int = 3):
    print("1. 실시간 급상승 트렌드 수집 중...")
    trends = fetch_google_trends_kr(limit=20)
    history = load_history()

    saved_count = 0
    for trend in trends:
        if saved_count >= target_count:
            break

        kw = trend["keyword"]
        if kw in history:
            continue

        print(f"\n▶ 키워드 분석 중: '{kw}' (트래픽: {trend['traffic']})")
        result = generate_scenario_from_trend(trend)

        if not result:
            print("   ✖ LLM 변환 실패로 건너뜁니다. (이력에는 기록하지 않음)")
            continue

        # 정상 응답을 받은 키워드만 처리 완료 이력에 등록 (재시도 방지)
        history.add(kw)
        save_history(history)

        if not result.get("is_valid"):
            print(f"   ✖ 상식 콘텐츠 부적합 제외: {result.get('reason', '가십/정치 이슈')}")
            continue

        saved_count += 1
        saved_path = save_scenario_file(result, saved_count)
        print(f"   ✔ 저장 완료: {saved_path}")
        print(f"     제목: {result.get('title')}")
        print(f"     각도: {result.get('pivot_angle')}")

    print(f"\n✅ 배치 완료: 총 {saved_count}개의 신규 대본이 '{SENARIO_DIR}/' 폴더에 저장되었습니다.")


def run():
    run_batch(target_count=10)

if __name__ == "__main__":
    # .env 파일의 OPENAI_API_KEY, OPENAI_BASE_URL, LLM_MODEL 설정을 사용합니다.
    run_batch(target_count=3)