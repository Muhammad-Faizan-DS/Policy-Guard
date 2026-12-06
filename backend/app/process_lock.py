"""Process lifetime lock: embedded Chroma must have one process owner."""
from contextlib import contextmanager
import sys


@contextmanager
def worker_process_lock(directory):
    directory.mkdir(parents=True,exist_ok=True)
    with (directory/'.worker-process.lock').open('a+b') as handle:
        if handle.tell()==0:
            handle.write(b'0');handle.flush()
        handle.seek(0)
        try:
            if sys.platform=='win32':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError('Another worker process owns this runtime; stop it before starting a replacement.') from None
        yield

