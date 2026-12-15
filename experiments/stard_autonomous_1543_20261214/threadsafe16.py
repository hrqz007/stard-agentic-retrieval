"""Serialize shared SQLite cursor access across worker threads on Python 3.12."""
from library16 import Library
from threading import RLock

class SafeLibrary(Library):
    def __init__(self):
        super().__init__()
        self._cursor_lock=RLock()
    def get(self,term,default=()):
        with self._cursor_lock:
            return super().get(term,default)

if __name__=="__main__":
    import pilot16 as old
    def offline(*args,**kwargs):
        raise RuntimeError("no live network in replay")
    old.Library=SafeLibrary
    old.api15.post=offline
    old.main("verify")
