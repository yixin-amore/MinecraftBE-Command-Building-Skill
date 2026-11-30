import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { brotliCompressSync } from 'node:zlib';
import { importArtifact, inspectArtifact, convertToMcsim, main } from '../artifacts.ts';
import { buildBdx } from '../vendor/src/bdx/bdx.ts';

const fixture = new URL('../vendor/tests/fixtures/test_structure.mcstructure', import.meta.url);

function tempDir(t: { after: (fn: () => void) => void }): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'mct-artifacts-'));
  t.after(() => {
    const resolved = fs.realpathSync(dir);
    assert.equal(path.dirname(resolved), fs.realpathSync(os.tmpdir()));
    assert.ok(path.basename(resolved).startsWith('mct-artifacts-'));
    fs.rmSync(resolved, { recursive: true });
  });
  return dir;
}

test('real structure fixture imports with STATIC evidence and source identity', () => {
  const imported = importArtifact(fileURLToPath(fixture));
  const report = inspectArtifact(imported);
  assert.equal(report.evidence, 'STATIC');
  assert.equal(report.sha256.length, 64);
  assert.ok(report.counts.commandBlocks > 0);
  assert.equal(report.in_game, 'not_run');
});

test('Node built-in brotli imports a neutral BDX without Python dependencies', t => {
  const temp = tempDir(t);
  const body = buildBdx([{ pos: [3, 2, 1], block: { id: 'minecraft:stone', states: {} } }], 'probe');
  const filename = path.join(temp, 'neutral.bdx');
  fs.writeFileSync(filename, Buffer.concat([Buffer.from('BD@'), brotliCompressSync(body.content)]));
  const imported = importArtifact(filename);
  assert.equal(imported.author, 'probe');
  assert.equal(imported.cells.length, 1);
  const converted = convertToMcsim(imported);
  assert.equal(converted.diagnostics.length, 0);
  assert.match(converted.text, /stone/);
});

test('invalid or truncated input is rejected rather than marked compatible', t => {
  const temp = tempDir(t);
  for (const suffix of ['mcstructure', 'bdx', 'txt']) {
    const filename = path.join(temp, `bad.${suffix}`);
    fs.writeFileSync(filename, 'invalid');
    assert.throws(() => importArtifact(filename));
  }
});

test('conversion exposes omitted entities and parse diagnostics', () => {
  const imported = { format: 'bdx' as const, source: 'probe.bdx', sha256: 'probe', warnings: [], cells: [],
    entities: [{ type: 'cow', name: null, pos: [0, 0, 0] as [number,number,number], rot: [0,0] as [number,number], tags: [], items: {} }] };
  const result = convertToMcsim(imported);
  assert.equal(result.omittedEntities, 1);
  assert.match(result.warnings.join(' '), /omitted/);
  assert.throws(() => convertToMcsim(imported, [0, NaN, 0]));
});

test('explicit BDX air is counted separately from non-air cells', () => {
  const imported = { format: 'bdx' as const, source: 'probe.bdx', sha256: 'probe', warnings: [], entities: [],
    cells: [
      { pos: [0,0,0] as [number,number,number], block: { id: 'minecraft:air', states: {} } },
      { pos: [1,0,0] as [number,number,number], block: { id: 'minecraft:stone', states: {} } },
    ] };
  const result = inspectArtifact(imported);
  assert.equal(result.counts.totalCells, 2);
  assert.equal(result.counts.nonAirCells, 1);
});

test('enabled entity conversion still reports filtered player state', () => {
  const entity = { name: null, pos: [0,0,0] as [number,number,number], rot: [0,0] as [number,number], tags: [], items: {} };
  const imported = { format: 'mcstructure' as const, source: 'probe.mcstructure', sha256: 'probe', warnings: [], cells: [],
    entities: [{ ...entity, type: 'minecraft:player' }, { ...entity, type: 'minecraft:cow' }] };
  const result = convertToMcsim(imported, [0,0,0], true);
  assert.equal(result.stats.entities, 1);
  assert.equal(result.omittedEntities, 1);
  assert.match(result.warnings.join(' '), /player entities omitted/);
});

test('CLI preserves existing output and input files by default', t => {
  const temp = tempDir(t);
  const source = path.join(temp, 'neutral.bdx');
  const body = buildBdx([{ pos: [0,0,0], block: { id: 'minecraft:stone', states: {} } }]);
  fs.writeFileSync(source, Buffer.concat([Buffer.from('BD@'), brotliCompressSync(body.content)]));
  const target = path.join(temp, 'existing.mcsim');
  fs.writeFileSync(target, 'keep');
  assert.throws(() => main(['to-mcsim', source, '--out', target]));
  assert.equal(fs.readFileSync(target, 'utf8'), 'keep');
  assert.throws(() => main(['inspect', source, '--out', source, '--force']));
  assert.throws(() => main(['to-mcsim', source, '--out', target, '--unknown']));
  assert.throws(() => main(['to-mcsim', source, '--out', target, '--offset', '1,,3']));
  const alias = path.join(temp, 'alias.mcsim');
  fs.linkSync(source, alias);
  assert.throws(() => main(['to-mcsim', source, '--out', alias, '--force']));
});
