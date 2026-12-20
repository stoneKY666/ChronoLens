const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../..');

for (const folder of ['histfig', 'chronolens-kokoro']) {
  const js = fs.readFileSync(path.join(root, folder, 'assets/course/app.js'), 'utf8');
  const start = js.indexOf('function matchQuestion(');
  const end = js.indexOf('const actions=', start);
  const click = js.slice(js.indexOf("document.addEventListener('click'"), js.indexOf("document.addEventListener('keydown'"));
  const el = {dataset: {}};
  let listener;
  const ctx = {
    $: () => el, document: {querySelector: () => ({}), addEventListener: (_, fn) => listener = fn},
    blockClick: false, pick: '', manual() {}, camera() {}, render() {}, by() {}, ico() {}, esc: String,
    S: {}, E: [], L: [], N: [{name: '同名人物'}],
  };
  assert.ok(start >= 0 && end > start);
  vm.runInNewContext(js.slice(start, end) + click, ctx);
  for (let i = 0; i < 10; i++) {
    const hero = '测试人物' + i;
    ctx.N[0].name = hero;
    const qs = ctx.S.questions = ['入仕', '变法', '调任', '交游'].map((key,j) => ({
      question: hero + '的' + key + '？', pattern: hero + '|' + key, answer: '答案' + i + '-' + j,
    }));
    for (const [j, q] of qs.entries()) {
      listener({target: {closest: () => ({dataset: {q: String(j)}})}});
      assert.ok(el.innerHTML.includes('<p>' + q.answer + '</p>'));
      assert.equal(ctx.matchQuestion(qs, q.question, ctx.N), q);
      assert.equal(ctx.matchQuestion(qs, q.question.slice(0, -1) + '?', ctx.N), q);
    }
    assert.equal(ctx.matchQuestion(qs, hero, ctx.N), undefined);
    assert.equal(ctx.matchQuestion(qs, '变法和交游', ctx.N), undefined);
    assert.equal(ctx.matchQuestion(qs, hero + '何时调任', ctx.N), qs[2]);
    qs[0].pattern += '|原因|如何|什么时候|任职经历';
    qs[1].pattern += '|任职经历|生平';
    assert.equal(ctx.matchQuestion(qs, hero+'什么时候', ctx.N), undefined);
    assert.equal(ctx.matchQuestion(qs, hero+'的任职经历', ctx.N), undefined);
    assert.equal(ctx.matchQuestion(qs, hero+'调任的原因', ctx.N),qs[2]);
    qs[3].question = qs[0].question;
    listener({target: {closest: () => ({dataset: {q: '3'}})}});
    assert.ok(el.innerHTML.includes('<p>' + qs[3].answer + '</p>'));
  }
  console.log(folder, '40 synthetic preset clicks and typed questions passed');

  // Execute the template against the repository's original M4 gold labels, without modifying eval outputs.
  const lesson = JSON.parse(fs.readFileSync(path.join(root, 'chronolens-kokoro/assets/course/lesson.json')));
  const items = fs.readFileSync(path.join(root, 'histfig/tests/fixtures/m4_qa.jsonl'), 'utf8').trim().split(/\r?\n/)
    .map(JSON.parse).filter(it => it.metric === 'M4');
  const nodes = lesson.socialNetwork.nodes;
  const locations = lesson.locations;
  let route, correct = 0;
  Object.assign(ctx, {
    N: nodes, E: lesson.timelineEvents, L: locations, S: lesson,
    choose(id) {
      const kind = nodes.some(n => n.id === id) ? 'node' : locations.some(l => l.id === id) ? 'location' : 'event';
      route = kind + ':' + id;
    },
    event: () => ({}), reset() {}, render() {
      route = 'preset:' + lesson.questions.findIndex(q => q.personIds === ctx.persons);
    },
  });
  el.insertAdjacentHTML = () => {};
  for (const item of items) {
    route = 'none';
    ctx.qa(item.input.question);
    if (item.gold.accept.includes(route)) correct++;
    else console.log('miss', item.id, route, item.input.question);
  }
  console.log(folder, 'M4', correct, '/', items.length);
  assert.ok(correct >= 72);
}
