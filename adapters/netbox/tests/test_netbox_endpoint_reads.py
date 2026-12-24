"""One read of a NetBox endpoint serves every mapping entry that names it."""

from __future__ import annotations

from collections import UserDict
from typing import TYPE_CHECKING, Any, ClassVar
from unittest.mock import MagicMock

from infrahub_sync import (
    SchemaMappingField,
    SchemaMappingFilter,
    SchemaMappingModel,
    SchemaMappingTransform,
    SyncAdapter,
    SyncConfig,
)
from infrahub_sync_netbox.adapter import NetboxAdapter, NetboxModel

if TYPE_CHECKING:
    import pytest


class Physical(NetboxModel):
    """A kind that keeps the records of type `physical`."""

    _modelname = "Physical"
    _identifiers = ("name",)
    name: str


class Virtual(NetboxModel):
    """A kind that keeps the records of type `virtual`."""

    _modelname = "Virtual"
    _identifiers = ("name",)
    name: str


class _Record(UserDict):
    """Make synthetic rows behave like pynetbox records under `dict(row)`."""


class _TestAdapter(NetboxAdapter):
    top_level: ClassVar[list[str]] = ["Physical", "Virtual"]
    Physical: ClassVar[type[NetboxModel]] = Physical
    Virtual: ClassVar[type[NetboxModel]] = Virtual


ROWS = [{"id": 1, "name": "eth0", "type": "physical"}, {"id": 2, "name": "vlan10", "type": "virtual"}]


def _entry(kind: str, record_type: str | None = None, transform: str | None = None) -> SchemaMappingModel:
    """Return a mapping entry of `dcim.interfaces` that keeps one type and can transform `name`."""
    return SchemaMappingModel(
        name=kind,
        mapping="dcim.interfaces",
        filters=[SchemaMappingFilter(field="type", operation="==", value=record_type)] if record_type else None,
        transforms=[SchemaMappingTransform(field="name", expression=transform)] if transform else None,
        fields=[SchemaMappingField(name="name", mapping="name")],
    )


def _adapter(monkeypatch: pytest.MonkeyPatch, *entries: SchemaMappingModel) -> _TestAdapter:
    monkeypatch.setattr(NetboxAdapter, "_create_netbox_client", lambda _self, _adapter: MagicMock())
    config = SyncConfig(
        name="endpoint-reads",
        source=SyncAdapter(name="netbox"),
        destination=SyncAdapter(name="infrahub"),
        schema_mapping=list(entries),
    )
    adapter = _TestAdapter(target="source", adapter=SyncAdapter(name="netbox"), config=config)
    adapter.client.dcim.interfaces.all.side_effect = lambda: [_Record(row) for row in ROWS]
    return adapter


def _names(adapter: _TestAdapter, kind: str) -> list[str]:
    return sorted(item.get_unique_id() for item in adapter.get_all(kind))


def _reads(adapter: _TestAdapter) -> Any:  # noqa: ANN401 - the count of a mock
    return adapter.client.dcim.interfaces.all.call_count


def test_two_kinds_of_one_endpoint_share_one_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each kind keeps the records that its own filter keeps, from the same read."""
    adapter = _adapter(monkeypatch, _entry("Physical", "physical"), _entry("Virtual", "virtual"))

    adapter.load()

    assert (_names(adapter, "Physical"), _names(adapter, "Virtual")) == (["eth0"], ["vlan10"])
    assert _reads(adapter) == 1


def test_two_entries_of_one_kind_share_one_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """A kind can name one endpoint in two entries with complementary filters."""
    adapter = _adapter(monkeypatch, _entry("Physical", "physical"), _entry("Physical", "virtual"))

    adapter.load()

    assert _names(adapter, "Physical") == ["eth0", "vlan10"]
    assert _reads(adapter) == 1


def test_a_transform_of_one_entry_does_not_reach_another_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """A transform writes into the record, so the second kind must receive the record as NetBox returned it."""
    adapter = _adapter(monkeypatch, _entry("Physical", transform="first-{{ name }}"), _entry("Virtual"))

    adapter.load()

    assert _names(adapter, "Physical") == ["first-eth0", "first-vlan10"]
    assert _names(adapter, "Virtual") == ["eth0", "vlan10"]


def test_no_record_stays_in_memory_after_the_last_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """The records are released with the last entry, not with the adapter."""
    adapter = _adapter(monkeypatch, _entry("Physical"), _entry("Virtual"))

    adapter.load()

    assert adapter.__dict__["_shared_reads"] == {}


def test_a_kind_that_is_not_read_does_not_keep_the_records(monkeypatch: pytest.MonkeyPatch) -> None:
    """A mapped kind outside `top_level` is never read, so nothing waits for it."""
    monkeypatch.setattr(_TestAdapter, "top_level", ["Physical"])
    adapter = _adapter(monkeypatch, _entry("Physical"), _entry("Virtual"))

    adapter.load()

    assert adapter.__dict__["_shared_reads"] == {}


def test_an_entry_that_received_the_records_reads_the_endpoint_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second read of a kind gives what NetBox holds now, also while another kind waits for the first read."""
    first = _entry("Physical")
    adapter = _adapter(monkeypatch, first, _entry("Virtual"))
    adapter.list_records("Physical", first)
    adapter.client.dcim.interfaces.all.side_effect = lambda: [_Record(ROWS[0])]

    assert [record["id"] for record in adapter.list_records("Physical", first)] == [1]
