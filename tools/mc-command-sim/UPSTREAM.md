# Bundled command parser and simulator

- Project: `guantou-guantou/Minecraft-Command-Simulator`
- Revision: `7addd9eeb4429d0910d832f69d4b28aa3712022d`
- Upstream version field: `0.2.0`
- License: MIT; the unmodified upstream license is in `vendor/LICENSE`.
- Bundled scope: all **155 Git-tracked upstream files**, **1,338,097 bytes**, are preserved byte-for-byte, including source, CLI, language services, editor, plugins, tests and fixtures, generic demo, syntax documentation, Electron source, build configuration, lockfile and icon/design assets. No `.git`, `node_modules`, installed application, build output or language runtime is included.
- Complete file mapping, byte counts and SHA-256 values: [upstream-source-map.json](../../assets/upstream-source-map.json). There are two path-only mappings: upstream `README.md` is stored as `vendor/UPSTREAM-README.source.txt`, and upstream `AGENTS.md` as `vendor/AGENTS.source.txt`. Their original bytes are retained. The historical README's repository-relative Releases link is provenance text; the historical AGENTS file is not an active package instruction file.
- The old metadata-only alias `vendor/upstream-package.json` has been replaced by the canonical upstream `vendor/package.json`. The duplicate alias is removed; the vendor tree contains the 155 mapped upstream files.
- Local additions outside `vendor/`: `mctool.ts` is the command-line adapter and `artifacts.ts` handles supported file import/inspection and conversion. These adapters have their own tests and are not upstream implementation modifications.
- No npm package installation is required for the CLI on a supported Node runtime with native TypeScript stripping. The upstream desktop application has its own dependencies and is not part of this CLI workflow.

This is an offline research and test tool, not a Minecraft runtime. See `mctool.ts help` and `references/toolchain.md` for the exact evidence boundaries.

## Reusing the source snapshot

Run the bundled CLI through the MCT entry point or `node mctool.ts help` from this directory. Node.js 24+ supplies native TypeScript stripping and Brotli support for the local CLI adapters. The upstream syntax manual is [vendor/docs/语法教学.md](vendor/docs/语法教学.md).

The Electron/editor source is included for inspection and rebuilding. Its `package-lock.json` records npm dependencies, but those dependencies and Electron binaries are not bundled. Rebuilding the desktop app requires separately installing the upstream npm dependencies and Electron runtime in a development checkout. `vendor/src/ui/App.tsx` requires the Electron desktop bridge; the Vite development server alone does not provide a standalone browser application.

Keep `vendor/LICENSE` with copied or modified upstream sources. Source inclusion and passing offline tests do not establish current Bedrock/NetEase compatibility, game precision, TPS or visual behavior. The generic syntax/demo/test fixtures are tool-protocol evidence; this package does not import the parent research weapon project or deployable gameplay builds.
