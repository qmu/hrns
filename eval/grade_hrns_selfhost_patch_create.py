"""Independent offline grade for Full's create-new-file patch path."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def call(name, arguments):
    return {"role":"assistant","content":None,"tool_calls":[{"id":name,
        "type":"function","function":{"name":name,"arguments":json.dumps(arguments)}}]}


PATCH="@@ -0,0 +1,2 @@\n+local answer = 7\n+return answer\n"


def run_case(binary, existing):
    with tempfile.TemporaryDirectory(prefix="hrns-patch-create-grade-",dir="/tmp") as tmp:
        root=Path(tmp)/"workspace";root.mkdir()
        if existing:(root/"created.lua").write_text("return 1\n")
        fixture=Path(tmp)/"fixture.json"
        fixture.write_text(json.dumps([
            call("apply_patch",{"path":"created.lua","create":True,"patch":PATCH}),
            call("lua_syntax",{"path":"created.lua"}),
            call("plan",{"finish":"New Lua file patched and checked."}),
        ]))
        run=subprocess.run([str(binary),"--root",str(root),"--preset","full",
            "--fixture",str(fixture),"-p","Create a Lua file through bundled patch."],
            capture_output=True,text=True,timeout=30,
            env={"HOME":tmp,"PATH":"","TMPDIR":tmp})
        journal=root/".hrns/main.jsonl"
        rows=[json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        tool=[row for row in rows if row.get("type")=="tool_end" and row.get("name")=="apply_patch"]
        syntax=[row for row in rows if row.get("type")=="tool_end" and row.get("name")=="lua_syntax"]
        done=[row for row in rows if row.get("type")=="done"]
        return {"exit":run.returncode,"status":done[-1].get("status") if done else None,
            "patch_error":tool[-1].get("is_error") if tool else None,
            "syntax_error":syntax[-1].get("is_error") if syntax else None,
            "content":(root/"created.lua").read_text() if (root/"created.lua").exists() else None,
            "stderr":run.stderr[-300:] if run.returncode else None}


def grade(binary):
    fresh=run_case(binary,False)
    existing=run_case(binary,True)
    checks={"fresh_created":fresh["content"]=="local answer = 7\nreturn answer\n",
        "fresh_completed":fresh["exit"]==0 and fresh["status"]=="completed"
            and fresh["patch_error"] is False and fresh["syntax_error"] is False,
        "existing_preserved":existing["content"]=="return 1\n",
        "existing_rejected":existing["exit"]==0 and existing["patch_error"] is True}
    return {"pass":all(checks.values()),"checks":checks,
        "observed":{"fresh":fresh,"existing":existing}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary",type=Path,required=True)
    args=parser.parse_args()
    result=grade(args.binary)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result["pass"] else 1)
