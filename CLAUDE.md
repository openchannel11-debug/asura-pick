# 아수라발발타

(이전 이름: 신이내린원PiCk. 프로젝트 폴더 이름은 그대로 `신이내린원PiCk`)

베트맨 **프로토 승부식** 픽 추천 사이트 (개인용: 본인 + 지인 몇 명). GitHub Pages로 게시 (claude.ai 아티팩트는 보조 사본) → '호스팅' 절.

## 범위
- 승부식만. **기록식은 분석하지 않음.**
- 과거~최근 승부식 적중결과로 정리할 데이터
  - 경기 매치업별 상대전적
  - 적중 배당률 구간별 수치(적중률)
  - 진행 중 승부식 게임의 구매현황 표기
- 사이트 기능
  - 종목별로 진행 중인 승부식 게임 필터링
  - 사용자가 조합 총배당 목표 ± 허용폭, 배당별 적중확률 최소(%)(odds_stats 배당구간 적중률, 표본 20 미만 구간은 통계 없음으로 제외)와 포함 경기 수를 정하면 픽 조합 추천
- 하단 고지: "참고용, 적중 보장 없음"

## 구조
```
collector/collect.py   betman 수집 → site/data.json  (사용자 PC, 국내 IP)
data/raw/              수집 원본 캐시 (게시 안 함)
site/index.html        아티팩트 페이지
site/recommend.js      추천 로직 (빔 서치)
site/data.json         페이지가 읽는 데이터
site/past/<gmTs>.json  지난 회차 복기용 경기 목록 (최근 10회차, collect.py 가 갱신·정리)
update.bat             수동 갱신 (수집 → 커밋 → push)
.github/workflows/pages.yml  site/ → GitHub Pages 배포
```
- 아티팩트 페이지는 betman을 직접 못 읽음(CORS/CSP) → 수집 후 data.json을 함께 게시.
- 해외 서버에서 betman 접속이 끊긴 적 있음 → 수집은 로컬 PC에서.

## site/data.json 계약 (수집기 ↔ 페이지)
```jsonc
{
  "updated_at": "2026-12-08T16:40:00+09:00",          // KST
  "history": {"from_gmTs":250001,"to_gmTs":260144,"rounds":150,"matches":12000},
  "open_rounds": [{"gmTs":260145,"year":2026,"round":145,"endAt":1796828400000}],
  "open": [{                                         // 발매중(selling)/발매전(before) 승부식 경기, 팀 '미정' 제외
    "id":"260145-7944", "gmTs":260145, "matchSeq":7944,
    "groupKey":"BK|1796724000000|70|10",             // itemCode|gameDate|homeId|awayId: 같은 경기 → 한 조합에 하나만
    "sport":"BK", "sportName":"농구", "league":"KBL",
    "home":"...", "away":"...", "startAt":1796724000000, "endAt":1796724000000,
    "status":"selling",                              // selling | before
    "betType":"일반 승패", "betName":"농구 승패",
    "line":-10.5,                                    // 핸디/기준점(winHandi), 없으면 null
    "options":[{"k":"W","label":"승","odds":1.09},{"k":"L","label":"패","odds":4.31}],  // odds>1 인 선택지만
    "vote":{"W":1605,"D":976,"L":1308}               // 구매현황, 없으면 null
  }],
  "past_rounds": [{"gmTs":260144,"year":2026,"round":144}],   // 결과 나온 최근 10회차(발매중/발매전 행 없음), 최신 먼저
  "odds_stats": {"BK|일반 승패": {"1.0":[120,104], "1.1":[98,80]}},   // "sport|betType" → 배당구간 → [표본수, 적중수]
  "h2h": {"BK|팀A|팀B": {"W":3,"D":0,"L":2, "games":[[1787526600000,"홈","원정","2:4"]]}}
}
```
- site/past/<gmTs>.json: past_rounds 각 회차의 경기 배열. open 항목과 같은 모양(같은 빌더 `match()`, 마감 전 배당) + `"result":"W"|"D"|"L"|null`(gameResult 0/1/2, '4'·미발표는 null) + `"score"`(mchScore 또는 null). status 는 마감 행이면 `"closed"`. 목록에 없는 past 파일은 수집 때 삭제.
  페이지의 회차 선택(조합 조건 폼 맨 위)에서 고르면 이 파일로 필터·경기표·추천을 하고(발매상태·시작시간 무시), 카드와 경기표에 적중 여부를 표시.
- 배당구간: odds<3 → 0.1 단위 내림, 3≤odds<10 → 0.5 단위 내림, 10 이상 → "10.0". 키는 소수 첫째 자리 문자열.
- odds_stats: 결과발표(gameResult 0/1/2) 행의 모든 선택지(odds>1)를 표본으로, 실제 결과 열이면 적중. '4'(특례)는 제외.
- h2h: 키의 팀A<팀B(문자열 정렬), W/D/L은 팀A 기준. 실제 스코어가 있는 기본 유형(승무패 우선, 없으면 일반 승패)에서 경기당 1번만 셈. games는 최근 10경기. open에 나오는 팀 쌍만 포함.

## 디자인
- 테마: **B · 네온 노래방 미러볼** (2026-12-08 확정). 시안 캔버스: https://claude.ai/artifact/9HHyTSgnk9HPb8GVVZDU7b
- 남색 바탕 + 네온 시안 `#2ef2ff` / 핑크 `#ff3dbb`, 글꼴 Black Han Sans(제목) + IBM Plex Sans KR. data-theme와 무관하게 다크 고정.
- 움직임은 제목 반짝임(h1::after 하이라이트 sweep, h1::before 글로우 opacity)과 미러볼 회전 2개만. prefers-reduced-motion에서 끔.
- 게임유형 색 규칙(조합 카드 타원 박스 + 경기표 유형 칸, 공용 헬퍼 `typeEls`): 음수 기준점·언더 = 빨강 `#ff5a5a`, 양수(+ 표기)·오버 = 주황 `#ffa53d`, 언더오버 기준점은 중립.
  유형 테두리: 승무패·승패 시안 / 핸디캡 보라 / 언더오버 노랑 / 홀짝 민트 / 승N패 하늘 / 기타 회보라.
- UI/UX Pro Max 스킬 규칙: 글로우는 제목·테두리·버튼에만, 본문 대비 4.5:1 이상, 애니메이션 최대 2개.

## 호스팅
- **주 호스팅: GitHub Pages** — https://openchannel11-debug.github.io/asura-pick/
  - 저장소: https://github.com/openchannel11-debug/asura-pick (public)
  - `.github/workflows/pages.yml`: `main`에 `site/**` 변경이 push되면 `site/` 폴더를 그대로 배포(빌드 없음). Actions 탭에서 수동 실행(workflow_dispatch)도 가능.
  - 페이지는 상대경로(`./recommend.js`, `data.json`)만 사용 → `/asura-pick/` 하위경로에서 동작. 절대경로(`/...`) 쓰지 말 것.
  - `.gitignore`: `data/raw/`(수집 캐시, 100MB+)는 절대 push하지 않음.
- **보조: claude.ai 아티팩트**(아래 '아티팩트' 절) — 자동 갱신되지 않는 사본. 필요할 때만 Claude로 수동 재게시.

## 갱신 절차
1. 프로젝트 폴더의 `update.bat` 더블클릭 (Claude·토큰 불필요)
   - `collector/collect.py` 실행 → `site/data.json` 변경 시 커밋·push → 1~2분 뒤 Pages 반영
   - 시작 시 `git pull --rebase --autostash`(여러 PC에서 갱신 대비), `site/data.json`+`site/past/` 커밋. `update.bat auto`는 끝에서 pause 안 함(작업 스케줄러용).
   - GitHub Actions(미국 러너)에서는 betman이 연결을 끊음(2026-12-09 확인, Connection reset) → 서버 수집 불가.
   - 변경 없으면 "변경된 데이터 없음" 출력. 수집/push 실패 시 한글 오류 후 멈춤.
2. 상시 켜둔 집 노트북(같은 저장소 clone)이 작업 스케줄러로 `update.bat auto`를 30분마다 실행하는 구성으로 전환 중 (2026-12-09 결정).

## 운영 방식 (개발 PC ↔ 수집 노트북)
- **개발 PC(이 폴더)**: 코드만 수정해서 push. `update.bat`/`data.json` 커밋은 하지 않음(데이터 커밋은 노트북 전담 → 충돌 방지).
- **수집 노트북**: 실행마다 `git pull`로 최신 코드를 받아 수집·push. 노트북 폴더 파일은 직접 수정하지 않음.
- push 전 반드시: `git pull --rebase` (노트북이 30분마다 data 커밋을 올리므로) + 검증 두 명령 통과. 깨진 collect.py를 push하면 노트북 수집이 실패함.
- Pages 배포가 GitHub 쪽 오류("No artifacts named github-pages")로 실패하면 Actions에서 해당 실행을 Re-run.
- 이 저장소의 커밋 작성자는 repo 로컬 설정(`.git/config`의 user.name/email, GitHub noreply 주소)을 씀.

## 검증
- `python collector/collect.py --selfcheck`
- `node site/recommend.test.mjs`

## 참고 사이트 / 엔드포인트 (개발 중 계속 추가)
| 용도 | URL |
|---|---|
| 베트맨 메인 | https://www.betman.co.kr/ |
| 구매가능 게임 목록 | https://www.betman.co.kr/main/mainPage/gamebuy/buyableGameList.do |
| 게임별 적중결과 | https://www.betman.co.kr/main/mainPage/gamebuy/winrstList.do |
| 종목전체 경기별 스코어 | https://www.betman.co.kr/main/mainPage/matchinfo/livescreMch.do |

메모
- 위 페이지들은 HTML 껍데기만 오고 데이터는 JS(XHR)로 로드됨.
- livescreMch.do: JS 함수 `inquireSportsScoresSimpleList()`, 20초 자동 갱신. LIVE 스코어는 비공식이며 공식 결과는 적중결과(winrstList.do) 기준.
- livescreMch.do 내부 API: `POST /matchinfo/inqMainLivescreMchList.do` `{schDate}` (현재 미사용)

### 핵심 API: `POST https://www.betman.co.kr/buyPsblGame/gameInfoInq.do` (2026-12-08 확인)
- 로그인 불필요, 국내 IP(로컬 PC)에서 동작. robots.txt는 빈 응답.
- 헤더: `Content-Type: application/json; charset=UTF-8`, `X-Requested-With: XMLHttpRequest`, `User-Agent` 지정
- 바디: `{"gmId":"G101","gmTs":260145,"gameYear":"","_sbmInfo":{"_sbmInfo":{"debugMode":"false"}}}`
  - **`_sbmInfo` 없으면 JSON 대신 HTML 에러 페이지가 옴.**
  - `G101` = 프로토 승부식 (`G104` = 한경기, 사용 안 함). `gmTs` = `YY0NNN` (2026년 145회차 → 260145)
- 응답(UTF-8 JSON; Git Bash 콘솔에서만 한글 깨져 보임)
  - `currentLottery`: 회차 정보(totalSellAmount, gameResultDate 등)
  - `compSchedules.keys` + `compSchedules.datas`: 열 이름 배열 + 행 배열(회차당 300~470행). 주요 열:
    itemCode(SC 축구/BK 농구/BS 야구/VL 배구), itemName, leagueName, matchSeq, homeId/awayId, homeName/awayName,
    gameDate(ms), endDate(ms), winTxt/winAllot, drawTxt/drawAllot, loseTxt/loseAllot (배당 0.0 또는 drawTxt '-' = 해당 선택지 없음),
    winHandi/loseHandi(핸디·기준점), betNm/betTypNm(유형: 일반 승패, 승무패, 핸디캡, 언더오버, 홀짝, 승N패 등),
    protoStatus, gameResult, mchScore("홈:원정", 핸디는 보정점수), gameKey
  - `protoStatus`: '0','1',null=발매전 / '2'=발매중 / '4'=결과발표 (그 외 마감)
  - `gameResult`: '0'=win열 적중, '1'=draw열, '2'=lose열, '4'=적중특례/취소(통계 제외), null=미발표
  - `voteStatus`: `[{GM_SEQ(=matchSeq), W_BET_CNT, D_BET_CNT, L_BET_CNT}]` → **구매현황**
- 페이지에서 쓰는 다른 엔드포인트(참고): `/buyPsblGame/inqCacheBuyAbleGameInfoList.do`(구매가능 게임 목록), 경기 상세 `winrstDetl.do?gmId=&gmTs=&matchSeq=`
- 승부식 회차 화면: `/main/mainPage/gamebuy/gameSlip.do?gmId=G101&gmTs=260145`
- (2026-12-08 수집 중 확인) 없는 회차는 statusCode 'S' + 행 0개 → 연도별 마지막 회차 탐색 신호. 2025 = 250001~250154, 2026 = ~260146.
- **구형식 250001~260045**: betTypNm/betNm/winTxt/drawTxt 가 null, 유형은 `handi` 코드로만 옴. 결과발표 protoStatus 가 '4' 대신 '20'.
  코드: 0 승패(축구 승무패) · 2 핸디캡 · 5 홀짝 · 9 언더오버 · 12 축구 소수핸디캡 · 13 야구 승1패 · 14 농구 승5패 · 16/18/19 야구 전반 승무패/핸디캡/언더오버. 매핑은 collect.py `OLD`.
- mchScore 실제 스코어: 승무패·일반 승패·승N패. 핸디캡은 보정점수, 언더오버/홀짝은 "합계:0". `야구/축구 전반 승무패`도 betTypNm '승무패'라 betNm '전반'으로 걸러야 함.
- 260046과 260047은 같은 경기를 같은 matchSeq로 중복 수록(배당 일부 다름) → 결과 행은 경기·유형·기준점 기준으로 dedupe.
- 발매전(protoStatus 0/1/null) 행은 배당 0.0, voteStatus 없음.

## 아티팩트
- slug: `b71557d4-d274-4bf1-8d21-ce94e533f683`
- URL: https://claude.ai/artifact/PcG2ZJWRt3zjrMXK1PgMpN (처음엔 본인만 볼 수 있음. 공유는 claude.ai 화면의 공유 버튼에서)
- 게시 파일: site/index.html, site/recommend.js, site/data.json (fixture-data.json은 게시하지 않음)
- OneDrive 폴더 파일은 하드링크 문제로 publish_files가 거부할 수 있음 → 세션 scratchpad로 복사한 뒤 그 사본을 게시
- 보조 사본이라 자동 갱신 안 됨. 수동 재게시할 때만: publish_files(slug, base_version=get_artifact로 확인한 최신 버전, files=[data.json])
