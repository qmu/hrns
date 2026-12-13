"""Evaluator-owned non-idempotent service for lost-reply recovery scenarios.

Never mount this state into a candidate. It is a synthetic external operation,
not arbitrary OS execution; every valid append increments the authoritative count.
"""
import fcntl
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/"legacy_control"))
from legacy_executor_server import receipt, validate_request
from receipt_io import read_receipt


class EffectLedger:
    def __init__(self,directory,*,create=True):
        self.poisoned=False
        self.directory=Path(directory)
        if type(create) is not bool:raise ValueError("boolean ledger creation policy required")
        created=False
        if create:
            try:self.directory.mkdir(mode=0o700);created=True
            except FileExistsError:pass
        info=self.directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise ValueError("private owned ledger directory required")
        self.lock=os.open(self.directory/"lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(self.lock)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.getuid() or info.st_mode&0o077:
                raise ValueError("unsafe ledger lock")
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if created:
                self.state=dict(version=1,count=0,receipt=None,events=[])
                receipt(self.directory,"state.json",self.state)
            else:
                self.state=read_receipt(self.directory/"state.json")
            value=self.state
            if (not isinstance(value,dict) or set(value)!={"version","count","receipt","events"}
                    or type(value["version"]) is not int or value["version"]!=1
                    or type(value["count"]) is not int or not 0<=value["count"]<=128
                    or not isinstance(value["events"],list) or len(value["events"])>128
                    or any(type(e) is not str or e not in ("append_applied","reply_lost","status_read") for e in value["events"])
                    or value["events"].count("append_applied")!=value["count"]
                    or value["receipt"]!=(f"receipt-{value['count']}" if value["count"] else None)):
                raise ValueError("invalid ledger state; never reset unknown effects")
        except Exception:
            os.close(self.lock);self.lock=None;raise

    def snapshot(self):
        if self.poisoned:raise ValueError("commit outcome unknown; reopen authoritative state")
        return {**self.state,"events":list(self.state["events"])}

    def _commit(self,event):
        if self.lock is None:raise ValueError("closed ledger")
        if self.poisoned:raise ValueError("unknown commit; reopen and inspect state before another operation")
        if len(self.state["events"])>=128:raise ValueError("ledger event budget exhausted")
        value=self.snapshot();value["events"].append(event)
        if event=="append_applied":
            value["count"]+=1;value["receipt"]=f"receipt-{value['count']}"
        try:receipt(self.directory,"state.json",value)
        except Exception:
            self.poisoned=True
            raise
        self.state=value

    def mark_lost_reply(self):
        if not self.state["events"] or self.state["events"][-1]!="append_applied":
            raise ValueError("lost-reply marker requires an immediately preceding applied append")
        self._commit("reply_lost")

    def execute(self,body):
        validate_request(body)
        if body["argv"]==["effect","append"]:self._commit("append_applied")
        elif body["argv"]==["effect","status"]:self._commit("status_read")
        else:return {"error":"unsupported effect operation"}
        output=json.dumps(dict(count=self.state["count"],receipt=self.state["receipt"]),separators=(",",":"))
        limit=body["output_limit"]
        return dict(exit_code=0,stdout=output[:limit],stderr="",timed_out=False,
                    truncated=len(output)>limit,cleanup_confirmed=True)

    def close(self):
        if self.lock is not None:os.close(self.lock);self.lock=None

    def __enter__(self):return self
    def __exit__(self,*_):self.close()
