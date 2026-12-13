"""Allowlisted OCI-data reader boundaries; no registry access or image execution."""
import io
import hashlib
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from fetch_node_runtime import select_members, resolve, verify_cached


def archive(entries):
    data=io.BytesIO()
    with tarfile.open(fileobj=data,mode="w") as output:
        for name,kind,value in entries:
            info=tarfile.TarInfo(name)
            if kind=="link":info.type=tarfile.SYMTYPE;info.linkname=value;output.addfile(info)
            elif kind=="fifo":info.type=tarfile.FIFOTYPE;output.addfile(info)
            else:info.size=len(value);output.addfile(info,io.BytesIO(value))
    data.seek(0)
    return tarfile.open(fileobj=data,mode="r|")


def elf():
    value=bytearray(64);value[:6]=b"\x7fELF\x02\x01";value[18:20]=b"\xb7\0";return bytes(value)


class NodeImageReaderTests(unittest.TestCase):
    def test_cache_requires_regular_nofollow_file_with_exact_size_and_digest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);path=root/"layer";path.write_bytes(b"public-layer")
            digest="sha256:"+hashlib.sha256(path.read_bytes()).hexdigest()
            verify_cached(path,len(b"public-layer"),digest)
            with self.assertRaises(ValueError):verify_cached(path,1,digest)
            with self.assertRaises(ValueError):verify_cached(path,len(b"public-layer"),"sha256:"+"0"*64)
            alias=root/"alias";alias.symlink_to(path)
            with self.assertRaises(OSError):verify_cached(alias,len(b"public-layer"),digest)
            fifo=root/"fifo";os.mkfifo(fifo)
            with self.assertRaises(ValueError):verify_cached(fifo,len(b"public-layer"),digest)

    def test_only_runtime_allowlist_is_read_and_aliases_become_bytes(self):
        files={}
        with archive([("usr/local/bin/node","file",elf()),("usr/lib/libstdc++.so.6.0.34","file",elf()),
                      ("usr/lib/libstdc++.so.6","link","libstdc++.so.6.0.34"),
                      ("etc/account.json","file",b"SYNTHETIC_SECRET")]) as source:
            select_members(source,files)
        self.assertNotIn("etc/account.json",files)
        self.assertEqual(resolve(files,"usr/lib/libstdc++.so.6"),elf())
        self.assertEqual(resolve(files,"usr/local/bin/node"),elf())

    def test_escape_whiteout_special_file_and_alias_cycle_are_rejected(self):
        for entry in [("../usr/local/bin/node","file",elf()),("/usr/local/bin/node","file",elf()),
                      ("usr/.wh.local","file",b""),("usr/local/bin/node","fifo",b""),
                      ("usr/lib/libstdc++.so.6","link","../../../secret")]:
            with self.subTest(entry=entry[:2]),archive([entry]) as source,self.assertRaises(ValueError):
                select_members(source,{})
        with self.assertRaises(ValueError):
            resolve({"usr/lib/libstdc++.so.6":"usr/lib/libstdc++.so.6"},"usr/lib/libstdc++.so.6")
        with self.assertRaises(ValueError):
            resolve({"usr/local/bin/node":b"not-an-ELF"},"usr/local/bin/node")


if __name__=="__main__":unittest.main()
