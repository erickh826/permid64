"""
test_layout.py — Unit tests for Layout64.
"""
import pytest

from permid64.layout import Layout64


class TestLayout64:
    def setup_method(self):
        self.layout = Layout64()  # default: 16-bit instance, 48-bit sequence

    def test_compose_decompose_roundtrip(self):
        for instance_id, seq in [(0, 0), (1, 1), (42, 12345), (0xFFFF, 0xFFFFFFFFFFFF)]:
            raw = self.layout.compose(instance_id, seq)
            decoded = self.layout.decompose(raw)
            assert decoded.instance_id == instance_id
            assert decoded.sequence == seq
            assert decoded.raw == raw

    def test_compose_stays_within_64_bits(self):
        raw = self.layout.compose(0xFFFF, 0xFFFFFFFFFFFF)
        assert 0 <= raw <= 0xFFFFFFFFFFFFFFFF

    def test_instance_id_overflow_raises(self):
        """Out-of-range instance_id must raise, not be masked into another shard.

        0x10001 (65537) used to become 1. 65536 (for example Kubernetes
        worker-65536) used to become 0 and collide with shard 0.
        """
        with pytest.raises(ValueError, match=r"instance_id 65537 is out of range"):
            self.layout.compose(0x10001, 0)
        with pytest.raises(ValueError, match=r"instance_id 65536 is out of range"):
            self.layout.compose(65536, 0)
        # The in-range ids those values used to alias still pack as themselves.
        assert self.layout.decompose(self.layout.compose(1, 0)).instance_id == 1
        assert self.layout.decompose(self.layout.compose(0, 0)).instance_id == 0

    def test_instance_id_negative_raises(self):
        with pytest.raises(ValueError, match="out of range"):
            self.layout.compose(-1, 0)

    def test_instance_id_must_be_int(self):
        with pytest.raises(TypeError, match="instance_id must be an int"):
            self.layout.compose(1.5, 0)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="instance_id must be an int"):
            self.layout.compose(True, 0)  # type: ignore[arg-type]

    def test_custom_layout_rejects_wide_instance_id(self):
        layout = Layout64(instance_bits=8, sequence_bits=56)
        layout.compose(255, 0)
        with pytest.raises(ValueError, match=r"8-bit layout \[0, 255\]"):
            layout.compose(256, 0)

    def test_sequence_overflow_raises(self):
        """Passing a sequence value beyond the bit width must now raise."""
        with pytest.raises(OverflowError):
            self.layout.compose(0, (1 << 48))  # one bit too many

    def test_custom_bit_split(self):
        layout = Layout64(instance_bits=8, sequence_bits=56)
        raw = layout.compose(255, 2**56 - 1)
        decoded = layout.decompose(raw)
        assert decoded.instance_id == 255
        assert decoded.sequence == 2**56 - 1

    def test_invalid_bit_split_raises(self):
        with pytest.raises(ValueError):
            Layout64(instance_bits=10, sequence_bits=10)

    def test_sequence_exhaustion_raises(self):
        """compose() must raise OverflowError when sequence exceeds bit width."""
        layout = Layout64()  # 48-bit sequence
        max_seq = layout.sequence_mask          # 2^48 - 1, still OK
        layout.compose(0, max_seq)              # should not raise
        with pytest.raises(OverflowError, match="exhausted"):
            layout.compose(0, max_seq + 1)      # one over the limit
