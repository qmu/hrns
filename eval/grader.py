"""External black-box grader: expected answers stay outside submitted code's container."""
import json
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from executor import execute

RUNNER = """
const fn=require('/workspace/solution.cjs');
const inputs=JSON.parse(process.argv[1]);
(async()=>{
  const results=[];
  for(const args of inputs){
    const original=JSON.stringify(args);
    const value=await fn(...args);
    if(value===undefined || JSON.stringify(args)!==original) throw new Error('invalid result or mutated input');
    results.push(value);
  }
  process.stdout.write(JSON.stringify(results));
})().catch(()=>process.exit(1));
"""

IDENTITY_RUNNER = RUNNER.replace('const results=[];', 'const results=[]; const normalizedOutputs=new WeakSet();').replace('const value=await fn(...args);', '''
    const request=args[0];
    const rows=request && request.op==='normalize' && Array.isArray(request.rows)?request.rows:null;
    const records=rows?rows.slice():null;
    const value=await fn(...args);
    if(rows){
      if(!Array.isArray(value) || value===rows || normalizedOutputs.has(value)
          || new Set(value).size!==value.length || value.some(record=>records.includes(record)
              || normalizedOutputs.has(record))) throw new Error('reused normalization records');
      normalizedOutputs.add(value);
      for(const record of value) normalizedOutputs.add(record);
    }
''')


def equal(actual, expected):
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(actual) is type(expected) and actual == expected
    if type(actual) in (int, float) and type(expected) in (int, float):
        return math.isfinite(actual) and math.isfinite(expected) and actual == expected
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(equal(a, b) for a, b in zip(actual, expected))
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(equal(actual[k], v) for k, v in expected.items())
    return actual == expected


def pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError('duplicate output key')
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError('nonfinite JSON output')


def grade(task, root, image, docker="/usr/local/bin/docker"):
    profile=task.get('javascript_identity_profile')
    if profile not in (None,'normalize_records_v1'):
        raise ValueError('unsupported JavaScript identity profile')
    runner=IDENTITY_RUNNER if profile else RUNNER
    inputs = [arguments for arguments, _ in task["cases"]]
    expected = [value for _, value in task["cases"]]
    result = execute(docker, image, root,
                     ["/usr/local/bin/node", "-e", runner, json.dumps(inputs, ensure_ascii=False)],
                     uid=os.getuid() or 65532, gid=os.getgid() or 65532, memory=128,
                     wall=10, output_limit=65536, workspace_read_only=True)
    passed = False
    if (result.get("exit_code") == 0 and result["cleanup_confirmed"]
            and not result.get("truncated") and not result.get("timed_out")):
        try:
            actual = json.loads(result["stdout"], object_pairs_hook=pairs, parse_constant=reject_constant)
            passed = equal(actual, expected)
        except (ValueError, TypeError, RecursionError):
            pass
    return {"task": task["id"], "passed": passed, "case_count": len(expected),
            "cleanup_confirmed": result["cleanup_confirmed"],
            "exit_code": result.get("exit_code"), "wall_seconds": result["wall_seconds"],
            "timed_out": result.get("timed_out"), "truncated": result.get("truncated")}


def qualify(task, grade_submission):
    """Qualify the actual grading backend before inference, outside candidate state."""
    from development import materialize
    if not task.get('cases'):raise ValueError('grader qualification requires functional cases')
    with tempfile.TemporaryDirectory(prefix='hrns-grader-qualification-',dir='/tmp') as directory:
        reference=Path(directory)/'reference'
        materialize(task,reference,reference=True)
        positive=grade_submission(reference)
        if positive.get('passed') is not True or positive.get('cleanup_confirmed') is not True:
            return dict(passed=False,reference=positive,invalid=None)
        invalid=Path(directory)/'invalid'
        materialize(task,invalid)
        (invalid/'solution.cjs').write_text('module.exports = () => undefined;\n')
        negative=grade_submission(invalid)
        passed=negative.get('passed') is False and negative.get('cleanup_confirmed') is True and not negative.get('timed_out') and not negative.get('truncated')
        return dict(passed=passed,reference=positive,invalid=negative)
