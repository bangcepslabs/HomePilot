from homepilot.collectors.base import CollectionMode, CollectionQuality
from homepilot.collectors.host import HostMetricsCollector


def test_mock_collector_identifies_mock_scope_and_quality() -> None:
    collector = HostMetricsCollector(mode=CollectionMode.MOCK)

    snapshot = collector.collect_once()

    assert snapshot.collection_mode is CollectionMode.MOCK
    assert snapshot.quality is CollectionQuality.MOCK
    assert snapshot.host_scope == "mock"


def test_container_collector_never_claims_host_scope() -> None:
    collector = HostMetricsCollector(mode=CollectionMode.CONTAINER)

    snapshot = collector.collect_once()

    assert snapshot.collection_mode is CollectionMode.CONTAINER
    assert snapshot.host_scope == "container"
    assert snapshot.host_name is None
    assert snapshot.host_name_reason is not None
    assert snapshot.boot_time is None
    if snapshot.memory_used_bytes is None:
        assert "memory" in snapshot.unsupported
    else:
        assert snapshot.memory_used_bytes >= 0
        if snapshot.memory_total_bytes is not None:
            assert snapshot.memory_used_bytes <= snapshot.memory_total_bytes
        else:
            assert "memory_total_bytes" in snapshot.unsupported
            assert snapshot.memory_percent is None
    assert snapshot.unsupported["boot_time"]


def test_network_counter_decrease_is_marked_without_fabricating_a_delta() -> None:
    collector = HostMetricsCollector(mode=CollectionMode.MOCK)
    unsupported: dict[str, str] = {}

    assert collector._network_counters(100, 200, unsupported) == (100, 200)
    sent, received = collector._network_counters(5, 10, unsupported)

    assert (sent, received) == (5, 10)
    assert "network_counters" in unsupported


def test_host_agent_mode_returns_unavailable_values_instead_of_zeros() -> None:
    collector = HostMetricsCollector(mode=CollectionMode.HOST_AGENT)

    snapshot = collector.collect_once()

    assert snapshot.quality is CollectionQuality.UNAVAILABLE
    assert snapshot.cpu_percent is None
    assert snapshot.memory_used_bytes is None
    assert snapshot.unsupported["all"]
