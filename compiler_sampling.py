from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event


INTERVAL_MS = 1


@contextmanager
def sampling(sample):
    done = Event()

    def collect():
        while not done.is_set():
            sample()
            done.wait(INTERVAL_MS / 1000)

    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(collect)
        try:
            yield
        finally:
            done.set()
        worker.result()
