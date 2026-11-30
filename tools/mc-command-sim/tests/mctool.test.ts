import test from 'node:test';
import assert from 'node:assert/strict';
import { checkCommand, evaluateMolang, simulateSource, verifyNxs } from '../mctool.ts';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { parse } from '../vendor/src/language/parser.ts';
import { Simulation } from '../vendor/src/engine/simulation.ts';

const here = dirname(fileURLToPath(import.meta.url));

test('command syntax and simulator support are separate', () => {
  const implemented = checkCommand('execute as @a at @s run say ready');
  assert.equal(implemented.syntax, 'valid');
  assert.equal(implemented.simulator, 'full');
  assert.equal(implemented.evidence, 'SRC');

  const knownButMissing = checkCommand('damage @s 3');
  assert.equal(knownButMissing.syntax, 'valid');
  assert.equal(knownButMissing.simulator, 'unsupported');

  const knownWithoutGrammar = checkCommand('hud @a');
  assert.equal(knownWithoutGrammar.syntax, 'not_parsed');
  assert.equal(knownWithoutGrammar.simulator, 'unsupported');

  const invalid = checkCommand('execute as @a run');
  assert.equal(invalid.syntax, 'invalid');
});

test('Molang subset evaluates a numeric expression with explicit inputs', () => {
  const result = evaluateMolang('v.x=math.sin(30); return v.x > 0.4', {}, {}, 0, 0, [0, 0, 0]);
  assert.equal(result.value, 1);
  assert.equal(result.vars.x, 0.49999999999999994);
  assert.equal(result.scope, 'MCSim Molang subset');
  assert.equal(result.evidence, 'SIM');
});

test('accepted query names do not imply entity-state simulation', () => {
  assert.equal(evaluateMolang('q.is_baby').value, 0);
  assert.equal(evaluateMolang('q.is_alive').value, 1);
  assert.equal(evaluateMolang('v.undefined_controller_state').value, null);
  assert.throws(() => evaluateMolang('q.camera_rotation(0)'), /not simulated/);
  const sim = new Simulation(parse('ent(type=fox, position=(0,64,0), name=probe)'));
  assert.equal(sim.runCommand(
    'playanimation @e[name=probe] animation.a none 0 "v.baby=q.is_baby;v.alive=q.is_alive;" ctl',
    null, [0, 64, 0],
  ), true);
  assert.equal(sim.findEntity('probe')!.molang.baby, 0);
  assert.equal(sim.findEntity('probe')!.molang.alive, 1);
});

test('standalone Molang and entity animations use different lifetime origins', () => {
  const sim = new Simulation(parse(''));
  sim.advance(10);
  assert.equal(sim.runCommand('summon fox 0 64 0', null, [0, 64, 0]), true);
  assert.equal(sim.runCommand(
    'playanimation @e[type=fox] animation.a none 0 "v.life=q.life_time;v.anim=q.anim_time;" ctl',
    null, [0, 64, 0],
  ), true);
  sim.advance(20);
  assert.equal(sim.world.entities[0].molang.life, 1);
  assert.equal(sim.world.entities[0].molang.anim, 1);
  assert.equal(evaluateMolang('q.life_time', {}, {}, 30, 10).value, 1.5);
  assert.equal(evaluateMolang('q.anim_time', {}, {}, 30, 10).value, 1);
});

test('NX plugin checks branch points in a disposable MCSim scene', () => {
  const result = verifyNxs({
    counts: [2, 1, 1],
    spacing: [1, 1, 1],
    center: [0, 0, 0],
    yawTag: 'probe_yaw',
    pitchTag: 'probe_pitch',
    action: 'particle minecraft:basic_flame_particle ~ ~ ~',
    helperPos: [8, 8, 8],
  });
  assert.equal(result.analysis.matchesGrid, true);
  assert.equal(result.analysis.branches, 2);
  assert.deepEqual(result.analysis.problems, []);
  assert.equal(result.evidence, 'SIM');
});

test('simulation runs tests from the bundled fixture', () => {
  const source = readFileSync(join(here, 'fixtures', 'smoke.mcsim'), 'utf8');
  const result = simulateSource(source, { runTests: true });
  assert.equal(result.status, 'passed');
  assert.equal(result.passed, 1);
});

test('positioned extreme offsets alter context; explicit rebasing protects the entity position', () => {
  const program = parse([
    'region(from=(-2,-40000,-2), to=(2,40000,2))',
    'probe = ent(type=armor_stand, position=(0,64,0), name="probe")',
  ].join('\n'));
  assert.deepEqual(program.diagnostics, []);
  const safe = new Simulation(program);
  const safeEntity = safe.findEntity('probe')!;
  assert.equal(safe.runCommand(
    'execute as @e[name=probe] positioned as @s positioned ~0.5 ~-32768 ~0.5 positioned as @s run tp @s ~ ~ ~',
    null,
    [0, 64, 0],
  ), true);
  assert.deepEqual(safeEntity.pos, [0.5, 64, 0.5]);

  const unsafe = new Simulation(program);
  const unsafeEntity = unsafe.findEntity('probe')!;
  assert.equal(unsafe.runCommand(
    'execute as @e[name=probe] positioned as @s positioned ~0.5 ~-32768 ~0.5 run tp @s ~ ~ ~',
    null,
    [0, 64, 0],
  ), true);
  assert.deepEqual(unsafeEntity.pos, [1, -32704, 1]);
});

test('test mode distinguishes an empty test suite from a passing test suite', () => {
  const result = simulateSource('chain probe:\n    /say not-a-test\n', { runTests: true });
  assert.equal(result.status, 'no_tests');
});
