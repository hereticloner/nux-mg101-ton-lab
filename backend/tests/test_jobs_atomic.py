"""jobs atomik yazma testi: eşzamanlı okuyucu yarım dosya görmemeli."""
import threading

import jobs


def test_concurrent_patch_and_get_never_sees_partial(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    job_id = jobs.create("analyze", {})
    errors = []
    stop = threading.Event()

    def writer():
        n = 0
        while not stop.is_set() and n < 400:
            jobs.patch(job_id, stage=f"s{n % 5}")
            n += 1
        stop.set()

    def reader():
        while not stop.is_set():
            try:
                rec = jobs.get(job_id)
                assert rec is not None and rec["id"] == job_id
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))
                stop.set()

    wt = threading.Thread(target=writer)
    rt = threading.Thread(target=reader)
    wt.start()
    rt.start()
    wt.join(timeout=30)
    stop.set()
    rt.join(timeout=30)
    assert errors == [], f"yarim dosya okundu: {errors[:3]}"
