import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseAnswer, parseInline } from '../src/answerFormat.ts';

test('headings start sections and the echoed question is dropped', () => {
  const s = parseAnswer('Question: How many ADUs?\n\n## Statewide baseline: Vermont\nPopulation (2025 estimate): 644,663\n\n## Evidence\nSome text.');
  assert.deepEqual(s.map((x) => x.title), ['Statewide baseline: Vermont', 'Evidence']);
  const p = s[0].blocks[0];
  assert.equal(p.kind, 'para');
  assert.equal(p.kind === 'para' && p.label, 'Population (2025 estimate)');
});

test('capitalized labels become bold labels', () => {
  const [sec] = parseAnswer('MODEL ESTIMATE Scenario 1: Accessory dwelling units, Vermont (VT)');
  const p = sec.blocks[0];
  assert.equal(p.kind === 'para' && p.label, 'MODEL ESTIMATE');
});

test('bullets and numbers become lists', () => {
  const [sec] = parseAnswer('- one\n- two\n\n1. first\n2. second');
  assert.equal(sec.blocks.length, 2);
  assert.deepEqual(sec.blocks.map((b) => b.kind === 'list' && b.ordered), [false, true]);
  assert.equal(sec.blocks[0].kind === 'list' && sec.blocks[0].items.length, 2);
});

test('markdown tables become tables', () => {
  const [sec] = parseAnswer('| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |');
  const t = sec.blocks[0];
  assert.equal(t.kind, 'table');
  assert.deepEqual(t.kind === 'table' && t.rows, [['1', '2'], ['3', '4']]);
});

test('inline bold, code and links; links only http(s); no markup passes through', () => {
  const parts = parseInline('See **this** and `pew_2026_adu` at https://example.org/a. <script>x</script>');
  assert.deepEqual(parts.map((p) => p.kind), ['text', 'bold', 'text', 'code', 'text', 'link', 'text']);
  assert.equal(parts[5].href, 'https://example.org/a');
  assert.equal(parts[6].text, '. <script>x</script>'); // stays text, rendered as text
  assert.ok(!parseInline('javascript:alert(1)').some((p) => p.kind === 'link'));
});
