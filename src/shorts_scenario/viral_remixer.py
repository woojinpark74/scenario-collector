import json
import os
import re
import time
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

BENCHMARK_FILE = Path("viral_shorts_benchmarks.json")
SENARIO_DIR = Path("senario")
SENARIO_DIR.mkdir(exist_ok=True)
HISTORY_FILE = SENARIO_DIR / ".benchmarked_videos.json"
EXPECTED_SCENE_COUNT = 6

REMIX_SYSTEM_PROMPT = """
너는 유튜브 쇼츠 흥행 공식을 꿰뚫고 있는 100만 구독자 숏폼 크리에이터이자 카피라이터다.
사용자가 제공하는 [벤치마킹 원본 제목]과 [핵심 주제어]는 최근 소형 채널에서도 폭발적인 조회수를 기록한 검증된 소재다.

너의 임무는 원본의 '후킹 구조와 심리적 자극 포인트(공포, 손실회피, 호기심, 반전)'만 벤치마킹하되,
저작권이나 '재사용된 콘텐츠' 문제가 전혀 발생하지 않도록 **완전히 새로운 사례·비유·심화 원리로 재창작한 30초 쇼츠 대본**을 만드는 것이다.

[1. 재창작 및 저작권 회피 절대 규칙]
- 원본 제목의 문장 구조를 그대로 베끼지 마라.
- 원본이 다뤘을 법한 1차원적 사례 대신, 한 단계 더 깊거나 의외인 제2의 과학·생물·생활·심리 사례로 각도를 비틀어라.
- 특정 연예인, 정치, 범죄 사건, 특정 기업·제품 비방 요소가 포함된 소재라면 즉시 "is_valid": false를 반환하라.

[2. 고자극 대본 작성 규칙 (총 6문장, 공백 포함 210~250자)]
- 1문장 [충격 후킹]: 스크롤을 즉시 멈추게 하는 경고, 금기, 또는 인지부조화 질문 ("~알고 계셨나요?" 금지)
- 2문장 [일상 연결]: 시청자 본인의 경험과 직결되는 몰입 문장
- 3~4문장 [핵심 원리 폭로]: 구체적인 수치와 직관적인 비유로 숨겨진 메커니즘 설명
- 5문장 [반전/심화 팩트]: 대부분의 사람이 반대로 알고 있는 결정적 한 방
- 6문장 [행동 촉구]: 당장 적용할 수 있는 생존·대처 팁 1줄 요약
- 표기: 지문, 괄호, 이모지, 특수기호, 해시태그 없이 성우가 소리 내어 읽을 순수 한글 문장만 작성하라.

[3. 출력 JSON 스키마 (코드블록 없이 순수 JSON만 출력)]
- "is_valid": true인 경우, "scenes" 배열은 반드시 정확히 6개의 객체로 구성하라 (1문장당 1개 객체).
- 절대로 여러 문장을 하나의 "sentence"에 합치지 마라. 각 객체의 "sentence"에는 정확히 1개의 문장만 넣고, 그 문장에 대응하는 개별 "image_prompt"를 영어로 작성하라.
{
  "is_valid": true,
  "hook_type": "생존경고형 | 비밀폭로형 | 극한시뮬레이션 | 기괴한실화 중 택1",
  "remix_angle": "원본에서 어떻게 각도를 비틀어 재창작했는지 1줄 요약",
  "title": "클릭을 부르는 새로운 쇼츠 제목 (#Shorts 포함)",
  "scenes": [
    {
      "sentence": "1번 충격 후킹 문장 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "2번 일상 연결 문장 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "3번 핵심 원리 폭로 문장 1 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "4번 핵심 원리 폭로 문장 2 (1문장만)",
      "image_prompt": "vertical 9:16 dramatic cinematic shot, high contrast, moody lighting, ..."
    },
    {
      "sentence": "5번 반전/심화 팩트 문장 (1문장만)",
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
# 1. 처리 이력 관리 (video_id 기준)
# ==========================================
def load_processed_ids() -> set[str]:
    if HISTORY_FILE.exists():
        return set(json.loads(HISTORY_FILE.read_text(encoding="utf-8")))
    return set()


def save_processed_ids(video_ids: set[str]):
    HISTORY_FILE.write_text(
        json.dumps(list(video_ids)[-1000:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ==========================================
# 2. 벤치마크 로드 및 성과 배수(viral_ratio) 기준 선별
# ==========================================
def load_top_benchmarks(min_ratio: float = 5.0) -> list[dict]:
    if not BENCHMARK_FILE.exists():
        raise FileNotFoundError(
            f"'{BENCHMARK_FILE}' 파일이 없습니다. 먼저 youtube_viral_miner.py를 실행하세요."
        )

    items = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    processed = load_processed_ids()

    # 미처리 항목 필터링
    candidates = [v for v in items if v.get("video_id") not in processed]

    # viral_ratio 높은 순으로 정렬 (배수가 0인 경우 조회수 보조 정렬)
    candidates.sort(
        key=lambda x: (x.get("viral_ratio", 0.0), x.get("view_count", 0)),
        reverse=True,
    )

    high_ratio = [v for v in candidates if v.get("viral_ratio", 0.0) >= min_ratio]
    return high_ratio if high_ratio else candidates


# ==========================================
# 3. LLM 기반 새로운 각도 재창작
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


def _validate_remix_data(data: object, expected_scenes: int = EXPECTED_SCENE_COUNT) -> tuple[bool, str]:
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


def remix_viral_item(item: dict, max_retries: int = 3) -> dict | None:
    api_key, base_url, model = get_llm_config()

    keywords_str = ", ".join(item.get("topic_keywords", []))
    user_prompt = (
        f"[벤치마킹 원본 제목]: {item['title']}\n"
        f"[핵심 주제어]: {keywords_str}\n"
        f"[성과 지표]: 구독자 {item.get('subscriber_count', 0):,}명 대비 "
        f"조회수 {item.get('view_count', 0):,}회 (성과 배수 {item.get('viral_ratio', 0)}배)"
    )

    base_messages = [
        {"role": "system", "content": REMIX_SYSTEM_PROMPT},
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
        payload["temperature"] = 0.75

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
            raw_content = re.sub(
                r"^```(?:json)?|```$", "", raw_content, flags=re.MULTILINE
            ).strip()
            data = json.loads(raw_content)

            ok, reason = _validate_remix_data(data)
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
# 4. senario 폴더에 저장
# ==========================================
def sanitize_filename(text: str) -> str:
    cleaned = re.sub(r'[\\/*?:"<>|\s]+', "_", text.strip())
    return cleaned[:28].strip("_")


def save_remixed_scenario(remixed: dict, source_item: dict, seq: int) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_title = sanitize_filename(remixed.get("title") or "remix") or "remix"
    filename = f"{timestamp}_{seq:02d}_RMX_{safe_title}.json"
    filepath = SENARIO_DIR / filename

    payload = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "status": "pending",
        "source": "youtube_viral_remix",
        "benchmark_ref": {
            "video_id": source_item["video_id"],
            "original_title": source_item["title"],
            "view_count": source_item["view_count"],
            "viral_ratio": source_item["viral_ratio"],
        },
        **remixed,
    }
    filepath.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return filepath


# ==========================================
# 메인 실행
# ==========================================
def run_remix_batch(target_count: int = 5, min_ratio: float = 5.0):
    print("1. 바이럴 벤치마크 데이터 로드 및 성과 배수 순 정렬 중...")
    candidates = load_top_benchmarks(min_ratio=min_ratio)
    print(f"   ▶ 재창작 후보 {len(candidates)}개 확보")

    processed_ids = load_processed_ids()
    saved_count = 0

    for item in candidates:
        if saved_count >= target_count:
            break

        vid = item["video_id"]
        print(
            f"\n▶ 벤치마킹 분석 ({item['viral_ratio']}x | {item['view_count']:,}뷰): "
            f"{item['title']}"
        )

        remixed = remix_viral_item(item)

        if not remixed:
            print("   ✖ LLM 변환 실패로 건너뜁니다. (이력에는 기록하지 않음)")
            continue

        # 정상 응답을 받은 영상만 처리 완료 이력에 등록 (재시도 방지)
        processed_ids.add(vid)
        save_processed_ids(processed_ids)

        if not remixed.get("is_valid"):
            print("   ✖ 저작권·정책상 부적합 소재 제외")
            continue

        saved_count += 1
        saved_path = save_remixed_scenario(remixed, item, saved_count)
        print(f"   ✔ 재창작 대본 저장 완료: {saved_path}")
        print(f"     새 제목: {remixed.get('title')}")
        print(f"     비틀기 각도: {remixed.get('remix_angle')}")

    print(
        f"\n✅ 배치 완료: 총 {saved_count}개의 고자극 재창작 대본이 '{SENARIO_DIR}/' 폴더에 저장되었습니다."
    )

def run():
    run_remix_batch(target_count=5, min_ratio=5.0)

if __name__ == "__main__":
    run_remix_batch(target_count=5, min_ratio=5.0)