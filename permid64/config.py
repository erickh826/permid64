"""
config.py — Serializable generator configuration (experimental in v0.2).

``Id64Config`` + :func:`build_id64` round-trip to a plain ``dict`` for docs,
CLI prototypes, and config files.  They do **not** replace careful key
management in production.

.. note::
    ``build_id64`` currently hard-codes a dispatch table over the three
    built-in permutation kinds (``"multiplicative"``, ``"feistel"``,
    ``"identity"``).
    A future release will replace this with a **registry pattern** so that
    third-party permutation implementations can be registered and resolved by
    name without modifying this module.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, cast

from .generator import Id64
from .layout import Layout64, _check_instance_id
from .permutation import (
    Feistel64Permutation,
    IdentityPermutation,
    MultiplyOddPermutation,
    Permutation64Protocol,
)
from .source import _make_counter_source

Kind = Literal["multiplicative", "feistel", "identity"]

_DEFAULT_A = 0x9E3779B185EBCA87
_DEFAULT_B = 0x6A09E667F3BCC909
_DEFAULT_KEY = 0xDEADBEEFCAFEBABE


@dataclass(frozen=True, repr=False)
class Id64Config:
    """
    Parameters describing how to build an :class:`Id64`.

    This is intentionally small; it mirrors the three factory constructors on
    ``Id64`` plus optional non-default layout and permutation constants.
    """

    kind: Kind
    instance_id: int
    state_file: str
    """Path to the counter state file.  May be relative or absolute.  Relative
    paths are resolved against the working directory at the time
    :func:`build_id64` is called, not at config construction time.  Use an
    absolute path for production deployments to avoid ambiguity."""
    block_size: int = 4096
    instance_bits: int = 16
    sequence_bits: int = 48
    a: int | None = None
    b: int | None = None
    key: int | None = None
    rounds: int = 6

    def __repr__(self) -> str:
        """Log-safe representation — permutation secrets (a, b, key) are redacted."""
        return (
            f"Id64Config(kind={self.kind!r}, instance_id={self.instance_id}, "
            f"state_file={self.state_file!r}, block_size={self.block_size}, "
            f"instance_bits={self.instance_bits}, sequence_bits={self.sequence_bits}, "
            f"a={'<redacted>' if self.a is not None else None}, "
            f"b={'<redacted>' if self.b is not None else None}, "
            f"key={'<redacted>' if self.key is not None else None}, "
            f"rounds={self.rounds})"
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-friendly dict (``None`` values included)."""
        # String form: cast() evaluates its type argument, and dict[...] is
        # a TypeError on Python 3.8. The annotation above is postponed.
        return cast("dict[str, Any]", asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Id64Config:
        """
        Deserialize from :meth:`to_dict` output.

        Validates ``instance_id`` against the configured ``instance_bits``
        range so that misconfigured files surface a clear error here rather
        than producing silent bit-truncation at :meth:`Layout64.compose` time.
        """
        kind = data["kind"]
        if kind not in ("multiplicative", "feistel", "identity"):
            raise ValueError(f"unsupported kind: {kind!r}")
        instance_id = int(data["instance_id"])
        instance_bits = int(data.get("instance_bits", 16))
        # Same range check as Layout64.compose / Id64 (no silent masking).
        _check_instance_id(instance_id, instance_bits)
        return cls(
            kind=cast(Kind, kind),
            instance_id=instance_id,
            state_file=str(data["state_file"]),
            block_size=int(data.get("block_size", 4096)),
            instance_bits=instance_bits,
            sequence_bits=int(data.get("sequence_bits", 48)),
            a=(None if data.get("a") is None else int(data["a"])),
            b=(None if data.get("b") is None else int(data["b"])),
            key=(None if data.get("key") is None else int(data["key"])),
            rounds=int(data.get("rounds", 6)),
        )


def build_id64(cfg: Id64Config, process_safe: bool = True) -> Id64:
    """
    Construct :class:`Id64` from a configuration object.

    ``process_safe`` defaults to True (``ProcessSafeCounterSource``, sidecar
    ``<state_file>.lock``).  ``process_safe=False`` uses
    ``PersistentCounterSource``.  ``cfg.block_size`` is forwarded unchanged
    (default 4096, not ``ProcessSafeCounterSource``'s own default of 256).

    ``process_safe`` is a call argument, not a field of :class:`Id64Config`,
    so existing serialized configs stay valid.  Building them now selects
    the process-safe counter unless ``process_safe=False`` is passed.

    Out-of-range ``instance_id`` values raise ``ValueError`` (same rule as
    :meth:`Layout64.compose` and :meth:`Id64Config.from_dict`).
    """
    if cfg.instance_bits + cfg.sequence_bits != 64:
        raise ValueError("instance_bits + sequence_bits must equal 64")
    # Reject before opening the state file, including for Id64Config objects
    # built directly rather than via from_dict.
    _check_instance_id(cfg.instance_id, cfg.instance_bits)

    permutation: Permutation64Protocol
    if cfg.kind == "identity":
        permutation = IdentityPermutation()
    elif cfg.kind == "multiplicative":
        a = _DEFAULT_A if cfg.a is None else cfg.a
        b = _DEFAULT_B if cfg.b is None else cfg.b
        if a % 2 == 0:
            # build_id64 surfaces this as a config-layer error with a clearer
            # message than MultiplyOddPermutation.__init__ would produce.
            # MultiplyOddPermutation remains the authoritative mathematical
            # validator; this guard exists solely for DX.
            raise ValueError(
                f"Id64Config.a must be odd for multiplicative permutation, got {a:#x}. "
                "Choose an odd constant (e.g. the default 0x9E3779B185EBCA87)."
            )
        permutation = MultiplyOddPermutation(a=a, b=b)
    elif cfg.kind == "feistel":
        key = _DEFAULT_KEY if cfg.key is None else cfg.key
        permutation = Feistel64Permutation(key=key, rounds=cfg.rounds)
    else:
        raise ValueError(f"unknown kind: {cfg.kind!r}")

    layout: Layout64 | None = None
    if cfg.instance_bits != 16 or cfg.sequence_bits != 48:
        layout = Layout64(cfg.instance_bits, cfg.sequence_bits)

    source = _make_counter_source(cfg.state_file, cfg.block_size, process_safe)
    return Id64(cfg.instance_id, source, permutation, layout)
