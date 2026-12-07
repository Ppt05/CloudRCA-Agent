import { test } from 'node:test';
import assert from 'node:assert/strict';
import { layoutGraph } from '../app/graph.ts';

const edge = (caller: string, callee: string, span = '1') => ({ caller, callee, evidence: [{ trace_id: 't', span_id: span }] });

test('nodes are layered by BFS depth from roots', () => {
  const layout = layoutGraph(['frontend', 'checkout', 'payment', 'cart'],
    [edge('frontend', 'checkout'), edge('checkout', 'payment'), edge('checkout', 'cart')], {}, {});
  const depth = Object.fromEntries(layout.nodes.map(n => [n.id, n.depth]));
  assert.deepEqual(depth, { frontend: 0, checkout: 1, payment: 2, cart: 2 });
});

test('a cycle without roots still places every node', () => {
  const layout = layoutGraph(['a', 'b'], [edge('a', 'b'), edge('b', 'a')], {}, {});
  assert.equal(layout.nodes.length, 2);
});

test('edges with error spans are marked and node heat follows partial score', () => {
  const evidence = { 'ev:span:t/9': { error_marked: true } };
  const layout = layoutGraph(['a', 'b'], [edge('a', 'b', '9')], evidence, { a: 0, b: 0.5 });
  assert.equal(layout.edges[0].error, true);
  assert.equal(layout.edges[0].evidenceId, 'ev:span:t/9');
  assert.equal(layout.nodes.find(n => n.id === 'b')!.heat, 1);
  assert.equal(layout.nodes.find(n => n.id === 'a')!.heat, 0);
});
