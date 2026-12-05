"""
layout.py — Pack / unpack instance_id + sequence into a single 64-bit integer.

Default split: 16 bits for instance_id  (up to 65 535 shards)
               48 bits for sequence      (up to 281 trillion IDs per shard)
"""
from ._constants import MASK64
from .types import DecodedId


def _check_instance_id(instance_id: int, instance_bits: int) -> None:
    """
    Raise unless ``instance_id`` fits in ``instance_bits``.

    ``TypeError`` when the value is not an ``int`` (``bool`` is rejected).
    ``ValueError`` when it is outside ``[0, 2**instance_bits - 1]``.
    Masking is intentionally not applied: a value such as ``65536`` on a
    16-bit layout would otherwise become ``0`` and collide with another shard.

    :meth:`Id64Config.from_dict` coerces with ``int()`` first, then calls
    this same range check.
    """
    max_instance_id = (1 << instance_bits) - 1
    if isinstance(instance_id, bool) or not isinstance(instance_id, int):
        raise TypeError(
            f"instance_id must be an int in [0, {max_instance_id}], "
            f"got {type(instance_id).__name__}."
        )
    if not 0 <= instance_id <= max_instance_id:
        raise ValueError(
            f"instance_id {instance_id} is out of range for "
            f"{instance_bits}-bit layout [0, {max_instance_id}]."
        )


class Layout64:
    """
    Bit-layout for the 64-bit raw value.

    instance_id occupies the top `instance_bits` bits.
    sequence    occupies the bottom `sequence_bits` bits.
    """

    def __init__(self, instance_bits: int = 16, sequence_bits: int = 48) -> None:
        if instance_bits + sequence_bits != 64:
            raise ValueError(
                f"instance_bits ({instance_bits}) + sequence_bits ({sequence_bits}) must equal 64"
            )
        self.instance_bits = instance_bits
        self.sequence_bits = sequence_bits
        self.sequence_mask = (1 << sequence_bits) - 1
        self.instance_mask = (1 << instance_bits) - 1

    def check_instance_id(self, instance_id: int) -> None:
        """Raise ``TypeError`` or ``ValueError`` if ``instance_id`` does not fit."""
        _check_instance_id(instance_id, self.instance_bits)

    def compose(self, instance_id: int, sequence: int) -> int:
        """
        Pack instance_id and sequence into a single 64-bit integer.

        ``instance_id`` must be an int in ``[0, 2**instance_bits - 1]``.
        Out-of-range values raise ``ValueError`` and are not masked down
        into another shard.  A ``sequence`` greater than ``sequence_mask``
        raises ``OverflowError``.
        """
        self.check_instance_id(instance_id)
        if sequence > self.sequence_mask:
            raise OverflowError(
                f"sequence {sequence} exceeds {self.sequence_bits}-bit maximum "
                f"({self.sequence_mask}). The ID space for this shard is exhausted."
            )
        return (
            ((instance_id & self.instance_mask) << self.sequence_bits)
            | (sequence & self.sequence_mask)
        ) & MASK64

    def decompose(self, raw: int) -> DecodedId:
        """Unpack a raw 64-bit integer back into instance_id and sequence."""
        seq = raw & self.sequence_mask
        instance_id = (raw >> self.sequence_bits) & self.instance_mask
        return DecodedId(raw=raw, instance_id=instance_id, sequence=seq)
