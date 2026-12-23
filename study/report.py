"""결과를 서버 없이 열리는 HTML 파일 하나로 만든다."""
import json
from pathlib import Path

TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>강의자료 학습 에이전트</title>
<style>
:root { --bg:#f6f7f9; --card:#fff; --ink:#1c2330; --sub:#5d6778; --line:#e1e5eb; --acc:#3b5bdb; --acc2:#e7ecff;
        --ok:#1a7f4b; --okbg:#e5f5ec; --bad:#b3261e; --badbg:#fbe9e7; --warn:#8a5a00; --warnbg:#fff4d6; }
* { box-sizing:border-box; }
body { margin:0; font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo",sans-serif; background:var(--bg);
       color:var(--ink); line-height:1.6; font-size:16px; }
header { background:var(--card); border-bottom:1px solid var(--line); position:sticky; top:0; z-index:5; }
.top { max-width:1080px; margin:0 auto; padding:14px 24px 0; }
h1 { font-size:21px; margin:0 0 10px; }
h1 small { font-weight:400; color:var(--sub); font-size:14px; margin-left:8px; }
nav { display:flex; gap:4px; flex-wrap:wrap; }
nav button { border:0; background:none; font:inherit; padding:9px 14px; cursor:pointer; color:var(--sub);
             border-bottom:3px solid transparent; }
nav button.on { color:var(--acc); border-color:var(--acc); font-weight:700; }
main { max-width:1080px; margin:0 auto; padding:24px; }
section { display:none; } section.on { display:block; }
h2 { font-size:19px; margin:28px 0 12px; } h2:first-child { margin-top:0; }
p.lead { color:var(--sub); margin:0 0 16px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; margin-bottom:12px; }
.grid { display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); }
.kpi b { display:block; font-size:28px; line-height:1.2; } .kpi span { color:var(--sub); font-size:14px; }
.kpi small { display:block; color:var(--sub); font-size:13px; margin-top:4px; }
.flow { display:grid; gap:8px; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); }
.flow div { background:var(--acc2); border-radius:10px; padding:12px 14px; font-size:14px; }
.flow b { display:block; color:var(--acc); margin-bottom:2px; font-size:15px; }
.badge { display:inline-block; font-size:12px; padding:1px 8px; border-radius:99px; background:var(--acc2); color:var(--acc);
         margin-right:6px; white-space:nowrap; }
.badge.ok { background:var(--okbg); color:var(--ok); } .badge.bad { background:var(--badbg); color:var(--bad); }
.badge.gray { background:#eceff3; color:var(--sub); } .badge.warn { background:var(--warnbg); color:var(--warn); }
.stem { white-space:pre-wrap; margin:8px 0; font-size:16px; }
.src { font-size:13px; color:var(--sub); border-left:3px solid var(--line); padding-left:10px; margin-top:8px; }
.row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
input[type=text], select { font:inherit; padding:6px 10px; border:1px solid var(--line); border-radius:8px; background:#fff; }
button.b { font:inherit; padding:6px 12px; border:1px solid var(--line); border-radius:8px; background:#fff; cursor:pointer; }
button.b:hover { border-color:var(--acc); color:var(--acc); }
.ans { display:none; margin-top:8px; } .ans.on { display:block; }
.res { font-weight:700; } .res.ok { color:var(--ok); } .res.bad { color:var(--bad); }
table { width:100%; border-collapse:collapse; font-size:14px; }
th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--sub); font-weight:600; white-space:nowrap; }
td.pre { white-space:pre-wrap; }
.bar { display:grid; grid-template-columns:230px 1fr 90px; gap:10px; align-items:center; margin:8px 0; font-size:14px; }
.bar i { display:block; height:20px; border-radius:5px; background:var(--acc); min-width:2px; }
.bar .track { background:#eceff3; border-radius:5px; } .bar i.b2 { background:#8aa0ee; }
.note { background:var(--warnbg); color:var(--warn); border-radius:10px; padding:12px 16px; font-size:14px; margin:12px 0; }
.two { display:grid; grid-template-columns:240px 1fr; gap:16px; }
.list button { display:block; width:100%; text-align:left; border:1px solid var(--line); background:#fff; font:inherit;
               padding:9px 12px; border-radius:8px; margin-bottom:6px; cursor:pointer; font-size:14px; }
.list button.on { border-color:var(--acc); background:var(--acc2); color:var(--acc); font-weight:700; }
ul { margin:6px 0; padding-left:20px; } details summary { cursor:pointer; color:var(--acc); }
@media (max-width:760px) { .two { grid-template-columns:1fr; } .bar { grid-template-columns:1fr; } }
</style>
</head>
<body>
<header><div class="top">
<h1>강의자료 학습 에이전트 <small>정리 · 예상문제 · 검증</small></h1>
<nav id="nav"></nav>
</div></header>
<main id="main"></main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = (a, b) => b ? Math.round(a * 100 / b) : 0;
const norm = s => String(s).toLowerCase().replace(/[\s_\-–—·•()\[\]{}'"“”‘’`.,:;\/*]+/g, '');
const E = D.eval, A = E.A, B = E.B;
const best = B.held.hits >= A.held.hits ? 'B' : 'A';
const pool = D.lectures.flatMap(l => l[best].filter(q => !q.fail));
const tabs = ['개요', '강의 정리', '예상문제', '신뢰도 검증', '한계와 다음 단계'];
const vname = {A: 'A. 강의자료만', B: 'B. 강의자료 + 기출 분석'};

function overview() {
  const m = D.meta, w = E[best];
  return `<h2>무엇을 하는가</h2>
  <p class="lead">강의자료를 넣으면 내용을 정리하고, 기출 출제 방식을 반영한 예상문제를 만든다. 만든 결과는 사람이 믿기 전에 프로그램이 먼저 검증한다.</p>
  <div class="flow">
    <div><b>1. 읽기</b>PDF를 쪽 단위로 나누고 겹치는 파일을 뺀다</div>
    <div><b>2. 정리</b>강의별 요약과 핵심 개념, 근거 쪽 번호</div>
    <div><b>3. 기출 분석</b>시험지에서 유형과 출제 경향 추출</div>
    <div><b>4. 예상문제</b>강의당 ${m.per_lecture}문항, 정답과 근거 구절 포함</div>
    <div><b>5. 검증</b>근거 확인, 실제 시험 적중률, A/B 비교</div>
  </div>
  <h2>이번 실행 결과</h2>
  <div class="grid">
    <div class="card kpi"><span>입력</span><b>${m.lectures}개 강의</b><small>${m.pages}쪽, 시험 빈칸 ${D.exam.blanks}개</small></div>
    <div class="card kpi"><span>근거 검증 통과 (${best})</span><b>${w.passed} / ${w.generated}</b><small>통과하지 못한 ${w.generated - w.passed}문항은 버림</small></div>
    <div class="card kpi"><span>숨겨 둔 시험 적중률 (${best})</span><b>${pct(w.held.hits, w.held.total)}%</b><small>${w.held.total}칸 중 ${w.held.hits}칸</small></div>
    <div class="card kpi"><span>A/B 비교</span><b>${pct(A.held.hits, A.held.total)}% → ${pct(B.held.hits, B.held.total)}%</b><small>기출 분석을 넣기 전 → 넣은 후</small></div>
  </div>
  <div class="card" style="font-size:14px;color:var(--sub)">생성 시각 ${esc(m.made)} · 사용 모델 ${esc(m.models.join(', '))}
  ${m.skipped.length ? '<br>제외한 파일: ' + m.skipped.map(esc).join(' / ') : ''}</div>`;
}

let cur = 0;
function summary() {
  const l = D.lectures[cur], a = l.analysis, cs = a.concepts || [];
  return `<h2>강의 정리</h2><p class="lead">모든 개념에 근거 쪽 번호를 붙이고, 인용한 구절이 그 쪽에 실제로 있는지 확인했다. (전체 ${D.meta.concepts}개 중 ${D.meta.concepts_passed}개 확인됨)</p>
  <div class="two"><div class="list">${D.lectures.map((x, i) => `<button class="${i === cur ? 'on' : ''}" data-lec="${i}">${esc(x.id)}</button>`).join('')}</div>
  <div><div class="card"><b style="font-size:18px">${esc(a.title || l.id)}</b> <span class="badge gray">${l.pages}쪽</span>
  <ul>${(a.summary || []).map(s => `<li>${esc(s)}</li>`).join('')}</ul></div>
  <div class="card"><table><tr><th>개념</th><th>설명</th><th>근거</th></tr>
  ${cs.map(c => `<tr><td><b>${esc(c.name)}</b></td><td>${esc(c.explanation)}</td>
  <td>${c.fail ? `<span class="badge bad">미확인</span><br><small>${esc(c.fail)}</small>` : `<span class="badge ok">p.${esc(c.page)} 확인</span>`}</td></tr>`).join('')}
  </table></div></div></div>`;
}

let fl = '', ft = '';
function quiz() {
  const types = [...new Set(pool.map(q => q.type))];
  const shown = pool.filter(q => (!fl || q.lecture === fl) && (!ft || q.type === ft));
  return `<h2>예상문제</h2><p class="lead">근거 검증을 통과한 ${pool.length}문항 (방식 ${esc(vname[best])}). 답을 입력하거나 정답을 열어 볼 수 있다.</p>
  <div class="row" style="margin-bottom:12px">
  <select id="fl"><option value="">전체 강의</option>${D.lectures.map(l => `<option ${fl === l.id ? 'selected' : ''}>${esc(l.id)}</option>`).join('')}</select>
  <select id="ft"><option value="">전체 유형</option>${types.map(t => `<option ${ft === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>
  <span style="color:var(--sub);font-size:14px">${shown.length}문항</span></div>
  ${shown.map(q => `<div class="card" data-q="${q.idx}"><span class="badge">${esc(q.type)}</span><span class="badge gray">${esc(q.lecture)}</span>
  <div class="stem">${esc(q.stem)}</div>
  <div class="row"><input type="text" placeholder="답 입력"><button class="b" data-act="check">확인</button>
  <button class="b" data-act="show">정답 보기</button><span class="res"></span></div>
  <div class="ans"><b>정답: ${esc(q.answer)}</b>${(q.aliases || []).length ? ` <small>(${q.aliases.map(esc).join(', ')})</small>` : ''}
  <div class="src">근거 p.${esc(q.page)}: “${esc(q.evidence)}”</div></div></div>`).join('')}`;
}

function bar(label, a, b, cls) {
  return `<div class="bar"><span>${esc(label)}</span><div class="track"><i class="${cls || ''}" style="width:${pct(a, b)}%"></i></div><b>${pct(a, b)}% <small style="font-weight:400;color:var(--sub)">${a}/${b}</small></b></div>`;
}
function verify() {
  const rejected = D.lectures.flatMap(l => ['A', 'B'].flatMap(v => l[v].filter(q => q.fail).map(q => ({...q, v}))));
  const pa = D.lectures.flatMap(l => l.A.filter(q => !q.fail)), pb = D.lectures.flatMap(l => l.B.filter(q => !q.fail));
  const has = x => x !== null && x !== undefined;
  const cell = (r, p) => {
    const q = p[has(r.hit) ? r.hit : r.judge];
    const s = q ? `<br><small>${esc(q.stem)} → <b>${esc(q.answer)}</b></small>` : '';
    if (has(r.hit)) return `<span class="badge ok">적중</span>${s}`;
    if (has(r.judge)) return `<span class="badge warn">불인정</span><small>LLM은 적중이라 했으나 정답이 다름</small>${s}`;
    return '<span class="badge bad">미적중</span>';
  };
  const P = D.profile || {};
  return `<h2>1. 근거 검증 <small style="font-weight:400;color:var(--sub);font-size:14px">AI가 지어낸 내용을 거른다 (LLM 없이 코드로 확인)</small></h2>
  <div class="card"><p style="margin-top:0">문제마다 AI가 적어 낸 쪽 번호를 열어, 인용 구절과 정답이 그 쪽 원문에 실제로 있는지 대조한다. 없으면 버린다.</p>
  ${bar(vname.A, A.passed, A.generated)}${bar(vname.B, B.passed, B.generated, 'b2')}
  <details><summary>버려진 ${rejected.length}문항 보기</summary><table><tr><th>방식</th><th>문제</th><th>AI가 낸 정답</th><th>버린 이유</th></tr>
  ${rejected.map(q => `<tr><td>${q.v}</td><td>${esc(q.stem)}</td><td>${esc(q.answer)}</td><td><span class="badge bad">${esc(q.fail)}</span></td></tr>`).join('')}</table></details></div>

  <h2>2. 골든셋 적중률과 A/B 비교</h2>
  <div class="card"><p style="margin-top:0">실제 중간시험 빈칸 ${D.exam.blanks}개가 정답지(골든셋)다. 문항을 번갈아 둘로 나눠 ${D.exam.seen}칸은 B 방식에 예시로 주고,
  나머지 ${D.exam.held}칸은 어떤 방식에도 보여 주지 않고 채점에만 썼다. 예상문제 수는 두 방식 모두 강의당 ${D.meta.per_lecture}문항으로 같다.</p>
  <b>숨겨 둔 ${D.exam.held}칸 확정 적중률 (LLM 판정 + 코드로 정답 대조)</b>
  ${bar(vname.A, A.held.hits, A.held.total)}${bar(vname.B, B.held.hits, B.held.total, 'b2')}
  <b>비교: LLM 채점자의 판정만 믿었다면</b>
  ${bar(vname.A, A.held.judge_hits, A.held.total)}${bar(vname.B, B.held.judge_hits, B.held.total, 'b2')}
  ${A.seen ? `<b>참고: A 방식은 시험지를 전혀 보지 않았으므로 나머지 ${A.seen.total}칸으로도 채점 (확정 적중)</b>${bar('A, 나머지 절반', A.seen.hits, A.seen.total)}${bar('A, 시험 전체', A.seen.hits + A.held.hits, A.seen.total + A.held.total)}` : ''}
  </div>
  ${(D.notes || []).length ? `<div class="card"><b>검토 기록</b><ul>${D.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div>` : ''}
  <div class="note">표본이 ${D.exam.held}칸이고 방식마다 한 번씩만 실행했다. 2~3칸 차이는 우연일 수 있으므로 이 결과만으로 어느 방식이 낫다고 단정하지 않는다.</div>

  <h2>3. 적중 상세 <small style="font-weight:400;color:var(--sub);font-size:14px">판정 근거를 그대로 공개</small></h2>
  <div class="card"><table><tr><th>실제 시험 (【?】가 채점 대상)</th><th>정답</th><th>A</th><th>B</th></tr>
  ${A.held.rows.map((r, i) => `<tr><td class="pre">${esc(r.no)}. ${esc(r.stem)}</td><td><b>${esc(r.answer)}</b></td><td>${cell(r, pa)}</td><td>${cell(B.held.rows[i], pb)}</td></tr>`).join('')}
  </table></div>

  <h2>4. 기출에서 뽑은 출제 프로파일 <small style="font-weight:400;color:var(--sub);font-size:14px">B 방식에 넣은 정보</small></h2>
  <div class="card"><table><tr><th>유형</th><th>비중</th><th>묻는 방식</th></tr>
  ${(P.types || []).map(t => `<tr><td><b>${esc(t.name)}</b></td><td>${esc(t.share)}%</td><td>${esc(t.description)}</td></tr>`).join('')}</table>
  <ul>${(P.tendencies || []).map(t => `<li>${esc(t)}</li>`).join('')}</ul></div>`;
}

function limits() {
  return `<h2>아직 믿으면 안 되는 부분</h2>
  <div class="card"><ul>
  <li><b>표본이 작다.</b> 채점에 쓴 빈칸이 ${D.exam.held}개이고 한 번씩만 실행했다. A/B 차이가 우연인지 가리려면 반복 실행과 더 많은 시험지가 필요하다.</li>
  <li><b>LLM 채점자는 틀린다.</b> 이번 실행에서 LLM이 적중이라고 한 것 중 A ${A.held.judge_hits - A.held.hits}건, B ${B.held.judge_hits - B.held.hits}건은 정답 대조에서 탈락했다. 대조를 통과한 것만 셌지만, 이 기준이 사람 판정과 얼마나 맞는지는 아직 재지 않았다.</li>
  <li><b>근거 검증은 "원문에 있는가"만 본다.</b> 문제가 좋은 문제인지, 문장이 자연스러운지는 확인하지 않는다. 계산 문제의 정답도 검산하지 않는다. 반대로 수식 글자가 깨진 쪽에서는 맞는 문제도 버려진다.</li>
  <li><b>강의 길이와 상관없이 문항 수가 같다.</b> 47쪽 강의도 22쪽 강의도 ${D.meta.per_lecture}문항이라 긴 강의의 세부 내용(코드 빈칸 등)을 덜 다룬다.</li>
  <li><b>한 과목, 한 시험이다.</b> 빈칸형 시험 하나로 확인한 결과라서 객관식·서술형 과목에서도 되는지는 모른다.</li>
  <li><b>그림은 읽지 않는다.</b> 글자만 추출하므로 그림 안에만 있는 내용은 빠진다.${D.exam.unparsed.length ? ` 시험 ${D.exam.unparsed.map(esc).join(', ')}번은 문제가 그림이라 채점에서 제외했다.` : ''}</li>
  </ul></div>
  <h2>다음 단계</h2>
  <div class="card"><ul>
  <li>시험지를 더 모아 한 회차를 통째로 숨기고 채점 (지금은 한 시험지를 반으로 나눔)</li>
  <li>예상문제 50~100개를 직접 좋음/나쁨으로 매겨 LLM 채점자의 정확도 측정</li>
  <li>강의별 핵심 개념 정답지를 만들어 정리의 누락률 측정</li>
  <li>풀이 기록을 저장해 틀린 개념 위주로 다시 내는 개인 맞춤 복습</li>
  <li>파일 업로드 화면 (지금은 폴더를 지정해 실행)</li>
  </ul></div>`;
}

const views = [overview, summary, quiz, verify, limits];
let tab = Math.min(tabs.length - 1, Math.max(0, +location.hash.slice(1) || 0));
function render() {
  document.getElementById('nav').innerHTML = tabs.map((t, i) => `<button class="${i === tab ? 'on' : ''}" data-tab="${i}">${t}</button>`).join('');
  document.getElementById('main').innerHTML = `<section class="on">${views[tab]()}</section>`;
}
document.addEventListener('click', e => {
  const t = e.target;
  if (t.dataset.tab) { tab = +t.dataset.tab; render(); window.scrollTo(0, 0); }
  else if (t.dataset.lec) { cur = +t.dataset.lec; render(); }
  else if (t.dataset.act) {
    const card = t.closest('[data-q]'), q = pool[+card.dataset.q];
    if (t.dataset.act === 'show') card.querySelector('.ans').classList.toggle('on');
    else {
      const v = norm(card.querySelector('input').value), res = card.querySelector('.res');
      const ok = v && [q.answer, ...(q.aliases || [])].some(a => norm(a) === v);
      res.textContent = ok ? '정답' : '오답'; res.className = 'res ' + (ok ? 'ok' : 'bad');
      if (!ok) card.querySelector('.ans').classList.add('on');
    }
  }
});
document.addEventListener('change', e => {
  if (e.target.id === 'fl') { fl = e.target.value; render(); }
  if (e.target.id === 'ft') { ft = e.target.value; render(); }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.matches('[data-q] input')) e.target.closest('[data-q]').querySelector('[data-act=check]').click();
});
render();
</script>
</body>
</html>
"""


def build(data: dict, out: Path) -> Path:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out.write_text(TEMPLATE.replace("__DATA__", payload), "utf-8")
    return out


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    print(build(json.loads((root / "data" / "result.json").read_text("utf-8")), root / "report.html"))
