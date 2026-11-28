#!/usr/bin/env python3
"""
1~최신 회차 실데이터 기반 베이지안 확률 + 마르코프 전이행렬 + 8대 통계 자동 학습기
및 index.html 빌드/갱신 스크립트
"""
import json
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path("/workspace/apps/smart-lotto")
DATA_FILE = ROOT / "data" / "smok95_all.json"
INDEX_FILE = ROOT / "index.html"
ALL_JSON_URL = "https://smok95.github.io/lotto/results/all.json"

PRIMES = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43}


def fetch_latest_if_available():
    try:
        req = urllib.request.Request(ALL_JSON_URL, headers={"User-Agent": "smart-lotto-trainer/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw)
            if isinstance(parsed, list) and len(parsed) >= 1200:
                DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
                DATA_FILE.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                return parsed
    except Exception:
        pass
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def train_stats(hist):
    hist = sorted(hist, key=lambda x: x["draw_no"])
    N = len(hist)
    latest = hist[-1]
    latest_nums = sorted(latest["numbers"])

    # 1. 베이지안 사후 출현 확률 (Dirichlet prior alpha=2.0)
    alpha = 2.0
    total_counts = Counter()
    for d in hist:
        for n in d["numbers"]:
            total_counts[n] += 1
    bayes_prob = {
        n: round((total_counts[n] + alpha) / (N * 6 + 45 * alpha) * 45, 4)
        for n in range(1, 46)
    }

    # 2. 1차 마르코프 전이행렬: P(j in next | i in prev)
    co_from_prev = {i: Counter() for i in range(1, 46)}
    prev_occ = Counter()
    for idx in range(1, N):
        prev_n = hist[idx - 1]["numbers"]
        curr_n = hist[idx]["numbers"]
        for p in prev_n:
            prev_occ[p] += 1
            for c in curr_n:
                co_from_prev[p][c] += 1

    # 직전 회차 번호들이 주어졌을 때 각 번호(1~45)의 마르코프 전이 점수
    markov_scores = {}
    for c in range(1, 46):
        s = 0.0
        for p in latest_nums:
            # 라플라스 스무딩 전이율 / 기댓값(6/45=0.1333)
            rate = (co_from_prev[p][c] + 1.0) / (prev_occ[p] + 7.5)
            s += rate / (6 / 45)
        markov_scores[c] = round(s / 6.0, 4)

    # 3. 최근 15회 핫넘버 & 미출현 갭
    freq_15 = Counter()
    for d in hist[-15:]:
        for n in d["numbers"]:
            freq_15[n] += 1
    miss_gap = {}
    for n in range(1, 46):
        gap = 0
        for d in reversed(hist):
            if n in d["numbers"]:
                break
            gap += 1
        miss_gap[n] = gap

    hot_15 = [n for n, _ in sorted(freq_15.items(), key=lambda x: (-x[1], x[0]))]
    cold_gap = [n for n, _ in sorted(miss_gap.items(), key=lambda x: (-x[1], x[0]))]

    neighbors = set()
    for x in latest_nums:
        if x > 1:
            neighbors.add(x - 1)
        if x < 45:
            neighbors.add(x + 1)
    neighbors -= set(latest_nums)

    # 4. 역대 궁합수 Top 25
    pair_counts = Counter()
    for d in hist:
        nums = sorted(d["numbers"])
        for i in range(6):
            for j in range(i + 1, 6):
                pair_counts[(nums[i], nums[j])] += 1
    top_pairs = [[a, b, c] for (a, b), c in pair_counts.most_common(25)]

    return {
        "latest_draw": latest["draw_no"],
        "latest_date": latest["date"][:10],
        "latest_numbers": latest_nums,
        "latest_bonus": latest["bonus_no"],
        "total_draws": N,
        "hot_15": hot_15,
        "cold_gap": cold_gap,
        "carryover": latest_nums,
        "neighbors": sorted(neighbors),
        "freq_15": {str(k): v for k, v in freq_15.items()},
        "miss_gap": {str(k): v for k, v in miss_gap.items()},
        "bayes_prob": bayes_prob,
        "markov_scores": markov_scores,
        "top_pairs": top_pairs,
    }


def update_index_html(stats):
    html = INDEX_FILE.read_text(encoding="utf-8")
    # STATS JSON 치환
    import re
    new_json = json.dumps(stats, ensure_ascii=False)
    html, n1 = re.subn(r"const STATS = \{.*?\};", f"const STATS = {new_json};", html, count=1, flags=re.S)
    if n1 != 1:
        raise RuntimeError("Failed to replace STATS in index.html")
    # 헤더 회차 표기 갱신
    html = re.sub(r"역대 \d+회 당첨 통계", f"역대 {stats['latest_draw']}회 당첨 통계", html)
    html = re.sub(r"지난주\(\d+회\) 당첨번호", f"지난주({stats['latest_draw']}회) 당첨번호", html)
    nums_str = " · ".join(map(str, stats["latest_numbers"])) + f" + 보너스 {stats['latest_bonus']}"
    html = re.sub(
        r'(<div style="font-size:13px; font-weight:800; color:#fff;">\s*)(.*?)(\s*</div>)',
        rf"\g<1>{nums_str}\g<3>",
        html,
        count=1,
        flags=re.S,
    )
    INDEX_FILE.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    hist = fetch_latest_if_available()
    stats = train_stats(hist)
    update_index_html(stats)
    print(f"Trained brain on {stats['total_draws']} draws (latest={stats['latest_draw']})")
