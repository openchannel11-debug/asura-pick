"""betman 프로토 승부식(G101) 수집 -> site/data.json  (stdlib only, 국내 IP에서 실행)

usage:
  python collector/collect.py                  # 2025년~올해 수집, site/data.json 작성
  python collector/collect.py --from-year 2026 # 시작 연도 지정
  python collector/collect.py --selfcheck      # collector/fixtures 로 집계 검증 (네트워크 없음)
"""
import argparse, json, math, os, sys, time, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "site", "data.json")
PAST = os.path.join(ROOT, "site", "past")  # 지난 회차 복기용 <gmTs>.json
N_PAST = 10
FIX = os.path.join(ROOT, "collector", "fixtures")
KST = timezone(timedelta(hours=9))
URL = "https://www.betman.co.kr/buyPsblGame/gameInfoInq.do"
HEADERS = {"Content-Type": "application/json; charset=UTF-8", "X-Requested-With": "XMLHttpRequest",
           "User-Agent": "Mozilla/5.0", "Referer": "https://www.betman.co.kr/main/mainPage/gamebuy/gameSlip.do"}
OPEN = {"0", "1", "2", None}          # protoStatus: 발매전(0/1/null), 발매중(2)
RES = {"0": "W", "1": "D", "2": "L"}  # gameResult -> 적중 열 ('4' 특례/취소는 제외)
TBD = "미정"
# 250001~260045 응답은 betTypNm/betNm/winTxt 가 비어 있고 유형이 handi 코드로만 온다.
# (itemCode, handi) -> (betTypNm, betNm). 무 배당 유무·기준점·스코어 형태로 신형식과 대조해 정함.
# 야구 16/18/19 는 전반(5회) 상품: 16 의 스코어가 같은 경기 승패(0) 스코어와 다르다.
_S = {"SC": "축구", "BK": "농구", "BS": "야구", "VL": "배구"}
OLD = {(s, 0): ("승무패" if s == "SC" else "일반 승패", f"{n} {'승무패' if s == 'SC' else '승패'}") for s, n in _S.items()}
OLD |= {(s, 9): ("일반 언더오버", f"{n} 언더오버") for s, n in _S.items()}
OLD |= {(s, 5): ("일반 홀짝", f"{n} SUM") for s, n in _S.items()}
OLD |= {("SC", 2): ("일반 정수핸디캡", "축구 핸디캡"), ("BK", 2): ("일반 소수핸디캡", "농구 핸디캡"),
        ("VL", 2): ("일반 세트핸디캡", "배구 세트핸디캡"), ("BS", 2): ("일반 소수핸디캡", "야구 핸디캡"),
        ("SC", 12): ("일반 소수핸디캡", "축구 소수핸디캡"), ("BK", 14): ("승N패", "농구 승5패"), ("BS", 13): ("승N패", "야구 승1패"),
        ("BS", 16): ("승무패", "야구 전반 승무패"), ("BS", 18): ("일반 소수핸디캡", "야구 전반 핸디캡"),
        ("BS", 19): ("일반 언더오버", "야구 전반 언더오버")}


def fetch(ts):
    body = json.dumps({"gmId": "G101", "gmTs": ts, "gameYear": "",
                       "_sbmInfo": {"_sbmInfo": {"debugMode": "false"}}}).encode()
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body, HEADERS), timeout=20) as r:
                return json.loads(r.read())
        except Exception as e:
            if i == 3:
                raise
            print(f"  retry {ts}: {e!r}", file=sys.stderr)
            time.sleep(2 * (i + 1))


def rows(resp):
    cs = resp.get("compSchedules") or {}
    return [dict(zip(cs.get("keys") or [], d)) for d in cs.get("datas") or []]


def is_closed(resp, now_ms):
    rs = rows(resp)
    if not rs or any(r["protoStatus"] in OPEN for r in rs):
        return False
    # 마감 후 결과 대기 중인 행(gameResult null)이 있으면 아직 캐시하지 않는다. 결과발표일+3일 지나면 그대로 확정.
    done_at = (resp.get("currentLottery") or {}).get("gameResultDate") or 0
    return all(r["gameResult"] is not None for r in rs) or now_ms > done_at + 3 * 86400000


def collect(from_year):
    os.makedirs(RAW, exist_ok=True)
    now = datetime.now(KST)
    now_ms = int(now.timestamp() * 1000)
    rounds, fetched, cached, ranges = {}, 0, 0, {}
    for year in range(from_year, now.year + 2):  # +1: 12월 말에 다음 해 1회차가 열릴 수 있음
        ts = year % 100 * 10000 + 1
        while True:
            path = os.path.join(RAW, f"G101_{ts}.json")
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    rounds[ts] = json.load(f)
                cached += 1
            else:
                time.sleep(0.5)
                d = fetch(ts)
                fetched += 1
                if (d.get("rsMsg") or {}).get("statusCode") != "S" or not rows(d):
                    break
                rounds[ts] = d
                if is_closed(d, now_ms):
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(d, f, ensure_ascii=False)
            ranges.setdefault(year, [ts, ts])[1] = ts
            ts += 1
    return rounds, fetched, cached, ranges


def bucket(odds):  # site/recommend.js bucket() 과 동일 규칙 (1e-9: 2.3*10=22.999… 방지)
    if odds >= 10:
        return "10.0"
    step = 10 if odds < 3 else 2
    return f"{math.floor(odds * step + 1e-9) / step:.1f}"


def bet_type(r):  # -> (betTypNm, betNm)
    if r["betTypNm"]:
        return r["betTypNm"], r["betNm"]
    return OLD.get((r["itemCode"], r["handi"]), (f"코드{r['handi']}", None))


def options(r):
    out = []
    for k, t, a, lab in (("W", "winTxt", "winAllot", "승"), ("D", "drawTxt", "drawAllot", "무"), ("L", "loseTxt", "loseAllot", "패")):
        if (r[a] or 0) > 1 and r[t] != "-":
            out.append({"k": k, "label": r[t] or lab, "odds": r[a]})
    return out


def norm(name):
    return (name or "").replace(" ", "")  # 2025 응답은 팀명에 공백이 없다


def votes(resp):  # matchSeq -> 구매현황
    return {v["GM_SEQ"]: {"W": v["W_BET_CNT"], "D": v["D_BET_CNT"], "L": v["L_BET_CNT"]}
            for v in resp.get("voteStatus") or []}


def group_key(r):
    return f"{r['itemCode']}|{r['gameDate']}|{r['homeId']}|{r['awayId']}"


def match(ts, r, vote):  # data.json open 항목 (past 파일도 같은 모양)
    bt, bn = bet_type(r)
    return {
        "id": f"{ts}-{r['matchSeq']}", "gmTs": ts, "matchSeq": r["matchSeq"], "groupKey": group_key(r),
        "sport": r["itemCode"], "sportName": r["itemName"], "league": r["leagueName"] or r["leagueShortName"],
        "home": r["homeName"], "away": r["awayName"], "startAt": r["gameDate"], "endAt": r["endDate"],
        "status": "selling" if r["protoStatus"] == "2" else "before" if r["protoStatus"] in OPEN else "closed",
        "betType": bt, "betName": bn, "line": r["winHandi"] or None,
        "options": options(r), "vote": vote.get(r["matchSeq"])}


def past_ts(rounds, n=N_PAST):  # 결과가 나온 최근 n 회차(발매중/발매전 행 없음), 최신 먼저
    def done(resp):
        rs = rows(resp)
        return rs and all(r["protoStatus"] not in OPEN for r in rs) and any(r["gameResult"] in RES for r in rs)
    return sorted((ts for ts in rounds if done(rounds[ts])), reverse=True)[:n]


def past_matches(ts, resp):  # site/past/<gmTs>.json: open 모양 + result(W/D/L/None) + score
    vote = votes(resp)
    return [{**match(ts, r, vote), "result": RES.get(r["gameResult"]), "score": r["mchScore"] or None}
            for r in rows(resp) if TBD not in (r["homeName"], r["awayName"])]


def build(rounds, now=None):
    now = now or datetime.now(KST)
    open_, open_rounds = [], []
    results = {}  # (groupKey, 유형, 상품명, 기준점) -> 행. 260046/260047 처럼 같은 경기가 두 회차에 실리면 뒤 회차 것만
    for ts in sorted(rounds):
        resp = rounds[ts]
        vote = votes(resp)
        has_open = False
        for r in rows(resp):
            if TBD in (r["homeName"], r["awayName"]):
                continue
            gk = group_key(r)
            bt, bn = bet_type(r)
            if r["protoStatus"] in OPEN:
                has_open = True
                open_.append(match(ts, r, vote))
            elif r["gameResult"] in RES:
                results[(gk, bt, bn, r["winHandi"])] = (ts, gk, r, bt, bn)
        if has_open:
            cl = resp.get("currentLottery") or {}
            open_rounds.append({"gmTs": ts, "year": 2000 + ts // 10000, "round": ts % 10000, "endAt": cl.get("saleEndDate")})

    stats = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    base = {}  # groupKey -> 실제 스코어 행 (승무패 우선, 없으면 일반 승패; 전반 제외)
    for ts, gk, r, bt, bn in results.values():
        for o in options(r):
            s = stats[f"{r['itemCode']}|{bt}"][bucket(o["odds"])]
            s[0] += 1
            s[1] += o["k"] == RES[r["gameResult"]]
        if bt in ("승무패", "일반 승패") and "전반" not in (bn or "") and r["mchScore"]:
            if gk not in base or (bt == "승무패" and bet_type(base[gk])[0] != "승무패"):
                base[gk] = r

    pairs = {}  # (sport, normA, normB) -> (nameA, nameB) : open 에 나온 팀 쌍만, 현재 팀명으로 키를 만든다
    for o in open_:
        a, b = sorted((o["home"], o["away"]))
        pairs[(o["sport"], norm(a), norm(b))] = (a, b)
    h2h = {}
    for r in base.values():
        h, a = norm(r["homeName"]), norm(r["awayName"])
        k = (r["itemCode"],) + tuple(sorted((h, a)))
        if k not in pairs:
            continue
        na, nb = pairs[k]
        e = h2h.setdefault(f"{k[0]}|{na}|{nb}", {"W": 0, "D": 0, "L": 0, "games": []})
        res = RES[r["gameResult"]]
        if res != "D" and h != k[1]:  # 팀A가 원정이면 뒤집기
            res = "L" if res == "W" else "W"
        e[res] += 1
        home, away = (na, nb) if h == k[1] else (nb, na)
        e["games"].append([r["gameDate"], home, away, r["mchScore"]])
    for e in h2h.values():
        e["games"] = sorted(e["games"], reverse=True)[:10]

    rts = sorted({v[0] for v in results.values()})
    return {
        "updated_at": now.isoformat(timespec="seconds"),
        "history": {"from_gmTs": rts[0] if rts else None, "to_gmTs": rts[-1] if rts else None,
                    "rounds": len(rts), "matches": len({v[1] for v in results.values()})},
        "open_rounds": open_rounds,
        "open": open_,
        "past_rounds": [{"gmTs": ts, "year": 2000 + ts // 10000, "round": ts % 10000} for ts in past_ts(rounds)],
        "odds_stats": {k: dict(sorted(v.items(), key=lambda x: float(x[0]))) for k, v in sorted(stats.items())},
        "h2h": h2h,
    }


def selfcheck():
    def load(ts):
        with open(os.path.join(FIX, f"G101_{ts}.json"), encoding="utf-8") as f:
            return json.load(f)

    def sub(resp, pred, **override):  # resp 를 pred 행만 남기고 override 를 덮어쓴 사본으로
        cs = resp["compSchedules"]
        keep = [d for d in cs["datas"] if pred(dict(zip(cs["keys"], d)))]
        keep = [[override.get(k, v) for k, v in zip(cs["keys"], d)] for d in keep]
        return {**resp, "compSchedules": {"keys": cs["keys"], "datas": keep}}

    r100, r145 = load(260100), load(260145)
    assert [bucket(x) for x in (1.09, 2.3, 2.99, 3.0, 3.49, 3.5, 9.99, 10.0, 25)] == \
        ["1.0", "2.3", "2.9", "3.0", "3.0", "3.5", "9.5", "10.0", "10.0"]
    # 260100 #6182 MLB 밀워키-애틀랜타 야구 승패 W1.62 L1.93, 결과 '2'(패) -> 1.6 미적중, 1.9 적중
    d = build({260100: sub(r100, lambda r: r["matchSeq"] == 6182)})
    assert d["odds_stats"] == {"BS|일반 승패": {"1.6": [1, 0], "1.9": [1, 1]}}, d["odds_stats"]
    # 같은 경기가 두 회차에 실려도(260046/260047) 한 번만 센다
    one = sub(r100, lambda r: r["matchSeq"] == 6182)
    assert build({260100: one, 260101: one})["odds_stats"] == d["odds_stats"]
    # 구형식(유형명 없음) 야구 handi 16 = 전반 승무패 -> h2h 기본 유형에서 빠진다
    assert bet_type({"betTypNm": None, "itemCode": "BS", "handi": 16}) == ("승무패", "야구 전반 승무패")
    # gameResult '4'(특례) 행은 통계 제외
    d = build({260100: sub(r100, lambda r: r["gameResult"] == "4")})
    assert d["odds_stats"] == {} and d["history"]["rounds"] == 0
    # h2h: 같은 경기(승패/승1패/핸디/전반 승무패 등 7행)는 한 번만, 전반 승무패(1:2)가 아닌 실제 스코어 2:4
    gk = lambda r: r["homeId"] == "MI" and r["awayId"] == "AT"
    d = build({260100: sub(r100, gk), 260145: sub(r100, gk, protoStatus="2", gameResult=None)})
    assert d["h2h"] == {"BS|밀워키 브루어스|애틀랜타 브레이브스": {
        "W": 0, "D": 0, "L": 1, "games": [[1787526600000, "밀워키 브루어스", "애틀랜타 브레이브스", "2:4"]]}}, d["h2h"]
    # 전체 픽스처: 발매중 152 + 발매전 70, 미정 제외, vote 는 matchSeq 로 매핑
    d = build({260100: r100, 260145: r145})
    assert len(d["open"]) == 222 and d["open_rounds"] == [
        {"gmTs": 260145, "year": 2026, "round": 145, "endAt": 1796738400000}]
    o = {x["id"]: x for x in d["open"]}
    assert o["260145-7965"]["vote"] == {"W": 5356, "D": 1902, "L": 1035} and o["260145-8091"]["vote"] is None
    assert o["260145-8091"]["status"] == "before" and o["260145-8091"]["options"] == []
    assert o["260145-7944"]["options"] == [{"k": "W", "label": "승", "odds": 1.09}, {"k": "L", "label": "패", "odds": 4.31}]
    assert o["260145-7946"]["line"] == -10.5 and o["260145-7944"]["line"] is None
    d = build({260145: sub(r145, lambda r: r["matchSeq"] == 7944, homeName=TBD)})
    assert d["open"] == [] and d["open_rounds"] == []
    d = build({260100: r100, 260145: r145})
    # 지난 회차: 결과 나온 260100 만, open 과 같은 모양 + result/score
    assert d["past_rounds"] == [{"gmTs": 260100, "year": 2026, "round": 100}], d["past_rounds"]
    ps = past_matches(260100, r100)
    assert ps and all(set(p) == set(d["open"][0]) | {"result", "score"} for p in ps)
    assert {p["result"] for p in ps} <= {"W", "D", "L", None} and any(p["result"] for p in ps)
    print("selfcheck OK:", f"open={len(d['open'])}", f"history={d['history']}",
          f"odds_stats keys={len(d['odds_stats'])}", f"h2h={len(d['h2h'])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-year", type=int, default=2025)
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck()
    rounds, fetched, cached, ranges = collect(a.from_year)
    data = build(rounds)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.makedirs(PAST, exist_ok=True)
    keep = {f"{p['gmTs']}.json" for p in data["past_rounds"]}
    for name in keep:
        with open(os.path.join(PAST, name), "w", encoding="utf-8") as f:
            json.dump(past_matches(int(name[:-5]), rounds[int(name[:-5])]), f, ensure_ascii=False, separators=(",", ":"))
    for name in set(os.listdir(PAST)) - keep:
        if name.endswith(".json"):
            os.remove(os.path.join(PAST, name))
    print(f"rounds: fetched {fetched} requests, cached {cached}, " +
          ", ".join(f"{y}: {a}..{b}" for y, (a, b) in ranges.items()))
    print(f"history: {data['history']}")
    print(f"open: {len(data['open'])} rows in {[r['gmTs'] for r in data['open_rounds']]}, "
          f"h2h pairs: {len(data['h2h'])}, odds_stats keys: {len(data['odds_stats'])}")
    print(f"wrote {OUT} ({os.path.getsize(OUT) / 1024:.0f} KB), past: {sorted(keep)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
