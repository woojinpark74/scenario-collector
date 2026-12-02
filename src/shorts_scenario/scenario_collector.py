import json
import os
import random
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
EXPECTED_SCENE_COUNT = 6

# 유튜브 실시간 연관 검색어 추출용 시드 키워드
'''
YOUTUBE_SEEDS = [
    "요즘 난리난 ",
    "최근 논란된 ",
    "알고보면 무서운 ",
    "과학적으로 밝혀진 ",
    "절대 먹으면 안되는 ",
    "의외로 모르는 ",
]
'''
YOUTUBE_SEEDS = [
    "절대 하면 안되는 ",
    "당장 버려야 하는 ",
    "의사들은 절대 안 먹는 ",
    "알고보면 소름돋는 ",
    "죽기 직전에 나타나는 ",
    "비행기에서 절대 ",
    "호텔에서 절대 ",
    "과학적으로 설명 안되는 ",
]

'''
SYSTEM_PROMPT = """
너는 실시간 트렌드 이슈를 '저작권과 명예훼손 위험이 없는 30초 지식·과학·생활 상식 숏폼 대본'으로 재해석하는 전문 쇼츠 PD다.
사용자가 [실시간 키워드], [수집 출처], [관련 뉴스 헤드라인]을 입력하면, 사건 자체를 보도하지 말고 그 현상 뒤에 숨겨진 과학적·생물학적·심리학적·경제적 원리를 찾아내어 누구나 흥미로워할 지식 콘텐츠로 각색하라.

[1. 안전성 및 저작권 필터링 규칙]
- 특정 연예인 사생활, 정당·정치적 갈등, 강력 범죄 사건의 구체적 묘사, 특정 기업·제품의 비방 요소는 대본에서 100% 제거하라.
- 뉴스 기사의 문장을 그대로 베끼지 말고, 해당 이슈가 촉발한 '보편적 궁금증(Why/How)'만 추출하여 완전히 새로운 문장으로 재창작하라.
- 만약 도저히 과학·생활·심리·역사 상식으로 전환할 수 없는 순수 가십이나 정치 이슈라면, JSON의 "is_valid": false로 반환하고 "reason"에 사유만 짧게 적어라.

[2. 대본 작성 및 후킹 규칙]
- 분량: 공백 포함 220~260자 내외 (성우가 읽었을 때 25~30초 분량).
- 구조: 반드시 정확히 5개의 문장으로 구성하라.
  * 1문장(후킹): 대중이 검색하거나 관심 가질 현상과 연결되는 강렬한 질문이나 반전 상식으로 시작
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
'''
SYSTEM_PROMPT = """
너는 평균 조회수 100만 회를 기록하는 대한민국 최고 수준의 도파민 숏폼 크리에이터다.
사용자가 [실시간 키워드]와 [관련 정보]를 주면, 지루한 백과사전식 설명을 절대 하지 말고, 시청자가 스크롤을 멈출 수밖에 없는 '충격·경고·폭로·극한 상황' 관점으로 비틀어 30초 대본을 작성하라.

[1. 고자극 카피라이팅 4대 원칙]
- 원칙 1 (첫 문장 충격파): 인사나 배경 설명 없이 첫 1초 만에 위기감, 금기, 혹은 배신감을 건드려라. ("~알고 계셨나요?" 같은 뻔한 질문 절대 금지)
  * 나쁜 예: "겨울철 정전기가 왜 발생하는지 알고 계셨나요?"
  * 좋은 예: "주유소에서 이 행동 한 번 잘못하면 차째로 폭발할 수 있습니다."
- 원칙 2 (구체적 공포/수치화): "건강에 안 좋다" 대신 "변기보다 세균이 200배 많다", "3초 만에 의식을 잃는다"처럼 감각적이고 극단적인 비유와 수치를 써라.
- 원칙 3 (빠른 호흡과 단문): 한 문장은 35자 이내로 짧고 날카롭게 끊어라. 접속사(그리고, 하지만, 따라서)를 줄이고 구어체로 내리꽂아라.
- 원칙 4 (법적 안전선 준수): 팩트에 기반한 과학·안전·심리·업계 원리만 다루되, 특정 브랜드명이나 실존 인물은 언급하지 마라. 전환 불가능한 순수 정치·연예 가십만 "is_valid": false 처리하라.

[2. 대본 구조 (총 6문장, 공백 포함 210~250자)]
- 1문장 [충격 후킹]: 경고, 금기, 혹은 반전 사실 직격탄
- 2문장 [상황 몰입]: 시청자 본인의 일상과 연결 ("당신도 어제 했을 행동입니다")
- 3~4문장 [핵심 메커니즘]: 왜 치명적이거나 소름 돋는지 핵심 원리 폭로
- 5문장 [극적 반전/심화]: 한 단계 더 들어간 충격 팩트
- 6문장 [행동 촉구]: 당장 해야 할 생존/대처법 1줄 요약

[3. 출력 JSON 포맷 (코드블록 없이 순수 JSON만 출력)]
- "is_valid": true인 경우, "scenes" 배열은 반드시 정확히 6개의 객체로 구성하라 (1문장당 1개 객체).
- 절대로 여러 문장을 하나의 "sentence"에 합치지 마라. 각 객체의 "sentence"에는 정확히 1개의 문장만 넣고, 그 문장에 대응하는 개별 "image_prompt"를 영어로 작성하라.
{
  "is_valid": true,
  "hook_type": "생존경고형 | 비밀폭로형 | 극한시뮬레이션 | 기괴한실화 중 택1",
  "original_keyword": "입력받은 키워드",
  "title": "클릭을 부르는 자극적 쇼츠 제목 (#Shorts 포함)",
  "scenes": [
    {
      "sentence": "1번 충격 후킹 문장 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "2번 상황 몰입 문장 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "3번 핵심 메커니즘 문장 1 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "4번 핵심 메커니즘 문장 2 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "5번 극적 반전/심화 문장 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "6번 행동 촉구 문장 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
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
# 2. 멀티 소스 트렌드 수집 (Google Trends + YouTube Autocomplete)
# ==========================================
def fetch_google_trends_kr(limit: int = 12) -> list[dict]:
    url = "https://trends.google.com/trending/rss?geo=KR"
    headers = {"User-Agent": "Mozilla/5.0 (ShortsScenarioBot/1.0)"}
    trends = []
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        ns = {"ht": "https://trends.google.com/trending/rss"}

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
                        "source": "google_trends",
                        "meta": f"트래픽 {traffic}",
                        "context": " / ".join(filter(None, news_titles[:3])),
                    }
                )
    except Exception as e:
        print(f"[Warn] Google Trends 수집 실패: {e}")
    return trends


def fetch_youtube_autocomplete(seeds: list[str], per_seed_limit: int = 4) -> list[dict]:
    url = "https://suggestqueries.google.com/complete/search"
    headers = {"User-Agent": "Mozilla/5.0 (ShortsScenarioBot/1.0)"}
    results = []

    # 매 실행마다 시드 순서를 섞어 다양성 확보
    sampled_seeds = random.sample(seeds, k=min(len(seeds), 3))
    for seed in sampled_seeds:
        try:
            params = {"client": "youtube", "ds": "yt", "q": seed, "hl": "ko", "gl": "kr"}
            resp = requests.get(url, params=params, headers=headers, timeout=5)
            resp.raise_for_status()

            text = resp.text
            start = text.find("(") + 1
            end = text.rfind(")")
            if start <= 0 or end <= start:
                continue

            data = json.loads(text[start:end])
            if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
                continue
            suggestions = [
                item[0].strip()
                for item in data[1]
                if isinstance(item, list) and item and isinstance(item[0], str)
            ]

            count = 0
            for kw in suggestions:
                # 시드 단어 자체와 동일한 결과는 제외
                if not kw or kw.lower() == seed.strip().lower():
                    continue
                results.append(
                    {
                        "keyword": kw,
                        "source": "youtube_autocomplete",
                        "meta": f"시드: '{seed.strip()}'",
                        "context": f"유튜브 실시간 검색 추천어 ({seed.strip()} 연관)",
                    }
                )
                count += 1
                if count >= per_seed_limit:
                    break
            time.sleep(0.3)  # 짧은 딜레이로 요청 제한 방지
        except Exception as e:
            print(f"[Warn] 유튜브 자동완성 수집 실패 ({seed.strip()}): {e}")

    return results


def collect_merged_trends(gt_limit: int = 12, yt_per_seed_limit: int = 4) -> list[dict]:
    gt_items = fetch_google_trends_kr(limit=gt_limit)
    yt_items = fetch_youtube_autocomplete(YOUTUBE_SEEDS, per_seed_limit=yt_per_seed_limit)

    merged = []
    seen_normalized = set()

    # Google Trends와 YouTube 자동완성을 교차 배치해 두 소스가 균형 있게 처리되도록 구성
    max_len = max(len(gt_items), len(yt_items))
    interleaved = []
    for i in range(max_len):
        if i < len(gt_items):
            interleaved.append(gt_items[i])
        if i < len(yt_items):
            interleaved.append(yt_items[i])

    for item in interleaved:
        norm_key = re.sub(r"\s+", "", item["keyword"]).lower()
        if norm_key and norm_key not in seen_normalized:
            seen_normalized.add(norm_key)
            merged.append(item)

    return merged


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


def _validate_scenario_data(data: object, expected_scenes: int = EXPECTED_SCENE_COUNT) -> tuple[bool, str]:
    if not isinstance(data, dict) or not isinstance(data.get("is_valid"), bool):
        return False, "is_valid(boolean) 필드 누락"
    if not data["is_valid"]:
        return True, ""

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != expected_scenes:
        actual = len(scenes) if isinstance(scenes, list) else type(scenes).__name__
        return False, f"scenes 개수 불일치 (기대: {expected_scenes}, 실제: {actual})"

    for idx, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            return False, f"scenes[{idx}]가 객체가 아님"
        if not isinstance(scene.get("sentence"), str) or not scene["sentence"].strip():
            return False, f"scenes[{idx}].sentence 누락 또는 빈 문자열"
        if not isinstance(scene.get("image_prompt"), str) or not scene["image_prompt"].strip():
            return False, f"scenes[{idx}].image_prompt 누락 또는 빈 문자열"

    return True, ""


def generate_scenario_from_trend(trend: dict, max_retries: int = 3) -> dict | None:
    api_key, base_url, model = get_llm_config()

    source = trend.get("source", "google_trends")
    meta = trend.get("meta") or (f"트래픽 {trend['traffic']}" if trend.get("traffic") else "")
    source_info = f"{source} ({meta})" if meta else source
    user_prompt = (
        f"[실시간 키워드]: {trend['keyword']}\n"
        f"[수집 출처]: {source_info}\n"
        f"[관련 뉴스 헤드라인]: {trend['context'] or '관련 헤드라인 없음'}"
    )

    base_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    payload: dict = {
        "model": model,
        "messages": base_messages,
        "response_format": {"type": "json_object"},
    }
    # gpt-5 / o-시리즈 추론 모델은 커스텀 temperature 미지원
    if model.startswith(("gpt-5", "o1", "o3", "o4")):
        if model.startswith("gpt-5"):
            payload["reasoning_effort"] = "low"
    else:
        payload["temperature"] = 0.6

    retry_hint: str | None = None
    for attempt in range(1, max_retries + 1):
        messages = list(base_messages)
        if retry_hint:
            messages.append({"role": "user", "content": retry_hint})
        attempt_payload = {**payload, "messages": messages}

        try:
            resp = requests.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=attempt_payload,
                timeout=120,
            )
            resp.raise_for_status()
            raw_content = resp.json()["choices"][0]["message"]["content"].strip()

            # 혹시 마크다운 코드펜스가 섞여 나올 경우 제거
            raw_content = re.sub(r"^```(?:json)?|```$", "", raw_content, flags=re.MULTILINE).strip()
            data = json.loads(raw_content)

            ok, reason = _validate_scenario_data(data)
            if ok:
                return data

            print(f"   [Warn] LLM 스키마 검증 실패 재시도 ({attempt}/{max_retries}): {reason}")
            retry_hint = (
                f"직전 응답 형식 오류({reason}). "
                f"is_valid가 true일 때 scenes 배열은 반드시 정확히 {EXPECTED_SCENE_COUNT}개의 객체로 분리하고, "
                "각 객체의 sentence에는 반드시 1문장만 넣어 유효한 JSON으로 다시 출력하라."
            )
            time.sleep(1)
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


def save_scenario_file(scenario: dict, trend: dict, seq: int) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_kw = sanitize_filename(scenario.get("original_keyword", "topic"))
    src_tag = "GT" if trend["source"] == "google_trends" else "YT"
    filename = f"{timestamp}_{seq:02d}_{src_tag}_{safe_kw}.json"
    filepath = SENARIO_DIR / filename

    payload = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "status": "pending",  # 추후 영상 렌더링 완료 시 'rendered'로 상태 변경 활용
        "source": trend["source"],
        "source_meta": trend["meta"],
        **scenario,
    }
    filepath.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return filepath


# ==========================================
# 메인 배치 실행
# ==========================================
def run_batch(target_count: int = 4):
    print("1. Google Trends + YouTube 자동완성 키워드 수집 중...")
    trends = collect_merged_trends()
    print(f"   ▶ 중복 제거 후 총 {len(trends)}개 후보 키워드 확보")
    history = load_history()

    saved_count = 0
    for trend in trends:
        if saved_count >= target_count:
            break

        kw = trend["keyword"]
        if kw in history:
            continue

        print(f"\n▶ [{trend['source']}] '{kw}' ({trend['meta']}) 분석 중...")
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
        saved_path = save_scenario_file(result, trend, saved_count)
        print(f"   ✔ 저장 완료: {saved_path}")
        print(f"     제목: {result.get('title')}")
        print(f"     각도: {result.get('pivot_angle')}")

    print(f"\n✅ 배치 완료: 총 {saved_count}개의 신규 대본이 '{SENARIO_DIR}/' 폴더에 저장되었습니다.")


def run():
    run_batch(target_count=5)


if __name__ == "__main__":
    # .env 파일의 OPENAI_API_KEY, OPENAI_BASE_URL, LLM_MODEL 설정을 사용합니다.
    run_batch(target_count=4)