"""Archive builders and a temporary folder, shared by the package tests."""
import io
import os
import sys
import tarfile
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

POSIX = unittest.skipUnless(os.name == "posix", "POSIX permission bits and special files are not tracked on Windows; runs on Linux")


def tar_bytes(entries):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for e in entries:
            name, kind = e[0], e[1] if len(e) > 1 else "file"
            ti = tarfile.TarInfo(name)
            data = b""
            ti.mode = 0o644
            if kind == "file":
                data = e[2] if len(e) > 2 else b"x"
                ti.size = len(data)
                if len(e) > 3:
                    ti.mode = e[3]
            elif kind == "dir":
                ti.type = tarfile.DIRTYPE
                ti.mode = 0o755
            elif kind == "symlink":
                ti.type, ti.linkname = tarfile.SYMTYPE, e[2]
            elif kind == "hardlink":
                ti.type, ti.linkname = tarfile.LNKTYPE, e[2]
            elif kind == "chr":
                ti.type, ti.devmajor, ti.devminor = tarfile.CHRTYPE, 1, 3
            elif kind == "blk":
                ti.type, ti.devmajor, ti.devminor = tarfile.BLKTYPE, 8, 0
            elif kind == "fifo":
                ti.type = tarfile.FIFOTYPE
            tf.addfile(ti, io.BytesIO(data) if kind == "file" else None)
    return buf.getvalue()


def zip_bytes(entries, compression=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(buf, "w", compression) as z:
            for e in entries:
                zi = zipfile.ZipInfo(e[0])
                zi.compress_type = compression
                if len(e) > 2:
                    zi.create_system = 3
                    zi.external_attr = e[2] << 16
                z.writestr(zi, e[1])
    return buf.getvalue()


class Tmp(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.root = Path(self._t.name)
        self.dest = self.root / "out"

    def listing(self):
        if not self.dest.exists():
            return []
        return sorted(str(p.relative_to(self.dest)).replace(os.sep, "/") for p in self.dest.rglob("*"))

    def tree(self):
        return sorted(str(p.relative_to(self.root)).replace(os.sep, "/") for p in self.root.rglob("*"))
