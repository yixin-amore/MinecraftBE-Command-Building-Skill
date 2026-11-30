#!/usr/bin/env node
import { readFileSync } from 'node:fs';
import { createBuiltinRegistry } from './vendor/src/engine/builtins.ts';
import { Simulation } from './vendor/src/engine/simulation.ts';
import { KNOWN_COMMANDS } from './vendor/src/engine/known-commands.ts';
import { evaluate, parseMolang } from './vendor/src/engine/molang.ts';
import { readTransform } from './vendor/src/plugins/fmbe/core.ts';
import { verify as verifyNx } from './vendor/src/plugins/nxtree/core.ts';
import { grammarOf } from './vendor/src/language/grammar.ts';
import { lintCommands } from './vendor/src/language/cmdlint.ts';
import { parse } from './vendor/src/language/parser.ts';
import { runTests } from './vendor/src/engine/testrun.ts';

const SIMULATOR_REVISION = '7addd9eeb4429d0910d832f69d4b28aa3712022d' as const;

export type CommandCheck = {
  command: string;
  syntax: 'valid' | 'invalid' | 'not_parsed';
  simulator: 'full' | 'record_only' | 'unsupported' | 'unknown';
  evidence: 'SRC';
  simulatorRevision: typeof SIMULATOR_REVISION;
  diagnostics: string[];
};

export function checkCommand(command: string): CommandCheck {
  const source = command.trim();
  if (!source || /[\r\n\0]/.test(source)) {
    return { command, syntax: 'invalid', simulator: 'unknown', evidence: 'SRC', simulatorRevision: SIMULATOR_REVISION, diagnostics: ['Expected one non-empty command line'] };
  }
  const name = source.replace(/^\//, '').trim().split(/\s+/, 1)[0].toLowerCase();
  const diagnostics = lintCommands(`/${source.replace(/^\//, '')}`).map((d) => `line ${d.line}: ${d.message}`);
  const spec = createBuiltinRegistry().get(name);
  let syntax: CommandCheck['syntax'];
  if (diagnostics.length) syntax = 'invalid';
  else if (grammarOf(name)) syntax = 'valid';
  else if (KNOWN_COMMANDS.has(name)) syntax = 'not_parsed';
  else syntax = 'invalid';
  let simulator: CommandCheck['simulator'];
  if (spec?.support === 'full') simulator = 'full';
  else if (spec?.support === 'record') simulator = 'record_only';
  else if (KNOWN_COMMANDS.has(name)) simulator = 'unsupported';
  else simulator = 'unknown';
  if (syntax === 'not_parsed') diagnostics.push('Known Bedrock command; this bundled grammar has no production for it.');
  if (simulator === 'record_only') diagnostics.push('The simulator records or validates this command but does not reproduce its game effect.');
  if (simulator === 'unsupported') diagnostics.push('Known command, but no executable implementation is registered in this simulator.');
  if (simulator === 'full') diagnostics.push('Registered simulator implementation; behavior may still be a subset of Bedrock.');
  return { command, syntax, simulator, evidence: 'SRC', simulatorRevision: SIMULATOR_REVISION, diagnostics };
}

export function evaluateMolang(
  source: string,
  vars: Record<string, number | string | null> = {},
  temp: Record<string, number | string | null> = {},
  tick = 0,
  since = 0,
  position: [number, number, number] = [0, 0, 0],
) {
  const script = parseMolang(source);
  const context = {
    vars: { ...vars },
    temp: { ...temp },
    query(name: string, args: number[]) {
      if (name === 'life_time') return tick / 20;
      if (name === 'anim_time') return (tick - since) / 20;
      if (name === 'position') return position[Math.max(0, Math.min(2, Math.trunc(args[0] ?? 0)))];
      if (name === 'is_alive') return 1;
      return 0;
    },
  };
  const result = evaluate(script, context);
  return { ...result, vars: context.vars, temp: context.temp, evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, scope: 'MCSim Molang subset' };
}

export function verifyNxs(spec: Parameters<typeof verifyNx>[0]) {
  const result = verifyNx(spec);
  return { ...result, evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, scope: 'bundled MCSim NX plugin; not Minecraft execution' };
}

export function simulateSource(
  source: string,
  options: { chain?: string; ticks?: number; runTests?: boolean; only?: string[] } = {},
) {
  const program = parse(source);
  if (program.diagnostics.length) return { evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, status: 'parse_error', diagnostics: program.diagnostics };
  if (options.runTests) {
    const results = runTests(program, undefined, options.only ? new Set(options.only) : undefined);
    if (!results.length) return { evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, status: 'no_tests', tests: [], passed: 0, total: 0 };
    const failed = results.some((r) => !r.passed);
    return { evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, status: failed ? 'failed' : 'passed', tests: results, passed: results.filter((r) => r.passed).length, total: results.length };
  }
  const sim = new Simulation(program);
  const chainName = options.chain ?? program.chains[0]?.name;
  if (!chainName) return { evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, status: 'no_chain', tick: sim.tick, events: [] };
  if (options.ticks !== undefined) {
    if (!Number.isInteger(options.ticks) || options.ticks < 0 || options.ticks > 100000) {
      return { evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, status: 'invalid_ticks', diagnostics: ['ticks must be an integer in 0..100000'] };
    }
    sim.activate(chainName);
    sim.advance(options.ticks);
  } else sim.runChain(chainName);
  return { evidence: 'SIM', simulatorRevision: SIMULATOR_REVISION, status: 'ran', chain: chainName, tick: sim.tick, events: sim.events };
}

function jsonArg(text: string | undefined, label: string): Record<string, number | string | null> {
  if (!text) return {};
  const parsed = JSON.parse(text);
  if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error(`${label} must be a JSON object`);
  return parsed;
}

function usage() {
  return [
    'MCTool — offline Bedrock command, structure-adjacent and model-math helpers',
    '  syntax <command line>     (MCSim grammar coverage only)',
    '  simulate <file.mcsim> [--chain NAME] [--ticks N] [--test] [--only a,b]',
    '  nxs <spec.json>',
    '  molang <expression> [--vars JSON] [--temp JSON] [--tick N] [--since N] [--position x,y,z]',
    '  fmbe-command <playanimation command>',
    '  help',
    'Evidence scope: this is an offline simulator/parser snapshot, never a game runtime.',
  ].join('\n');
}

function option(args: string[], name: string): string | undefined {
  const i = args.indexOf(name);
  if (i < 0) return undefined;
  if (i + 1 >= args.length) throw new Error(`${name} requires a value`);
  return args[i + 1];
}

export function main(args: string[] = process.argv.slice(2)): number {
  const [verb, ...rest] = args;
  try {
    if (!verb || verb === 'help' || verb === '--help' || verb === '-h') {
      console.log(usage());
      return 0;
    }
    if (verb === 'syntax') {
      const result = checkCommand(rest.join(' '));
      console.log(JSON.stringify(result, null, 2));
      return result.syntax === 'invalid' ? 1 : result.syntax === 'not_parsed' ? 3 : 0;
    }
    if (verb === 'fmbe-command') {
      const command = rest.join(' ');
      const parsed = readTransform(command);
      console.log(JSON.stringify({ command, constantAssignments: parsed, evidence: 'SRC', simulatorRevision: SIMULATOR_REVISION, scope: 'constant assignments only; dynamic expressions are not extracted' }, null, 2));
      return parsed ? 0 : 1;
    }
    if (verb === 'molang') {
      const expression = rest.find((v) => !v.startsWith('--'));
      if (!expression) throw new Error('molang requires one expression');
      const tick = Number(option(rest, '--tick') ?? 0);
      const since = Number(option(rest, '--since') ?? 0);
      const posText = option(rest, '--position') ?? '0,0,0';
      const position = posText.split(',').map(Number);
      if (position.length !== 3 || position.some((n) => !Number.isFinite(n))) throw new Error('--position must be x,y,z');
      const result = evaluateMolang(expression, jsonArg(option(rest, '--vars'), '--vars'), jsonArg(option(rest, '--temp'), '--temp'), tick, since, position as [number, number, number]);
      console.log(JSON.stringify(result, null, 2));
      return 0;
    }
    if (verb === 'nxs') {
      const file = rest.find((v) => !v.startsWith('--'));
      if (!file) throw new Error('nxs requires a JSON spec file');
      const spec = JSON.parse(readFileSync(file, 'utf8'));
      const result = verifyNxs(spec);
      console.log(JSON.stringify(result, null, 2));
      return result.analysis.problems.length ? 1 : 0;
    }
    if (verb === 'simulate') {
      const file = rest.find((v) => !v.startsWith('--'));
      if (!file) throw new Error('simulate requires an .mcsim file');
      const source = readFileSync(file, 'utf8');
      if (rest.includes('--test')) {
        const selected = option(rest, '--only');
        const result = simulateSource(source, { runTests: true, only: selected ? selected.split(',').map((s) => s.trim()) : undefined });
        console.log(JSON.stringify(result, null, 2));
        return result.status === 'passed' ? 0 : result.status === 'no_tests' ? 4 : 1;
      }
      const ticksText = option(rest, '--ticks');
      const result = simulateSource(source, { chain: option(rest, '--chain'), ticks: ticksText === undefined ? undefined : Number(ticksText) });
      console.log(JSON.stringify(result, null, 2));
      return result.status === 'ran' ? 0 : result.status === 'no_chain' ? 4 : 1;
    }
    throw new Error(`Unknown tool command: ${verb}`);
  } catch (error) {
    console.error(JSON.stringify({ error: error instanceof Error ? error.message : String(error) }, null, 2));
    return 2;
  }
}

if (import.meta.main) process.exitCode = main();
