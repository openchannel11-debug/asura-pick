import assert from 'node:assert/strict';
import { bucket, estimateP, recommend, comboTotals, hitRate, voteShare, K } from './recommend.js';

// 버킷 경계
assert.equal(bucket(2.99), '2.9');
assert.equal(bucket(2.3), '2.3');   // 부동소수 함정
assert.equal(bucket(3.0), '3.0');
assert.equal(bucket(3.49), '3.0');
assert.equal(bucket(9.99), '9.5');
assert.equal(bucket(10), '10.0');
assert.equal(bucket(37.5), '10.0');
assert.equal(bucket(1.0), '1.0');

const NOW = 1_000_000;
const row = (id, sport, groupKey, odds, extra = {}) => ({
  id, gmTs: 1, matchSeq: 1, groupKey, sport, sportName: sport, league: 'L', home: `${id}H`, away: `${id}A`,
  startAt: NOW + 3600e3, endAt: NOW + 3600e3, status: 'selling', betType: '일반 승패', betName: '',
  line: null, options: [{ k: 'W', label: '승', odds: odds[0] }, { k: 'L', label: '패', odds: odds[1] }], vote: null, ...extra,
});
const data = {
  open: [
    row('a', 'BK', 'g1', [1.5, 2.4]),
    row('a2', 'BK', 'g1', [1.9, 1.8], { betType: '핸디캡', line: -3.5 }),   // a와 같은 경기
    row('b', 'BK', 'g2', [1.3, 3.2]),
    row('c', 'BK', 'g3', [2.1, 1.65]),
    row('d', 'SC', 'g4', [1.7, 2.0]),
    row('e', 'BK', 'g5', [1.2, 4.0], { endAt: NOW - 1 }),                    // 이미 시작
    row('f', 'BK', 'g6', [1.45, 2.6], { status: 'before' }),                // 발매전
  ],
  odds_stats: {},
};

// 축소: n=0이면 p = q (마진 제거 확률)
{
  const r = data.open[0], inv = 1 / 1.5 + 1 / 2.4;
  assert.ok(Math.abs(estimateP(r, r.options[0], {}) - (1 / 1.5) / inv) < 1e-12);
  const stats = { 'BK|일반 승패': { '1.5': [1000, 900] } };
  const p = estimateP(r, r.options[0], stats);
  assert.ok(Math.abs(p - (900 + K * (1 / 1.5) / inv) / 1020) < 1e-12);
  assert.ok(p > 0.85, 'large n pulls p toward observed hit rate');
}

const base = { sports: ['BK'], legs: 2, now: NOW, top: 50 };
const keysOf = c => c.legs.map(l => l.row.groupKey);

// 같은 groupKey 제외 + 시작/발매전 제외
{
  const res = recommend(data, base);
  assert.equal(res.reason, null);
  assert.ok(res.combos.length > 0);
  for (const c of res.combos) {
    assert.equal(new Set(keysOf(c)).size, c.legs.length, 'one leg per groupKey');
    for (const l of c.legs) assert.ok(!['e', 'f'].includes(l.row.id), 'started/before excluded');
    assert.ok(Math.abs(c.ev - c.prob * c.totalOdds) < 1e-12);
  }
  // 가능 경기 g1,g2,g3 → 3경기 OK, 4경기는 부족
  assert.equal(recommend(data, { ...base, legs: 3 }).combos[0].legs.length, 3);
  const none = recommend(data, { ...base, legs: 4 });
  assert.equal(none.combos.length, 0);
  assert.match(none.reason, /조건에 맞는 경기 부족/);
  // excludeStarted:false면 e(g5)도 후보 → 4경기 가능
  assert.equal(recommend(data, { ...base, legs: 4, excludeStarted: false }).reason, null);
}

// 목표 총배당 허용폭
{
  const target = { total: 4, tolPct: 10 };
  const res = recommend(data, { ...base, target });
  assert.ok(res.combos.length > 0);
  for (const c of res.combos) assert.ok(c.totalOdds >= 3.6 - 1e-9 && c.totalOdds <= 4.4 + 1e-9, `total ${c.totalOdds}`);
  const imp = recommend(data, { ...base, target: { total: 500, tolPct: 5 } });
  assert.equal(imp.combos.length, 0);
  assert.ok(imp.reason);
}

// 경기별 배당 범위
{
  const res = recommend(data, { ...base, perLeg: { min: 1.6, max: 2.2 } });
  assert.ok(res.combos.length > 0);
  for (const c of res.combos) for (const l of c.legs) assert.ok(l.option.odds >= 1.6 && l.option.odds <= 2.2);
  // 둘 다
  const both = recommend(data, { ...base, perLeg: { min: 1.6, max: 2.2 }, target: { total: 3.5, tolPct: 10 } });
  for (const c of both.combos) {
    assert.ok(Math.abs(c.totalOdds - 3.5) <= 0.35 + 1e-9);
    for (const l of c.legs) assert.ok(l.option.odds >= 1.6 && l.option.odds <= 2.2);
  }
}

// 순위는 Πp 내림차순, 중복 조합 없음
{
  const res = recommend(data, base);
  for (let i = 1; i < res.combos.length; i++) assert.ok(res.combos[i - 1].prob >= res.combos[i].prob);
  const ids = res.combos.map(c => c.legs.map(l => `${l.row.id}:${l.option.k}`).sort().join('|'));
  assert.equal(new Set(ids).size, ids.length);
}

// comboTotals: 곱, 빈 조합, 픽 변경 후 재계산
{
  const stats = { 'BK|일반 승패': { '1.5': [1000, 900] } };
  const [a, , b] = data.open;
  const legs = [{ row: a, option: a.options[0] }, { row: b, option: b.options[0] }];
  const t = comboTotals(legs, stats);
  assert.ok(Math.abs(t.totalOdds - 1.5 * 1.3) < 1e-12);
  assert.ok(Math.abs(t.prob - estimateP(a, a.options[0], stats) * estimateP(b, b.options[0], stats)) < 1e-12);
  assert.deepEqual(comboTotals([], stats), { totalOdds: 1, prob: 1 });
  legs[1].option = b.options[1];
  const t2 = comboTotals(legs, stats);
  assert.ok(Math.abs(t2.totalOdds - 1.5 * 3.2) < 1e-12);
  assert.ok(Math.abs(t2.prob - estimateP(a, a.options[0], stats) * estimateP(b, b.options[1], stats)) < 1e-12);
  // recommend() 결과와 일치
  const c = recommend(data, base).combos[0], ct = comboTotals(c.legs, data.odds_stats);
  assert.ok(Math.abs(ct.totalOdds - c.totalOdds) < 1e-9 && Math.abs(ct.prob - c.prob) < 1e-9);
}

// minHit: 적중률 미달·표본 20 미만 구간은 후보에서 빠짐
{
  const stats = { 'BK|일반 승패': { '1.5': [100, 70], '1.3': [100, 80], '2.1': [100, 50], '1.6': [19, 19] }, 'SC|일반 승패': { '1.7': [50, 40] } };
  assert.equal(hitRate(data.open[0], data.open[0].options[0], stats).rate, 0.7);
  assert.equal(hitRate(data.open[0], { k: 'W', odds: 1.65 }, stats), null);   // n=19
  const res = recommend({ ...data, odds_stats: stats }, { legs: 3, now: NOW, minHit: 0.6 });
  const ids = new Set(res.combos.flatMap(c => c.legs.map(l => `${l.row.id}:${l.option.k}`)));
  assert.ok(res.combos.length && [...ids].every(i => ['a:W', 'b:W', 'd:W'].includes(i)), [...ids].join());
  assert.equal(recommend({ ...data, odds_stats: stats }, { legs: 3, now: NOW, minHit: 0.75 }).combos.length, 0);
}

// 구매현황 필터: [min,max] 밖·구매현황 없는 경기 제외, 같은 % 끼리는 배당적중확률 높은 쪽
{
  const v = (W, L) => ({ vote: { W, D: 0, L } });
  const d = { open: [row('a', 'BK', 'g1', [1.5, 2.4], v(70, 30)), row('b', 'BK', 'g2', [1.3, 3.2], v(50, 50)),
    row('c', 'BK', 'g3', [2.1, 1.65], v(20, 80)), row('n', 'BK', 'g4', [1.7, 2.0])], odds_stats: {} };
  assert.equal(voteShare(d.open[0], d.open[0].options[0]), 70);
  assert.equal(voteShare(d.open[3], d.open[3].options[0]), null);
  const ids = o => new Set(recommend(d, { legs: 2, now: NOW, top: 50, ...o }).combos.flatMap(c => c.legs.map(l => `${l.row.id}:${l.option.k}`)));
  // 40~100%: a:W(70), b 는 50/50 동률 → p 높은 W(1.3)만, c:L(80). n 은 구매현황 없음
  assert.deepEqual([...ids({ vote: { min: 40, max: 100 } })].sort(), ['a:W', 'b:W', 'c:L']);
  assert.ok(ids({ vote: null }).has('n:W') && ids({ vote: null }).has('b:L'));
}

console.log('recommend.test.mjs: all passed');
