# Changelog

## 0.3.1

### Changed: factories default to `ProcessSafeCounterSource`

`Id64.multiplicative`, `Id64.feistel`, `Id64.identity`, and `build_id64` take `process_safe=True` by default and construct `ProcessSafeCounterSource`. Pass `process_safe=False` to keep `PersistentCounterSource`.

This is a behavior change for existing factory callers:

- A sidecar `<state_file>.lock` file is created next to the state file.
- The factory `block_size` default remains **4096**. It is not replaced by `ProcessSafeCounterSource`'s own default of 256.
- `process_safe` is an argument of `build_id64`, not a field on `Id64Config`. Existing serialized configs stay valid and become process-safe when built.

### Fixed: out-of-range `instance_id` raises

`Layout64.compose`, `Id64(...)`, and the factories raise `ValueError` when `instance_id` is outside `[0, 2**instance_bits - 1]`. Previously `compose` masked the value to the field width, so an id such as `65536` on the default 16-bit layout became `0` and could collide with another shard. Sequence overflow still raises `OverflowError`. `Id64Config.from_dict` already applied this range check and now shares it with `compose`.

### Fixed: docs

- The multi-process README example passes `a` and `b` to `MultiplyOddPermutation` (the constructor requires both). README and `MULTI_PROCESS.md` snippets use runnable constructor arguments.
- `PersistentCounterSource`'s warning points at [Migration](https://github.com/erickh826/permid64#migration), and that README section now exists.

### Added

- `LICENSE` (MIT, copyright 2026 erickh826).

## 0.3.0

### New: ProcessSafeCounterSource

Added `ProcessSafeCounterSource` — a multi-process–safe counter source for
Gunicorn prefork, uWSGI, and `multiprocessing` deployments.

- Uses `fcntl.lockf` (OFD semantics on Linux ≥ 3.15) via a sidecar `.lock`
  file, so locks are per-open-file-description and survive fork without
  deadlock.
- Thread-safe via `threading.Lock`.
- Atomic state writes via temp-file + rename (carried over from v0.2).
- Emits a `UserWarning` (once per process) when the state file is on NFS/CIFS
  (detected via `statfs(2)` `f_type`; no false positives on Docker overlay).
- `PersistentCounterSource` now emits a `UserWarning` on first use, directing
  users to `ProcessSafeCounterSource`.

### Implementation note: PID check must live in `next()`, not `_reserve_block()`

The fork-safety PID check is intentionally placed in `next()` rather than in
`_reserve_block()`.  This is a non-obvious correctness requirement:

If a child process inherits a live in-memory block (`_next < _limit`),
`_reserve_block()` is never reached — the child would silently serve IDs from
the same block as the parent, producing duplicates.  By invalidating the block
in `next()`, a fresh block reservation is forced on the child's very first call,
regardless of how full the inherited block was.

Moving this check into `_reserve_block()` re-introduces the fork-mid-block
duplicate-ID bug.  The comment in `source.py` documents this explicitly to
guard against future "simplification" refactors.

### No API breaking changes

`PersistentCounterSource` remains available.  `PermId64ConfigError` is added
to the public API (not yet raised; reserved for the v0.5 `ReservedBlockSource`
coordinator path).

## 0.2.0

- Added fixed-width **Base62** (11 characters, `0-9A-Za-z`) and **Crockford Base32** (13 uppercase characters) codecs in `permid64.codec`, with `u64_to_*` / `*_to_u64` helpers.
- Extended `Id64` with `next_base62`, `decode_base62`, `next_base32`, `decode_base32`, and factory `Id64.identity` (uses `IdentityPermutation`).
- Added experimental `Id64Config` and `build_id64` in `permid64.config` for JSON-friendly configuration round-trips.

## 0.1.0

- Initial release: persistent counter, `Layout64`, multiplicative and Feistel permutations, `Id64`, `decode`.
