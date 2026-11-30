/** Protocol probes, not deployable gameplay or Minecraft game validation. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { parse } from '../vendor/src/language/parser.ts';
import { Simulation } from '../vendor/src/engine/simulation.ts';
import { DIR_ID, type Vec3 } from '../vendor/src/language/types.ts';
import type { BlockData } from '../vendor/src/engine/types.ts';

const O: Vec3 = [0, 0, 0];
function load(source: string): Simulation {
  const program = parse(source);
  assert.deepEqual(program.diagnostics, []);
  return new Simulation(program);
}
function says(sim: Simulation) {
  return sim.events.flatMap(event => event.type === 'chat' && event.kind === 'say' ? [[event.tick, event.text]] : []);
}
function block(command: string, mode = 'cha', facing = 'east', conditional = false, delay = 0): BlockData {
  return {
    id: `minecraft:${mode === 'cha' ? 'chain_' : mode === 'rep' ? 'repeating_' : ''}command_block`,
    states: { facing_direction: DIR_ID[facing], conditional_bit: conditional },
    cb: { command, delay, power: mode === 'cha' ? 'always_on' : 'needs_redstone', line: 0, rotation: [0, 0] },
  };
}

function conditionalRepeatFixture(): Simulation {
  const sim = load('ent(type=cow,position=(4,0,0),name=input)');
  // The DSL rejects any conditional first block, including repeating heads.
  // These are engine-level physical-block fixtures, not accepted DSL syntax.
  sim.world.setBlockData([0,0,0], block('testfor @e[name=input]', 'imp'));
  sim.world.setBlockData([1,0,0], block('say branch', 'rep', 'east', true));
  sim.world.setBlockData([2,0,0], block('say tail'));
  return sim;
}

test('virtual conditional failure skips only that node; unconditional continuation still executes', () => {
  const sim = load(`chain probe:
    /testfor @a[name=absent]
    cb(conditional=true)
    /say conditional
    /say continuation`);
  sim.activate('probe');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0, 'continuation']]);
});

test('positioned chain also continues after a failed conditional node', () => {
  const sim = load(`chain probe at (0,0,0):
    /testfor @a[name=absent]
    cb(conditional=true)
    /say conditional
    /say continuation`);
  sim.activate('probe');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0, 'continuation']]);
});

test('physical air gap ends traversal, but immediate runChain ignores that world topology', () => {
  const source = `chain probe at (0,0,0):
    /say head
    /say bridge
    /say tail`;
  const physical = load(source);
  physical.runCommand('setblock 1 0 0 air', null, O);
  physical.activate('probe');
  physical.advance(1);
  assert.deepEqual(says(physical), [[0, 'head']]);
  const immediate = load(source);
  immediate.runCommand('setblock 1 0 0 air', null, O);
  immediate.runChain('probe');
  assert.deepEqual(says(immediate), [[0, 'head'], [0, 'bridge'], [0, 'tail']]);
});

test('conditional at a turn tests its facing-back block, not the caller that reached it', () => {
  const sim = load(`chain probe at (0,0,0):
    /say head
    cb(facing=south,conditional=true)
    /say turn
    /say after`);
  // Entry at (0,0,0) points east into (1,0,0), whose back is north (1,0,-1), not entry.
  sim.activate('probe');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0, 'head'], [0, 'after']]);
});

test('setblock blank chain connector can bridge a gap and reach the tail in the same SIM tick', () => {
  const sim = load('');
  sim.world.setBlockData([0,0,0], block('setblock 1 0 0 chain_command_block ["facing_direction"=5]', 'imp'));
  sim.world.setBlockData([2,0,0], block('say tail'));
  sim.activateAt([0,0,0]);
  sim.advance(1);
  assert.deepEqual(says(sim), [[0, 'tail']]);
  assert.equal(sim.world.getBlockData([1,0,0]).cb, undefined);
});

test('blank connector does not succeed, so a following conditional child is skipped', () => {
  const sim = load('');
  sim.world.setBlockData([0,0,0], block('setblock 1 0 0 chain_command_block ["facing_direction"=5]', 'imp'));
  sim.world.setBlockData([2,0,0], block('say conditional-tail', 'cha', 'east', true));
  sim.activateAt([0,0,0]);
  sim.advance(1);
  assert.deepEqual(says(sim), []);
});

test('actual clone command copies command-block payload before next-block traversal', () => {
  const sim = load('');
  sim.world.setBlockData([0,0,0], block('clone 10 0 0 10 0 0 1 0 0', 'imp'));
  sim.world.setBlockData([10,0,0], block('say cloned-leaf'));
  sim.activateAt([0,0,0]);
  sim.advance(1);
  assert.deepEqual(says(sim), [[0, 'cloned-leaf']]);
  assert.equal(sim.world.getBlockData([1,0,0]).cb?.command, 'say cloned-leaf');
});

test('removing next block while running stops this activation immediately', () => {
  const sim = load(`chain probe at (0,0,0):
    /setblock 1 0 0 air
    /say removed
    /say beyond`);
  sim.activate('probe');
  sim.advance(1);
  assert.deepEqual(says(sim), []);
});

test('queued delayed block removed before due time becomes a no-op', () => {
  const sim = load(`chain probe at (0,0,0):
    /say head
    cb(delay=2)
    /say tail`);
  sim.activate('probe');
  sim.advance(1);
  sim.runCommand('setblock 1 0 0 air', null, O);
  sim.advance(3);
  assert.deepEqual(says(sim), [[0, 'head']]);
});

test('repeat and delayed continuation have independent scheduled ticks; immediate mode ignores delay', () => {
  const source = `chain probe at (0,0,0):
    cb(mode=rep,power=needs_redstone,delay=2)
    /say head
    cb(delay=1)
    /say tail`;
  const sim = load(source);
  sim.activate('probe');
  sim.advance(6);
  assert.deepEqual(says(sim), [[2,'head'],[3,'tail'],[4,'head'],[5,'tail']]);
  const immediate = load(source);
  immediate.runChain('probe');
  assert.deepEqual(says(immediate), [[0,'head'],[0,'tail']]);
  assert.equal(immediate.events.filter(event => event.type === 'trace' && event.status === 'unimplemented').length, 2);
});

test('multiple chains are queued/interleaved, not atomic chain transactions or parallel CPU threads', () => {
  const sim = load(`chain a at (0,0,0):
    /say a0
    /say a1
chain b at (0,0,2):
    /say b0
    /say b1`);
  sim.activate('a');
  sim.activate('b');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0,'a0'],[0,'b0'],[0,'a1'],[0,'b1']]);
});

test('redstone blocks are data only here: placing beside impulse does not autoactivate it', () => {
  const sim = load('chain probe at (1,0,0):\n    /say activated');
  assert.equal(sim.runCommand('setblock 0 0 0 redstone_block', null, O), true);
  sim.advance(2);
  assert.deepEqual(says(sim), []);
  sim.activateAt([1,0,0]);
  sim.advance(1);
  assert.deepEqual(says(sim), [[2,'activated']]);
});

test('already copied always-on repeating block is not automatically registered as powered', () => {
  const sim = load('');
  const source = block('say copied-repeat','rep');
  source.cb!.power = 'always_on';
  sim.world.setBlockData([10,0,0], source);
  sim.runCommand('clone 10 0 0 10 0 0 1 0 0', null, O);
  sim.advance(2);
  assert.deepEqual(says(sim), []);
  sim.activateAt([1,0,0]);
  sim.advance(2);
  assert.deepEqual(says(sim), [[2,'copied-repeat'],[3,'copied-repeat']]);
});

test('duplicate impulse activation executes twice in same tick in this simulator', () => {
  const sim = load('chain probe at (0,0,0):\n    /say once');
  sim.activate('probe');
  sim.activate('probe');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0,'once'],[0,'once']]);
});

test('cycle is not last-execution-tick guarded: SIM repeats until queue cap', () => {
  const sim = load('');
  sim.world.gamerules.maxcommandchainlength = 7;
  sim.world.setBlockData([0,0,0], block('say start', 'imp'));
  sim.world.setBlockData([1,0,0], block('say one','cha','south'));
  sim.world.setBlockData([1,0,1], block('say two','cha','west'));
  sim.world.setBlockData([0,0,1], block('say three','cha','north'));
  // Close the loop using a chain block at start (explicit activation still supported).
  sim.world.setBlockData([0,0,0], block('say start','cha','east'));
  sim.activateAt([0,0,0]);
  sim.advance(1);
  assert.equal(says(sim).length, 7);
  assert.equal(says(sim).filter(([,text]) => text === 'start').length, 2);
  assert.ok(sim.events.some(event => event.type === 'chat' && event.kind === 'error' && event.text.includes('limit')));
});

test('queue execution cap is shared by independent chains, not a measured Bedrock per-chain budget', () => {
  const sim = load('chain a:\n    /say a\nchain b:\n    /say b');
  sim.world.gamerules.maxcommandchainlength = 1;
  sim.activate('a');
  sim.activate('b');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0,'a']]);
  assert.ok(sim.events.some(event => event.type === 'chat' && event.kind === 'error' && event.text.includes('limit')));
});

test('setting the same block ID and states returns false, not a new activation signal', () => {
  const sim = load('');
  assert.equal(sim.runCommand('setblock 1 0 0 chain_command_block ["facing_direction"=5]', null, O), true);
  assert.equal(sim.runCommand('setblock 1 0 0 chain_command_block ["facing_direction"=5]', null, O), false);
});

test('replacing a successful predecessor does not invalidate cached last result in this simulator', () => {
  const sim = load('chain probe at (0,0,0):\n    /say old-head');
  sim.activate('probe');
  sim.advance(1);
  assert.equal(sim.runCommand('setblock 0 0 0 stone', null, O), true);
  sim.world.setBlockData([1,0,0], block('say stale-last', 'cha', 'east', true));
  sim.activateAt([1,0,0]);
  sim.advance(1);
  // Document a model gap: the predecessor is now stone but rt.last remains true.
  assert.deepEqual(says(sim), [[0,'old-head'],[1,'stale-last']]);
});

test('DSL rejects a conditional repeat entry even though physical runtime can model its block data', () => {
  const program = parse('chain branch at (1,0,0):\n    cb(mode=rep,conditional=true)\n    /say branch');
  assert.ok(program.diagnostics.some(item => item.message.includes('first command block') && item.message.includes('conditional')));
  const sim = conditionalRepeatFixture();
  sim.activateAt([0,0,0]);
  sim.activateAt([1,0,0]);
  sim.advance(1);
  assert.deepEqual(says(sim), [[0,'branch'],[0,'tail']]);
});

test('trunk success stays latched while trunk stops updating; changing input alone does not refresh it', () => {
  const sim = conditionalRepeatFixture();
  sim.activateAt([0,0,0]);
  sim.activateAt([1,0,0]);
  sim.advance(1);
  assert.equal(sim.runCommand('kill @e[name=input]', null, O), true);
  sim.advance(2);
  assert.deepEqual(says(sim), [[0,'branch'],[0,'tail'],[1,'branch'],[1,'tail'],[2,'branch'],[2,'tail']]);
});

test('failed repeat condition skips its command but still schedules the unconditional tail in this model', () => {
  const sim = conditionalRepeatFixture();
  sim.runCommand('kill @e[name=input]', null, O);
  sim.activateAt([0,0,0]);
  sim.activateAt([1,0,0]);
  sim.advance(3);
  assert.deepEqual(says(sim), [[0,'tail'],[1,'tail'],[2,'tail']]);
  assert.equal(sim.events.filter(event => event.type === 'trace' && event.status === 'condition_false' && event.message.includes('conditional block')).length, 3);
});

test('false trunk refresh after an already queued branch is observed one SIM tick later', () => {
  const sim = conditionalRepeatFixture();
  sim.activateAt([0,0,0]);
  sim.activateAt([1,0,0]);
  sim.advance(1);
  sim.runCommand('kill @e[name=input]', null, O);
  // Next repeat job was already appended at tick 0; this trunk refresh is queued after it.
  sim.activateAt([0,0,0]);
  sim.advance(2);
  assert.deepEqual(says(sim), [[0,'branch'],[0,'tail'],[1,'branch'],[1,'tail'],[2,'tail']]);
});

test('entry queue order changes first-tick branch result; same-tick is not order-independent', () => {
  const trunkFirst = conditionalRepeatFixture();
  trunkFirst.activateAt([0,0,0]);
  trunkFirst.activateAt([1,0,0]);
  trunkFirst.advance(1);
  assert.deepEqual(says(trunkFirst), [[0,'branch'],[0,'tail']]);
  const branchFirst = conditionalRepeatFixture();
  branchFirst.activateAt([1,0,0]);
  branchFirst.activateAt([0,0,0]);
  branchFirst.advance(2);
  assert.deepEqual(says(branchFirst), [[0,'tail'],[1,'branch'],[1,'tail']]);
});

test('fresh simulator with copied block payload has no previous trunk-success latch', () => {
  const original = conditionalRepeatFixture();
  original.activateAt([0,0,0]);
  original.activateAt([1,0,0]);
  original.advance(1);
  const fresh = load('');
  for (const pos of [[0,0,0],[1,0,0],[2,0,0]] as Vec3[]) {
    fresh.world.setBlockData(pos, original.world.getBlockData(pos));
  }
  fresh.activateAt([1,0,0]);
  fresh.advance(1);
  assert.deepEqual(says(fresh), [[0,'tail']]);
  // This is a model restart probe; it does not reproduce a Bedrock save/reload.
});

test('reset clears runtime cache and scheduler instead of persisting latched conditions', () => {
  const program = parse('chain trunk at (0,0,0):\n    /say trunk\nchain branch at (1,0,0):\n    cb(mode=rep,power=needs_redstone)\n    /say branch\n    /say tail');
  assert.deepEqual(program.diagnostics, []);
  program.chains.find(chain => chain.name === 'branch')!.nodes[0].cb.conditional = true;
  const sim = new Simulation(program);
  sim.activate('trunk');
  sim.activate('branch');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0,'trunk'],[0,'branch'],[0,'tail']]);
  sim.reset();
  sim.activate('branch');
  sim.advance(1);
  assert.deepEqual(says(sim), [[0,'tail']]);
});
