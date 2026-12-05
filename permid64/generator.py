"""
generator.py — Id64: the main public façade.

Usage
-----
    # Multiplicative (fast, simpler)
    gen = Id64.multiplicative(
        instance_id=42,
        state_file="id64.state",
        block_size=4096,
        a=0x9E3779B185EBCA87,
        b=0x6A09E667F3BCC909,
    )

    # Feistel (better statistical mixing)
    gen = Id64.feistel(
        instance_id=42,
        state_file="id64.state",
        block_size=4096,
        key=0xDEADBEEFCAFEBABE,
        rounds=6,
    )

    id_val = gen.next_u64()      # -> int  (unsigned 64-bit)
    meta   = gen.decode(id_val)  # -> DecodedId(raw, instance_id, sequence)

    # Fixed-width string tokens (same integer space as next_u64)
    tok = gen.next_base62()
    meta2 = gen.decode_base62(tok)

    # No permutation — layout + counter only (see IdentityPermutation)
    gen_plain = Id64.identity(instance_id=42, state_file="plain.state")

    # process_safe=True (default since 0.3.1) uses ProcessSafeCounterSource
    # and creates a sidecar "<state_file>.lock". block_size stays 4096
    # (it is not replaced by ProcessSafeCounterSource's default of 256).
    # process_safe=False keeps PersistentCounterSource (single-process only).
"""
from __future__ import annotations

from .codec import base62_to_u64, crockford32_to_u64, u64_to_base62, u64_to_crockford32
from .layout import Layout64
from .permutation import (
    Feistel64Permutation,
    IdentityPermutation,
    MultiplyOddPermutation,
    Permutation64Protocol,
)
from .source import (
    PersistentCounterSource,
    ProcessSafeCounterSource,
    _make_counter_source,
)
from .types import DecodedId


class Id64:
    """
    Clock-free 64-bit ID generator.

    Architecture
    ------------
    seq  = source.next()                    # monotonic counter (persistent)
    raw  = layout.compose(instance_id, seq) # pack bits
    id64 = permutation.forward(raw)         # obfuscate

    Decode
    ------
    raw  = permutation.inverse(id64)
    meta = layout.decompose(raw)

    ``instance_id`` must fit the layout (default ``[0, 65535]``). The
    constructor raises ``ValueError`` when it does not; the value is not
    masked. Factories take ``process_safe=True`` by default and build a
    :class:`ProcessSafeCounterSource` (sidecar ``<state_file>.lock``).
    ``process_safe=False`` keeps :class:`PersistentCounterSource`.
    Factory ``block_size`` still defaults to 4096.
    """

    def __init__(
        self,
        instance_id: int,
        source: PersistentCounterSource | ProcessSafeCounterSource,
        permutation: Permutation64Protocol,
        layout: Layout64 | None = None,
    ) -> None:
        self.source = source
        self.permutation = permutation
        self.layout = layout or Layout64()
        # Reject before the value can be masked into another shard.
        self.layout.check_instance_id(instance_id)
        self.instance_id = instance_id

    @classmethod
    def _from_counter(
        cls,
        *,
        instance_id: int,
        state_file: str,
        block_size: int,
        process_safe: bool,
        permutation: Permutation64Protocol,
    ) -> Id64:
        """
        Validate ``instance_id``, then build a generator.

        The range check runs before the counter source is constructed, so a
        bad ``instance_id`` does not create a state file or ``.lock`` sidecar.
        ``block_size`` is passed through unchanged.
        """
        layout = Layout64()
        layout.check_instance_id(instance_id)
        return cls(
            instance_id=instance_id,
            source=_make_counter_source(state_file, block_size, process_safe),
            permutation=permutation,
            layout=layout,
        )

    # ------------------------------------------------------------------
    # Factory constructors
    # ------------------------------------------------------------------

    @classmethod
    def multiplicative(
        cls,
        instance_id: int,
        state_file: str,
        block_size: int = 4096,
        a: int = 0x9E3779B185EBCA87,
        b: int = 0x6A09E667F3BCC909,
        process_safe: bool = True,
    ) -> Id64:
        """
        Create a generator backed by a multiply-odd (affine) permutation.

        ``a`` defaults to the 64-bit golden-ratio constant; ``b`` adds a
        second independent mixing constant.  Both can be overridden.

        ``process_safe`` defaults to True and selects
        :class:`ProcessSafeCounterSource`, which creates a sidecar
        ``<state_file>.lock`` file and is safe for multi-process use on
        POSIX.  ``process_safe=False`` keeps :class:`PersistentCounterSource`
        (single-process only; emits ``UserWarning``).

        ``block_size`` is forwarded as given (default 4096).  It is not
        replaced by ``ProcessSafeCounterSource``'s own default of 256.
        """
        return cls._from_counter(
            instance_id=instance_id,
            state_file=state_file,
            block_size=block_size,
            process_safe=process_safe,
            permutation=MultiplyOddPermutation(a=a, b=b),
        )

    @classmethod
    def feistel(
        cls,
        instance_id: int,
        state_file: str,
        block_size: int = 4096,
        key: int = 0xDEADBEEFCAFEBABE,
        rounds: int = 6,
        process_safe: bool = True,
    ) -> Id64:
        """
        Create a generator backed by a 64-bit Feistel-network permutation.

        ``key`` is a 64-bit seed from which round keys are derived.
        ``rounds`` defaults to 6 (good mixing / speed balance).

        ``process_safe`` defaults to True and selects
        :class:`ProcessSafeCounterSource`, which creates a sidecar
        ``<state_file>.lock`` file and is safe for multi-process use on
        POSIX.  ``process_safe=False`` keeps :class:`PersistentCounterSource`
        (single-process only; emits ``UserWarning``).

        ``block_size`` is forwarded as given (default 4096).  It is not
        replaced by ``ProcessSafeCounterSource``'s own default of 256.
        """
        return cls._from_counter(
            instance_id=instance_id,
            state_file=state_file,
            block_size=block_size,
            process_safe=process_safe,
            permutation=Feistel64Permutation(key=key, rounds=rounds),
        )

    @classmethod
    def identity(
        cls,
        instance_id: int,
        state_file: str,
        block_size: int = 4096,
        process_safe: bool = True,
    ) -> Id64:
        """
        Create a generator with no bit mixing — ``forward`` / ``inverse`` are
        identity maps on 64 bits.  Counter + :class:`Layout64` only; useful
        for tests or when obfuscation is not required.

        ``process_safe`` defaults to True and selects
        :class:`ProcessSafeCounterSource`, which creates a sidecar
        ``<state_file>.lock`` file and is safe for multi-process use on
        POSIX.  ``process_safe=False`` keeps :class:`PersistentCounterSource`
        (single-process only; emits ``UserWarning``).

        ``block_size`` is forwarded as given (default 4096).  It is not
        replaced by ``ProcessSafeCounterSource``'s own default of 256.
        """
        return cls._from_counter(
            instance_id=instance_id,
            state_file=state_file,
            block_size=block_size,
            process_safe=process_safe,
            permutation=IdentityPermutation(),
        )

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def next_u64(self) -> int:
        """Return the next unique, obfuscated 64-bit ID."""
        seq = self.source.next()
        raw = self.layout.compose(self.instance_id, seq)
        return self.permutation.forward(raw)

    def decode(self, id64: int) -> DecodedId:
        """Reverse a previously generated ID back to its metadata."""
        raw = self.permutation.inverse(id64)
        return self.layout.decompose(raw)

    def next_base62(self) -> str:
        """
        Return :meth:`next_u64` encoded as a fixed-width 11-character Base62
        string (alphabet ``0-9A-Za-z``, case-sensitive).

        .. note::
            v0.2 exposes one method per encoding (``next_base62``,
            ``next_base32``).  A future version may unify these behind an
            ``encoding=`` parameter if the number of supported codecs grows.
        """
        return u64_to_base62(self.next_u64())

    def decode_base62(self, token: str) -> DecodedId:
        """Decode a Base62 token produced by :meth:`next_base62`."""
        return self.decode(base62_to_u64(token))

    def next_base32(self) -> str:
        """
        Return :meth:`next_u64` encoded as a fixed-width 13-character
        **Crockford Base32** string (uppercase, no I/L/O/U).

        .. note::
            v0.2 exposes one method per encoding (``next_base62``,
            ``next_base32``).  A future version may unify these behind an
            ``encoding=`` parameter if the number of supported codecs grows.
        """
        return u64_to_crockford32(self.next_u64())

    def decode_base32(self, token: str) -> DecodedId:
        """Decode a Crockford Base32 token produced by :meth:`next_base32`."""
        return self.decode(crockford32_to_u64(token))
