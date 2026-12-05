"""Factory defaults: process-safe counter, preserved block_size, instance_id range."""
from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from permid64 import Id64
from permid64.layout import Layout64
from permid64.permutation import IdentityPermutation
from permid64.source import PersistentCounterSource, ProcessSafeCounterSource

FACTORIES = [Id64.multiplicative, Id64.feistel, Id64.identity]


@pytest.mark.parametrize("factory", FACTORIES)
def test_factory_defaults_to_process_safe_and_keeps_block_size(tmp_path, factory):
    state = tmp_path / f"{factory.__name__}.state"
    gen = factory(instance_id=1, state_file=str(state))
    assert isinstance(gen.source, ProcessSafeCounterSource)
    # Factory default is 4096, not ProcessSafeCounterSource's own default of 256.
    assert gen.source.block_size == 4096
    assert Path(str(state) + ".lock").is_file()
    meta = gen.decode(gen.next_u64())
    assert meta.instance_id == 1
    assert meta.sequence == 0


@pytest.mark.parametrize("factory", FACTORIES)
def test_factory_process_safe_false_uses_persistent_source(tmp_path, factory):
    state = tmp_path / f"{factory.__name__}-legacy.state"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        gen = factory(instance_id=1, state_file=str(state), process_safe=False)
    assert isinstance(gen.source, PersistentCounterSource)
    assert gen.source.block_size == 4096
    gen.next_u64()
    assert not Path(str(state) + ".lock").exists()


@pytest.mark.parametrize("factory", FACTORIES)
@pytest.mark.parametrize("block_size", [128, 256, 4096])
def test_factory_forwards_explicit_block_size(tmp_path, factory, block_size):
    state = tmp_path / f"{factory.__name__}-{block_size}.state"
    gen = factory(instance_id=1, state_file=str(state), block_size=block_size)
    assert isinstance(gen.source, ProcessSafeCounterSource)
    assert gen.source.block_size == block_size


@pytest.mark.parametrize("factory", FACTORIES)
@pytest.mark.parametrize("instance_id", [-1, 65536, 0x10001])
def test_factory_rejects_out_of_range_instance_id(tmp_path, factory, instance_id):
    state = tmp_path / "nested" / f"{factory.__name__}.state"
    with pytest.raises(ValueError, match="out of range"):
        factory(instance_id=instance_id, state_file=str(state))
    assert not state.exists()
    assert not Path(str(state) + ".lock").exists()
    assert not state.parent.exists()


def test_factory_accepts_max_default_instance_id(tmp_path):
    gen = Id64.identity(
        instance_id=65535,
        state_file=str(tmp_path / "max.state"),
        block_size=8,
    )
    assert gen.decode(gen.next_u64()).instance_id == 65535


def test_factory_rejects_non_int_instance_id(tmp_path):
    with pytest.raises(TypeError, match="instance_id must be an int"):
        Id64.identity(instance_id=1.5, state_file=str(tmp_path / "t.state"))  # type: ignore[arg-type]


def test_constructor_rejects_out_of_range_instance_id(tmp_path):
    src = ProcessSafeCounterSource(str(tmp_path / "s.state"), block_size=16)
    with pytest.raises(ValueError, match="out of range"):
        Id64(instance_id=65536, source=src, permutation=IdentityPermutation())


def test_constructor_custom_layout_instance_id_range(tmp_path):
    src = ProcessSafeCounterSource(str(tmp_path / "s.state"), block_size=16)
    layout = Layout64(instance_bits=8, sequence_bits=56)
    with pytest.raises(ValueError, match=r"8-bit layout \[0, 255\]"):
        Id64(256, src, IdentityPermutation(), layout)
    gen = Id64(255, src, IdentityPermutation(), layout)
    assert gen.decode(gen.next_u64()).instance_id == 255
