/** File import and source conversion, not a game runtime or lossless NBT editor. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { brotliDecompressSync } from 'node:zlib';
import { importMcstructure } from './vendor/src/nbt/mcstructure.ts';
import { parseBdx, bdxToCells, templateCells, type BdxCell } from './vendor/src/bdx/bdx.ts';
import { cellsToMcsim } from './vendor/src/convert/to-mcsim.ts';
import { parse } from './vendor/src/language/parser.ts';
import type { SavedEntity } from './vendor/src/engine/structure.ts';
import type { Vec3 } from './vendor/src/language/types.ts';

export const MAX_INPUT_BYTES = 128 * 1024 * 1024;
export const MAX_BDX_OUTPUT_BYTES = 256 * 1024 * 1024;
export interface ImportedArtifact {
  format: 'mcstructure' | 'bdx'; source: string; sha256: string;
  cells: BdxCell[]; entities: SavedEntity[]; warnings: string[];
  dimensions?: Vec3; origin?: Vec3; author?: string;
}

export function importArtifact(filename: string): ImportedArtifact {
  const source = path.resolve(filename);
  const stat = fs.statSync(source);
  if (!stat.isFile() || stat.size > MAX_INPUT_BYTES) throw new Error('Input must be a regular file within the 128 MiB input budget.');
  const bytes = fs.readFileSync(source);
  const sha256 = createHash('sha256').update(bytes).digest('hex');
  if (path.extname(source).toLowerCase() === '.mcstructure') {
    const template = importMcstructure(new Uint8Array(bytes));
    return { format: 'mcstructure', source, sha256, dimensions: template.size, origin: template.origin,
      cells: templateCells(template), entities: template.entities,
      warnings: ['Imported through the fixed simulator file model. Use the typed NBT reader for exact source-field inspection; conversion is not a lossless editor.'] };
  }
  if (path.extname(source).toLowerCase() === '.bdx') {
    if (bytes.subarray(0, 3).toString('ascii') !== 'BD@') throw new Error('BDX input must start with BD@.');
    const decompressed = brotliDecompressSync(bytes.subarray(3), { maxOutputLength: MAX_BDX_OUTPUT_BYTES });
    const parsed = parseBdx(new Uint8Array(decompressed));
    const converted = bdxToCells(parsed);
    return { format: 'bdx', source, sha256, cells: converted.cells, entities: [], author: parsed.author,
      warnings: [...new Set([...parsed.warnings, ...converted.warnings,
        'Only the bundled BDX opcode/model subset is supported. BDX cell conversion does not recover external behavior packs or arbitrary entity semantics.'])] };
  }
  throw new Error('Expected .mcstructure or .bdx input.');
}

export function inspectArtifact(imported: ImportedArtifact) {
  const ids: Record<string, number> = {};
  const modes: Record<string, number> = {};
  let commandBlocks = 0, conditional = 0, delayed = 0, blank = 0;
  for (const { block } of imported.cells) {
    ids[block.id] = (ids[block.id] ?? 0) + 1;
    if (block.cb) {
      commandBlocks++;
      modes[block.id] = (modes[block.id] ?? 0) + 1;
      if (block.states.conditional_bit === true) conditional++;
      if (block.cb.delay > 0) delayed++;
      if (!block.cb.command.trim()) blank++;
    }
  }
  return { schema: 'mct.artifact-inspection.v1', evidence: 'STATIC', in_game: 'not_run',
    source: imported.source, sha256: imported.sha256, format: imported.format,
    dimensions: imported.dimensions ?? null, origin: imported.origin ?? null, author: imported.author ?? null,
    counts: { totalCells: imported.cells.length,
      nonAirCells: imported.cells.filter(c => c.block.id !== 'minecraft:air').length,
      commandBlocks, conditional, delayed, blank, entities: imported.entities.length },
    blockIds: ids, commandModes: modes, warnings: imported.warnings };
}

export function convertToMcsim(imported: ImportedArtifact, offset: Vec3 = [0, 0, 0], includeEntities = false, fills = true) {
  if (offset.length !== 3 || offset.some(v => !Number.isFinite(v))) throw new Error('Offset requires three finite numbers.');
  const converted = cellsToMcsim(imported.cells, imported.entities, {
    offset, fills, entities: includeEntities, source: path.basename(imported.source), warnings: imported.warnings,
  });
  const program = parse(converted.text);
  const omitted = imported.entities.length - converted.stats.entities;
  const filteredPlayers = includeEntities ? imported.entities.filter(e => e.type === 'minecraft:player').length : 0;
  return { ...converted, diagnostics: program.diagnostics, omittedEntities: omitted,
    warnings: [...imported.warnings, ...converted.notes,
      ...(!includeEntities && omitted ? [`${omitted} imported entities omitted; pass --entities to request the converter's supported entity model.`] : []),
      ...(filteredPlayers ? [`${filteredPlayers} player entities omitted by the converter even with --entities; player state is not restored.`] : []),
      ...(program.diagnostics.length ? ['Generated text has DSL diagnostics. Inspect conditional heads, graph geometry and unsupported syntax before executing.'] : [])] };
}

function save(filename: string, text: string, force: boolean, source: string) {
  const dest = path.resolve(filename);
  if (dest === path.resolve(source)) throw new Error('Output must not replace the input.');
  if (fs.existsSync(dest)) {
    const inputStat = fs.statSync(source), outputStat = fs.statSync(dest);
    if (fs.realpathSync(dest) === fs.realpathSync(source) ||
        (inputStat.dev === outputStat.dev && inputStat.ino === outputStat.ino)) {
      throw new Error('Output must not replace an alias of the input.');
    }
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.writeFileSync(dest, text, { encoding: 'utf8', flag: force ? 'w' : 'wx' });
}

export function main(args: string[]): number {
  if (!args.length || ['help', '--help', '-h'].includes(args[0])) {
    console.log('artifacts.ts inspect INPUT [--out JSON] [--force]\nartifacts.ts to-mcsim INPUT --out FILE [--offset X,Y,Z] [--entities] [--no-fills] [--force]\nSTATIC file-model conversion only; Node.js 24+, no npm or Python brotli dependency.');
    return 0;
  }
  const [action, filename, ...rest] = args;
  if (!['inspect', 'to-mcsim'].includes(action) || !filename) throw new Error('Use inspect INPUT or to-mcsim INPUT; see --help.');
  let output: string | undefined, offset: Vec3 = [0, 0, 0];
  let force = false, entities = false, fills = true;
  for (let i = 0; i < rest.length; i++) {
    const arg = rest[i];
    if (arg === '--out') { output = rest[++i]; if (!output) throw new Error('--out needs a file path.'); }
    else if (arg === '--offset') {
      const fields = rest[++i]?.split(',');
      const values = fields?.map(Number);
      if (!values || values.length !== 3 || fields!.some(v => !v.trim()) || values.some(v => !Number.isFinite(v))) throw new Error('--offset requires X,Y,Z.');
      offset = values as Vec3;
    } else if (arg === '--force') force = true;
    else if (arg === '--entities') entities = true;
    else if (arg === '--no-fills') fills = false;
    else throw new Error(`Unknown option: ${arg}`);
  }
  const imported = importArtifact(filename);
  if (action === 'inspect') {
    const result = inspectArtifact(imported);
    const text = JSON.stringify(result, null, 2) + '\n';
    if (output) save(output, text, force, filename); else process.stdout.write(text);
    if (output) console.log(JSON.stringify({ evidence: 'STATIC', report: path.resolve(output), counts: result.counts }));
    return 0;
  }
  if (!output) throw new Error('to-mcsim requires --out; source files are never overwritten.');
  const converted = convertToMcsim(imported, offset, entities, fills);
  save(output, converted.text, force, filename);
  console.log(JSON.stringify({ evidence: 'STATIC', in_game: 'not_run', output: path.resolve(output),
    sourceSha256: imported.sha256, stats: converted.stats, omittedEntities: converted.omittedEntities,
    diagnostics: converted.diagnostics, warnings: converted.warnings }, null, 2));
  return converted.diagnostics.length ? 2 : 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { process.exitCode = main(process.argv.slice(2)); }
  catch (error) { console.error(JSON.stringify({ ok: false, error: error instanceof Error ? error.message : String(error) })); process.exitCode = 1; }
}
