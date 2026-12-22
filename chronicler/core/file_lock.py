"""
An OS-level lock on an open file, for one process at a time or shared by several that only
keep others from locking it alone. The OS releases it when the process dies, however it dies.
"""

import errno
import os
import sys

if sys.platform == "win32":
    import msvcrt

    # What `msvcrt.locking` fails with when another process holds the region.
    HELD_ELSEWHERE = frozenset({errno.EACCES, errno.EDEADLOCK})

    def lock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def lock_shared(fd: int) -> None:
        """Windows has no shared lock here. An open file already keeps its folder in place."""

    def unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    # What `flock` fails with when another process holds the lock. Anything else, such as
    # ENOLCK or EOPNOTSUPP, means the filesystem could not take a lock at all.
    HELD_ELSEWHERE = frozenset({errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES})

    def lock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def lock_shared(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)

    def unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)
