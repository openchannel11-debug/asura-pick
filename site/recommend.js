// 추천 로직: 순수 함수, 브라우저/노드 공용 ES 모듈. data.json 계약은 CLAUDE.md 참조.
export const K = 20;        // 축소 강도: 표본 n이 K 정도면 실측과 시장확률 반반
export const LAMBDA = 1;    // 목표 총배당에서 벗어난 정도 패널티
export const BEAM = 200;

// 배당구간: <3 → 0.1 내림, 3~10 → 0.5 내림, 10+ → "10.0" (1e-9: 2.3*10=22.999… 방지)
export function bucket(odds) {
  if (odds >= 10) return '10.0';
  const step = odds < 3 ? 10 : 2;
  return (Math.floor(odds * step + 1e-9) / step).toFixed(1);
}

// 마진 제거한 시장확률 q를 과거 적중률 쪽으로 축소: p = (hit + K·q) / (n + K)
export function estimateP(row, option, stats) {
  const inv = row.options.reduce((s, o) => s + 1 / o.odds, 0);
  const q = (1 / option.odds) / inv;
  const [n, hit] = stats?.[`${row.sport}|${row.betType}`]?.[bucket(option.odds)] || [0, 0];
  return (hit + K * q) / (n + K);
}

// 배당구간 실제 적중률 {rate, n}. 표본 MIN_N 미만이면 null (통계 없음 취급)
export const MIN_N = 20;
export function hitRate(row, option, stats) {
  const [n, hit] = stats?.[`${row.sport}|${row.betType}`]?.[bucket(option.odds)] || [0, 0];
  return n >= MIN_N ? { rate: hit / n, n } : null;
}

// 구매현황 %: 이 선택지 구매 수 / 경기 전체(W+D+L) 구매 수 × 100. 구매현황 없으면 null
export function voteShare(row, option) {
  const v = row.vote, sum = v ? (v.W || 0) + (v.D || 0) + (v.L || 0) : 0;
  return sum ? (v[option.k] || 0) / sum * 100 : null;
}

// 카드 합계: legs=[{row, option}] → 총배당(배당 곱), 적중확률(p 곱). 빈 배열은 {1, 1}
export function comboTotals(legs, stats) {
  let totalOdds = 1, prob = 1;
  for (const { row, option } of legs) { totalOdds *= option.odds; prob *= estimateP(row, option, stats); }
  return { totalOdds, prob };
}

const fail = (reason, candidates = 0) => ({ combos: [], reason, candidates });

export function recommend(data, opts = {}) {
  const { sports = null, betTypes = null, legs = 3, target = null, perLeg = null,
    excludeStarted = true, now = Date.now(), top = 5, minHit = null, vote = null } = opts;   // vote: {min, max} (%), 구매현황 없는 경기는 제외
  if (!(legs >= 2 && legs <= 10)) return fail('경기 수는 2~10 사이여야 합니다');
  const lo = perLeg?.min ?? 1, hi = perLeg?.max ?? Infinity;

  const cands = [];
  for (const row of data?.open || []) {
    if (row.status !== 'selling') continue;
    if (sports?.length && !sports.includes(row.sport)) continue;
    if (betTypes?.length && !betTypes.includes(row.betType)) continue;
    if (excludeStarted && !(row.endAt > now)) continue;
    for (const option of row.options) {
      if (option.odds < lo || option.odds > hi) continue;
      if (minHit && !(hitRate(row, option, data.odds_stats)?.rate >= minHit)) continue;   // 0~1, 통계 없으면 제외
      const p = estimateP(row, option, data.odds_stats);
      if (vote) {
        const s = voteShare(row, option);
        if (s == null || s < (vote.min ?? 0) || s > (vote.max ?? 100)) continue;
        // 같은 경기에서 구매현황 %(정수 반올림)가 같은 선택지끼리는 배당적중확률 높은 쪽만 남김
        if (row.options.some(o => o !== option && Math.round(voteShare(row, o)) === Math.round(s) && estimateP(row, o, data.odds_stats) > p)) continue;
      }
      cands.push({ id: `${row.id}:${option.k}`, row, option, p, lp: Math.log(p), lo: Math.log(option.odds) });
    }
  }
  const games = new Set(cands.map(c => c.row.groupKey)).size;
  if (games < legs) return fail(`조건에 맞는 경기 부족 (가능 ${games}경기 < ${legs}경기)`, cands.length);

  const logT = target ? Math.log(target.total) : 0;
  const tol = target ? (target.tolPct ?? 10) / 100 : 0;
  const score = (lp, lo, d) => target ? lp - LAMBDA * Math.abs(lo - d * logT / legs) : lp;
  const fits = total => !target || Math.abs(total - target.total) <= target.total * tol + 1e-9;

  // ponytail: beam search, 정확해야 하면 전수탐색 검토
  let beam = [{ legs: [], keys: new Set(), lp: 0, lo: 0 }];
  for (let d = 1; d <= legs; d++) {
    const last = d === legs, ext = [];
    beam.forEach((s, si) => cands.forEach((c, ci) => {
      if (s.keys.has(c.row.groupKey)) return;
      const lp = s.lp + c.lp, lo = s.lo + c.lo;
      if (last && !fits(Math.exp(lo))) return;
      ext.push([last ? lp : score(lp, lo, d), si, ci]);
    }));
    ext.sort((a, b) => b[0] - a[0]);
    const seen = new Set(), next = [], width = last ? top : BEAM;
    for (const [, si, ci] of ext) {
      const s = beam[si], c = cands[ci], ls = [...s.legs, c];
      const key = ls.map(x => x.id).sort().join('|');
      if (seen.has(key)) continue;
      seen.add(key);
      next.push({ legs: ls, keys: new Set([...s.keys, c.row.groupKey]), lp: s.lp + c.lp, lo: s.lo + c.lo });
      if (next.length >= width) break;
    }
    beam = next;
    if (!beam.length) break;
  }
  if (!beam.length) {
    return fail(target ? `목표 총배당 ${target.total} ±${target.tolPct ?? 10}%에 맞는 조합 없음` : '조건에 맞는 경기 부족', cands.length);
  }
  const combos = beam.map(s => {
    const totalOdds = s.legs.reduce((m, c) => m * c.option.odds, 1), prob = Math.exp(s.lp);
    return { legs: s.legs.map(({ row, option, p }) => ({ row, option, p })), totalOdds, prob, ev: prob * totalOdds };
  });
  return { combos, reason: null, candidates: cands.length };
}
