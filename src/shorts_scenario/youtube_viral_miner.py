import json
import os
import re
from datetime import datetime, timedelta, timezone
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

BASE_URL = "https://www.googleapis.com/youtube/v3"

# 고자극 바이럴 탐색 시드 키워드
VIRAL_KEYWORDS = ["절대", "소름", "충격", "비밀", "당장", "의사들이"]
MIN_VIEWS = 500_000  # 최소 조회수 기준: 50만 회
DAYS_AGO = 90        # 최근 3개월(90일)


def get_youtube_api_key() -> str:
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        raise ValueError(".env 또는 환경변수에 YOUTUBE_API_KEY가 설정되지 않았습니다.")
    return api_key


def _youtube_get(endpoint: str, params: dict) -> dict:
    """YouTube Data API v3 GET 호출 및 오류 메시지 상세화"""
    query = {"key": get_youtube_api_key(), **params}
    resp = requests.get(f"{BASE_URL}/{endpoint}", params=query, timeout=15)
    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        detail = ""
        try:
            err = resp.json().get("error", {})
            detail = err.get("message", "")
        except ValueError:
            detail = resp.text[:300].strip()
        raise RuntimeError(
            f"YouTube API 오류 ({resp.status_code}, {endpoint}): {detail or e}"
        ) from e
    return resp.json()


def parse_iso8601_duration(duration_str: str) -> int:
    """ISO 8601 영상 길이(예: PT58S, PT1M15S, P1DT2H)를 초(int) 단위로 변환"""
    match = re.match(r"^P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", duration_str)
    if not match:
        return 0
    days = int(match.group(1) or 0)
    hours = int(match.group(2) or 0)
    minutes = int(match.group(3) or 0)
    seconds = int(match.group(4) or 0)
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def search_short_video_ids(keyword: str, published_after: str, max_results: int = 50) -> list[str]:
    """1단계: 키워드별 최근 3개월 내 조회수 순 쇼츠 후보 ID 수집"""
    params = {
        "part": "id",
        "q": f"{keyword} #Shorts",
        "type": "video",
        "videoDuration": "short",
        "regionCode": "KR",
        "relevanceLanguage": "ko",
        "order": "viewCount",
        "publishedAfter": published_after,
        "maxResults": max_results,
    }
    data = _youtube_get("search", params)
    items = data.get("items", [])
    return [item["id"]["videoId"] for item in items if "videoId" in item.get("id", {})]


def fetch_video_details(video_ids: list[str]) -> list[dict]:
    """2단계: 영상 상세 통계(조회수, 좋아요, 길이, 태그) 배치 조회"""
    details = []
    # API 규격상 50개씩 청크 분할 호출
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        params = {
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(chunk),
        }
        data = _youtube_get("videos", params)
        details.extend(data.get("items", []))
    return details


def fetch_channel_subscribers(channel_ids: list[str]) -> dict[str, int]:
    """3단계: 채널별 구독자 수 조회 (Outlier 판별용)"""
    sub_map = {}
    unique_ids = list(dict.fromkeys(cid for cid in channel_ids if cid))
    for i in range(0, len(unique_ids), 50):
        chunk = unique_ids[i : i + 50]
        params = {
            "part": "statistics",
            "id": ",".join(chunk),
        }
        data = _youtube_get("channels", params)
        for ch in data.get("items", []):
            stats = ch.get("statistics", {})
            if not stats.get("hiddenSubscriberCount", False):
                sub_map[ch["id"]] = int(stats.get("subscriberCount") or 0)
    return sub_map


def extract_topic_keywords(title: str, tags: list[str]) -> list[str]:
    """제목과 태그에서 불필요한 해시태그·기호를 걷어낸 핵심 주제어 추출"""
    cleaned_title = re.sub(r"#\S+|\[.*?\]|\(.*?\)|[^\w\s가-힣]", " ", title)
    words = [w for w in cleaned_title.split() if len(w) >= 2]
    # 상위 태그와 결합해 중복 제거
    combined = list(dict.fromkeys(words[:6] + [t for t in tags[:4] if len(t) >= 2]))
    return combined[:8]


def mine_viral_shorts() -> list[dict]:
    get_youtube_api_key()

    three_months_ago = (datetime.now(timezone.utc) - timedelta(days=DAYS_AGO)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    all_video_ids = []
    for kw in VIRAL_KEYWORDS:
        print(f"▶ 키워드 검색 중: '{kw}'...")
        ids = search_short_video_ids(kw, three_months_ago, max_results=50)
        all_video_ids.extend(ids)

    unique_video_ids = list(dict.fromkeys(all_video_ids))
    print(f"\n총 {len(unique_video_ids)}개 고유 영상 상세 통계 분석 중...")

    if not unique_video_ids:
        return []

    raw_videos = fetch_video_details(unique_video_ids)
    filtered_videos = []

    for v in raw_videos:
        stats = v.get("statistics", {})
        snippet = v.get("snippet", {})
        view_count = int(stats.get("viewCount") or 0)
        duration_sec = parse_iso8601_duration(v.get("contentDetails", {}).get("duration", ""))

        # 조건 검증: 조회수 50만 이상 & 쇼츠 길이(180초 이하)
        if view_count < MIN_VIEWS or duration_sec == 0 or duration_sec > 180:
            continue

        title = snippet.get("title", "")
        tags = snippet.get("tags", [])
        filtered_videos.append(
            {
                "video_id": v["id"],
                "url": f"https://www.youtube.com/shorts/{v['id']}",
                "title": title,
                "channel_title": snippet.get("channelTitle", ""),
                "channel_id": snippet.get("channelId", ""),
                "published_at": snippet.get("publishedAt", "")[:10],
                "duration_sec": duration_sec,
                "view_count": view_count,
                "like_count": int(stats.get("likeCount") or 0),
                "topic_keywords": extract_topic_keywords(title, tags),
            }
        )

    # 채널 구독자 수 결합 및 성과 배수(조회수 / 구독자수) 계산
    sub_map = fetch_channel_subscribers([v["channel_id"] for v in filtered_videos])
    for v in filtered_videos:
        subs = sub_map.get(v["channel_id"], 0)
        v["subscriber_count"] = subs
        v["viral_ratio"] = round(v["view_count"] / subs, 1) if subs > 0 else 0.0

    # 조회수 내림차순 정렬
    filtered_videos.sort(key=lambda x: x["view_count"], reverse=True)
    return filtered_videos

def run():
    results = mine_viral_shorts()
    
    output_path = Path("viral_shorts_benchmarks.json")
    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n✅ 조건 충족 바이럴 쇼츠 {len(results)}개 추출 완료 -> {output_path}\n")
    for idx, item in enumerate(results[:15], 1):
        outlier_badge = "🔥 [소형채널 떡상]" if 0 < item["subscriber_count"] <= 30000 else ""
        print(
            f"{idx:02d}. {outlier_badge} {item['title']}\n"
            f"    조회수: {item['view_count']:,}회 | 구독자: {item['subscriber_count']:,}명 "
            f"(배수: {item['viral_ratio']}x) | 주제어: {', '.join(item['topic_keywords'][:5])}\n"
            f"    링크: {item['url']}"
        )

if __name__ == "__main__":
    results = mine_viral_shorts()

    output_path = Path("viral_shorts_benchmarks.json")
    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n✅ 조건 충족 바이럴 쇼츠 {len(results)}개 추출 완료 -> {output_path}\n")
    for idx, item in enumerate(results[:15], 1):
        outlier_badge = "🔥 [소형채널 떡상]" if 0 < item["subscriber_count"] <= 30000 else ""
        print(
            f"{idx:02d}. {outlier_badge} {item['title']}\n"
            f"    조회수: {item['view_count']:,}회 | 구독자: {item['subscriber_count']:,}명 "
            f"(배수: {item['viral_ratio']}x) | 주제어: {', '.join(item['topic_keywords'][:5])}\n"
            f"    링크: {item['url']}"
        )