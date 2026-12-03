from lumitray.instance_lock import SingleInstance


def test_only_one_instance_can_hold_lock(tmp_path):
    path = tmp_path / "lumitray.lock"
    first = SingleInstance(path)
    second = SingleInstance(path)

    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()
