"""Server disk həcmi."""

from app.services.server_storage import DiskUsage, read_disk_usage


def test_disk_usage_used_percent():
    d = DiskUsage(path="/", total_bytes=1000, used_bytes=250, free_bytes=750)
    assert d.used_percent == 25.0


def test_disk_usage_zero_total():
    d = DiskUsage(path="/", total_bytes=0, used_bytes=0, free_bytes=0)
    assert d.used_percent == 0.0


def test_read_disk_usage_returns_positive_total():
    d = read_disk_usage()
    assert d.total_bytes > 0
    assert d.used_bytes + d.free_bytes <= d.total_bytes + 4096  # fs rounding
