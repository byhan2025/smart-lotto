import json
import math
import random
from collections import Counter
from pathlib import Path
from typing import List, Dict, Optional, Tuple


DATA_PATH = Path("/workspace/apps/smart-lotto/data/smok95_all.json")


def load_history(path: Path = DATA_PATH) -> List[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def calc_ac(nums: List[int]) -> int:
    diffs = {nums[j] - nums[i] for i in range(6) for j in range(i + 1, 6)}
    return len(diffs) - 5


def has_3_consecutive(nums: List[int]) -> bool:
    return any(nums[i] + 1 == nums[i + 1] and nums[i + 1] + 1 == nums[i + 2] for i in range(4))


def max_same_ending(nums: List[int]) -> int:
    return max(Counter(n % 10 for n in nums).values())


def is_paper_line(nums: List[int]) -> bool:
    """실제 로또 용지(가로 7칸 x 세로 7줄)에서 한 가로줄/세로줄에 4개 이상 몰리는 인기 수동 패턴 차단"""
    rows = Counter((n - 1) // 7 for n in nums)
    cols = Counter((n - 1) % 7 for n in nums)
    return max(rows.values()) >= 4 or max(cols.values()) >= 4


def is_arithmetic_seq(nums: List[int]) -> bool:
    """일정한 간격(등차)이 4개 이상 이어지는 패턴 차단 (예: 5,10,15,20)"""
    diffs = [nums[i + 1] - nums[i] for i in range(5)]
    for i in range(3):
        if diffs[i] == diffs[i + 1] == diffs[i + 2]:
            return True
    return False


def analyze_history(history: List[dict]) -> dict:
    total_draws = len(history)
    latest = history[-1]
    latest_nums = set(latest["numbers"])
    neighbor_nums = set()
    for n in latest_nums:
        if n - 1 >= 1:
            neighbor_nums.add(n - 1)
        if n + 1 <= 45:
            neighbor_nums.add(n + 1)
    neighbor_nums -= latest_nums

    recent15 = history[-15:]
    recent30 = history[-30:]
    freq_all = Counter(n for d in history for n in d["numbers"])
    freq15 = Counter(n for d in recent15 for n in d["numbers"])
    freq30 = Counter(n for d in recent30 for n in d["numbers"])

    # 마지막 출현 이후 미출현 회차 수(Coldness)
    last_seen = {}
    for idx, d in enumerate(history):
        for n in d["numbers"]:
            last_seen[n] = idx
    miss_gap = {n: (total_draws - 1 - last_seen.get(n, -1)) for n in range(1, 46)}

    hot = [n for n, _ in sorted(freq15.items(), key=lambda x: (-x[1], x[0]))[:10]]
    cold = [n for n, _ in sorted(miss_gap.items(), key=lambda x: (-x[1], x[0]))[:10]]

    return {
        "latest_draw": latest["draw_no"],
        "latest_date": latest["date"][:10],
        "latest_numbers": sorted(latest["numbers"]),
        "latest_bonus": latest["bonus_no"],
        "total_draws": total_draws,
        "hot_15": hot,
        "cold_gap": cold,
        "carryover": sorted(latest_nums),
        "neighbors": sorted(neighbor_nums),
        "freq_all": dict(freq_all),
        "freq_15": dict(freq15),
        "freq_30": dict(freq30),
        "miss_gap": miss_gap,
    }


def evaluate_combo(nums: List[int], strict: bool = True) -> Tuple[bool, int, List[str]]:
    """조합 검증 + 품질 점수(0~100) + 사유 반환"""
    s = sum(nums)
    odd = sum(1 for n in nums if n % 2 == 1)
    low = sum(1 for n in nums if n <= 22)
    ac = calc_ac(nums)
    decades = len({(n - 1) // 10 for n in nums})
    bday_cnt = sum(1 for n in nums if n <= 31)

    reasons = []
    if strict:
        if not (95 <= s <= 180):
            return False, 0, ["총합 범위 이탈"]
        if not (2 <= odd <= 4):
            return False, 0, ["홀짝 편중"]
        if not (2 <= low <= 4):
            return False, 0, ["고저 편중"]
        if ac < 7:
            return False, 0, ["AC 복잡도 미달"]
        if has_3_consecutive(nums):
            return False, 0, ["3연속 번호"]
        if max_same_ending(nums) >= 3:
            return False, 0, ["동일 끝수 3개 이상"]
        if decades < 3:
            return False, 0, ["번호대 편중"]
        if bday_cnt == 6:
            return False, 0, ["생일번호(1~31) 몰빵"]
        if is_paper_line(nums) or is_arithmetic_seq(nums):
            return False, 0, ["인기 수동 패턴(일직선/등차)"]

    score = 60
    if 115 <= s <= 165:
        score += 12
        reasons.append("황금총합")
    elif 95 <= s <= 180:
        score += 6
    if ac >= 8:
        score += 12
        reasons.append(f"고복잡도(AC {ac})")
    elif ac == 7:
        score += 7
    if odd == 3 and low == 3:
        score += 8
        reasons.append("완벽균형(3:3)")
    elif 2 <= odd <= 4 and 2 <= low <= 4:
        score += 4
    if decades >= 4:
        score += 5
        reasons.append(f"{decades}구간분산")
    if bday_cnt <= 4:
        score += 3
        reasons.append("독식우위")
    return True, min(100, score), reasons


def generate_smart_set(
    stats: dict,
    mode: str = "ev_balance",
    games_count: int = 5,
    fixed: Optional[List[int]] = None,
    excluded: Optional[List[int]] = None,
    seed: Optional[int] = None,
) -> dict:
    rng = random.Random(seed)
    fixed = sorted({n for n in (fixed or []) if 1 <= n <= 45})
    excluded = sorted({n for n in (excluded or []) if 1 <= n <= 45})

    conflict = sorted(set(fixed) & set(excluded))
    if conflict:
        return {"error": f"고정수와 제외수가 겹칩니다: {conflict}"}
    if len(fixed) > 5:
        return {"error": "고정수는 최대 5개까지 선택할 수 있습니다."}
    pool = [n for n in range(1, 46) if n not in fixed and n not in excluded]
    if len(pool) < 6 - len(fixed):
        return {"error": "제외수가 너무 많아 6개 번호를 뽑을 수 없습니다."}

    # 모드별 가중치 구성
    weights = {n: 1.0 for n in range(1, 46)}
    if mode == "stat_hybrid":
        for n in range(1, 46):
            f15 = stats["freq_15"].get(n, 0)
            gap = stats["miss_gap"].get(n, 0)
            carry = 0.15 if n in stats["carryover"] else 0.0
            # 핫넘버 + 장기미출현(8회 이상) 반등 + 이월수
            weights[n] = 1.0 + 0.08 * min(f15, 5) + (0.18 if gap >= 8 else 0.0) + carry
    elif mode == "ev_balance":
        # 32~45 고번호에 미세 가중치 (생일번호 몰림 자연 억제)
        for n in range(32, 46):
            weights[n] = 1.15

    # 축번호 휠링 모드: 고정수가 2개 미만이면 통계 상위 2개를 자동 축으로 설정
    anchor = list(fixed)
    if mode == "wheeling" and len(anchor) < 2:
        candidates = [n for n in stats["hot_15"] if n not in excluded and n not in anchor]
        for c in candidates:
            if len(anchor) < 2:
                anchor.append(c)
        anchor.sort()

    used_counts = Counter()
    games = []

    for g_idx in range(games_count):
        base_fixed = anchor if mode == "wheeling" else fixed
        g_pool = [n for n in pool if n not in base_fixed]
        needed = 6 - len(base_fixed)

        best_combo = None
        best_score = -1e9
        best_reasons = []

        # 엄격 필터로 180회 탐색, 고정수 제약으로 불가능하면 완화 폴백
        for strict in (True, False):
            if best_combo is not None:
                break
            tries = 220 if strict else 80
            for _ in range(tries):
                if mode == "coverage":
                    w = [weights[n] / (1.0 + 2.5 * used_counts[n]) for n in g_pool]
                elif mode == "wheeling":
                    w = [weights[n] / (1.0 + 1.4 * used_counts[n]) for n in g_pool]
                else:
                    w = [weights[n] / (1.0 + 1.1 * used_counts[n]) for n in g_pool]

                picked = set()
                while len(picked) < needed:
                    picked.add(rng.choices(g_pool, weights=w, k=1)[0])
                cand = sorted(list(base_fixed) + list(picked))

                ok, q_score, reasons = evaluate_combo(cand, strict=strict)
                if not ok:
                    continue
                overlap = sum(used_counts[n] for n in cand if n not in base_fixed)
                total_obj = q_score - overlap * (12 if mode == "coverage" else 5)
                if total_obj > best_score:
                    best_score = total_obj
                    best_combo = cand
                    best_reasons = reasons

        games.append({
            "label": chr(65 + g_idx),
            "numbers": best_combo,
            "sum": sum(best_combo),
            "ac": calc_ac(best_combo),
            "odd": sum(1 for n in best_combo if n % 2 == 1),
            "quality_score": max(0, min(100, int(best_score + 15))),
            "reasons": best_reasons,
        })
        for n in best_combo:
            used_counts[n] += 1

    unique_count = len({n for g in games for n in g["numbers"]})
    return {
        "mode": mode,
        "anchor_used": anchor if mode == "wheeling" else fixed,
        "unique_coverage": unique_count,
        "total_slots": games_count * 6,
        "games": games,
    }


if __name__ == "__main__":
    hist = load_history()
    st = analyze_history(hist)
    print(f"기준 회차: {st['latest_draw']}회 ({st['latest_date']}) -> {st['latest_numbers']} + {st['latest_bonus']}")
    print(f"최근15회 핫넘버: {st['hot_15']}")
    print(f"장기 미출현 콜드: {st['cold_gap']}")
    for m in ("ev_balance", "coverage", "wheeling", "stat_hybrid"):
        res = generate_smart_set(st, mode=m, games_count=5, seed=1253)
        print(f"\n[{m}] 고유번호 커버리지: {res['unique_coverage']}/{res['total_slots']}개 (축: {res['anchor_used']})")
        for g in res["games"]:
            print(f"  {g['label']}: {g['numbers']} | 합:{g['sum']} AC:{g['ac']} 홀짝:{g['odd']}:{6-g['odd']} | {', '.join(g['reasons'])}")
