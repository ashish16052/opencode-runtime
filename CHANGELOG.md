# Changelog

## [Unreleased]

### Fixed
- Windows: exiting `OpenCodeRuntime` raised `CancelledError` / `KeyboardInterrupt` without Ctrl+C being pressed. The opencode server now starts in its own process group and is stopped with `TerminateProcess` instead of POSIX signals (#5, reported by @kuzyara)
- Windows: process-group helpers no longer call `os.killpg` / `os.getpgid` / `SIGKILL`, which don't exist on Windows
- Windows: spawn the resolved `opencode` path so npm's `.cmd` shim is found
- HTTP client ignores system proxy settings (`trust_env=False`); the server is always on `127.0.0.1`, and proxies could reject local requests with 403 (#5)

### Changed
- CI runs tests on Linux, macOS and Windows with Python 3.10 and 3.14

## [0.5.0]

### Added
- SQLite-backed server registry at `~/.opencode-runtime/servers/registry.db` — persistent, atomic, supports concurrent claims
- `ServerState` enum (STARTING, RUNNING, STOPPING, FAILED) for type-safe state tracking
- Health probes: process liveness check + HTTP health endpoint verification; display status shows running/starting/unhealthy/stale/failed
- `inspect` command: detailed server info (PID, port, uptime, idle time, runtime version, health)
- Server metadata: track `runtime_version` and `last_used_at` timestamp

### Changed
- Registry moved from PID files to SQLite — no API changes, same registry operations
- All state tracking uses `ServerState` enum instead of string literals (type safety)
- Server startup now lazy — contexts don't auto-create default server, start on first `session()` call
- `runtime.close()` now stops only servers that `OpenCodeRuntime` instance itself started; servers it merely attached to (already running, started by another process or the CLI) are left alone (safe for multi-process deployments)

### Fixed
- one `OpenCodeRuntime` exiting would terminate servers created by other processes or CLI — now scoped to servers it actually started

## [0.4.1] - 2026-07-09

### Fixed
- `server.py`: set `OPENCODE_CONFIG` env var instead of the unrecognised `OPENCODE_CONFIG_HOME` — without this fix the `config` dict (model, permissions, etc.) was never read by the opencode binary, silently ignored every time
- `client.py`: SSE stream now terminates only on `session.idle` or `session.error`; previously `session.status {type: "idle"}` caused the generator to exit early, dropping any events that followed — including `permission.asked`
- `session.py`: `ask()` now propagates the real server error message from `event.raw["properties"]["error"]`; previously it always raised the generic fallback `"unknown error from opencode server"` because `event.text` is always `None` for `session.error` events

## [0.4.0] - 2026-07-07

### Changed
- Renamed project from `opencode-harness` to `opencode-runtime` — package, imports, CLI, and registry directory all updated
- `OpenCodeHarness` → `OpenCodeRuntime`, `OpenCodeHarnessError` → `OpenCodeRuntimeError`
- CLI command renamed from `opencode-harness` to `opencode-runtime`
- On-disk registry moved from `~/.opencode-harness/servers/` to `~/.opencode-runtime/servers/`
- Install: `pip install opencode-runtime`

See [MIGRATION.md](./MIGRATION.md) for full migration steps from `opencode-harness`.

## [0.3.0] - 2026-07-07

### Added
- CLI ↔ library registry integration — instances started by `OpenCodeRuntime` appear in `opencode-runtime ps` and can be managed with `stop` and `health`
- `OpenCodeRuntime` and `opencode-runtime serve` share the same registry — same key, same instance, no duplicate spawning
- Registry as single source of truth — `ServerManager` always consults the registry on every `session()` call; external changes (CLI `stop-all`, another process) are reflected immediately without restart
- `stop()` and `stop-all` always terminate the instance process regardless of which actor started it; registry entry is cleaned up atomically
- `workspace` and `user_id` stored in registry entries for both library and CLI-started instances

## [0.2.0] - 2026-07-06

### Added
- `opencode-runtime` CLI — `serve`, `ps`, `stop`, `stop-all`, `health` subcommands
- `serve` starts an OpenCode instance detached (background process)
- `serve --workspace` and `--user-id` for multi-tenant isolation — each unique combination gets its own instance
- `ps` lists all tracked instances with status, uptime, and project; shows workspace/user columns when in use
- `health` checks liveness of an instance by ID
- `stop` / `stop-all` terminate instances and clean up registry entries
- `registry` module — PID file registry at `~/.opencode-runtime/servers/` with `0o600` permissions
- Polished terminal UI — ANSI colour, structured output, uptime display

## [0.1.0] - 2026-07-05

### Added
- `OpenCodeRuntime` — managed instance lifecycle with async context manager
- `OpenCodeSession` — `ask()`, `stream()`, `abort()`, `close()`
- `ServerManager` — per-`(workspace, user_id, project_dir, materials, config)` registry with key-based workspace isolation
- `OpenCodeClient` — thin HTTP/SSE client with HTTP Basic auth
- `stream()` yields every event OpenCode emits unfiltered — text deltas, tool calls, thinking, status updates, and permission requests; `event.text` populated for text-bearing events, `event.raw` carries the full payload
- `OpenCodeEvent` and `OpenCodeResponse` — typed output primitives
- `OpenCodeRuntimeError`, `OpenCodeNotFoundError`, `OpenCodeServerError`, `OpenCodeTimeoutError` — error hierarchy
- `runtime_dir` — opt-in isolation giving each instance its own `HOME`, config, and conversation history
- `materials` — copy OpenCode-native files (`AGENTS.md`, `.opencode/skills/`, etc.) into the workspace before start
- `workspace` and `user_id` — multi-tenant session isolation
- `raw_client` — escape hatch to any OpenCode server endpoint
- `session_id` — pass an existing OpenCode session ID to resume a previous conversation; readable after the first `ask()`/`stream()` call
