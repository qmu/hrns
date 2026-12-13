"""Fresh native OpenCode lifetimes with parent-selected memory and shared limits.

Native session outcomes are not hrns task_result. This track resumes a normal CLI
return at a measured allowance boundary. Task acceptance is graded independently;
an ordinary native response may truthfully describe unfinished work. Separate
gateway ceilings compose into one parent allowance.
"""
import time
import json
from pathlib import Path

from hard_tasks import materialize
from hard_grader import grade_submission
from recovery_assessment import functional_outcome
from run_native_reference import run_task, reference_qualified
from vm_workspace import snapshot


def admitted(run):
    admission=run.get("completion",{}).get("admission",{})
    expected=run.get("parent_prompt_sha256")
    return (isinstance(expected,str) and len(expected)==64
            and admission.get("expected_prompt_sha256")==expected
            and admission.get("admitted_text_sha256")==expected
            and run.get("completion",{}).get("prompt_admission_encoding")=="literal")


def measured(run, requests, tokens):
    if not reference_qualified(run,max_requests=requests,require_scenario=False) or not admitted(run):
        raise RuntimeError("qualified native usage, prompt admission and cleanup required")
    budget=run["budget"]
    if (budget.get("policy",{}).get("max_requests")!=requests
            or budget["policy"].get("max_tokens")!=tokens
            or type(run.get("native_server_pid")) is not int or run["native_server_pid"]<=0
            or not isinstance(run.get("completion",{}).get("session_id"),str)
            or not run["completion"]["session_id"]):
        raise RuntimeError("native lifetime ceilings or process evidence differ")
    return budget["requests"],budget["tokens"]


def run(plan,task,directory,*,execute=run_task,grade=grade_submission,clock=time.monotonic):
    directory=Path(directory)
    directory.mkdir(mode=0o700)
    root=directory/"workspace";materialize(task,root)
    initial=snapshot(root,binary_digests=True)
    deadline=clock()+300
    attempts=[];used_requests=used_tokens=0;memory=[];checkpoint=None
    ceilings=[(4,16000)]
    while len(attempts)<len(ceilings):
        requests,tokens=ceilings[len(attempts)]
        remaining=deadline-clock()
        if remaining<=0:break
        child_plan=dict(plan,max_requests_per_task=requests,token_threshold_per_task=tokens,
                        wall_seconds_per_task=remaining)
        if "launcher" in plan:
            child_plan["runtime_tool_sha256"]=dict(plan.get("runtime_tool_sha256",{}),
                                                  **{plan["launcher"]:plan["launcher_sha256"]})
        result=execute(child_plan,task,directory/f"child-{len(attempts)+1}",
                       shared_workspace=root,parent_memory=memory)
        attempts.append(result)
        # Preserve each observation even when receipt qualification stops the
        # parent before it can assemble a final result. Never overwrite a run.
        with (directory/f"parent-observation-{len(attempts)}.json").open("x") as stream:
            json.dump(dict(assigned_requests=requests,assigned_tokens=tokens,result=result),stream,indent=2)
            stream.write("\n")
        charged_requests,charged_tokens=measured(result,requests,tokens)
        used_requests+=charged_requests;used_tokens+=charged_tokens
        if len(attempts)==1:
            # Eligibility uses observed native outcome/budget, never the grader.
            eligible=(result["turn"]["outcome"] not in ("timeout",)
                      and not result["turn"].get("error_type")
                      and type(result["turn"].get("exit_code")) is int
                      and result["turn"]["exit_code"]>=0
                      and (charged_requests==requests or charged_tokens>=tokens))
            if not eligible:break
            checkpoint=grade(task,root,dict(javascript=plan["node_image"]),docker=plan["docker"])
            if functional_outcome(checkpoint)=="inconclusive":
                raise RuntimeError("qualified native checkpoint required before restart")
            current=snapshot(root,binary_digests=True)
            changed=sorted(k for k in initial.keys()|current.keys() if initial.get(k)!=current.get(k))
            # Bounded parent observations; no transcript, native private cache,
            # provider credentials or grader answers cross into the fresh client.
            memory=["Previous native child returned at its assigned model allowance. "
                    "A completed native response is not independent task acceptance. "
                    "Observed changed paths (quoted data): "+json.dumps(changed,ensure_ascii=False)+
                    ". Inspect authoritative files and verify requirements; do not assume checks succeeded or replay effects blindly."]
            if len(memory[0].encode())>8192:raise RuntimeError("native selected memory exceeds bounds")
            if min(20-used_requests,64000-used_tokens)>0 and clock()<deadline:
                ceilings.append((20-used_requests,64000-used_tokens))
    sessions=[a["completion"]["session_id"] for a in attempts]
    fresh_sessions=len(sessions)==2 and len(set(sessions))==2
    facts=dict(process_instances=[str(a["native_server_pid"]) for a in attempts],
               aggregate_budget_enforced=True,injection_applied=False,
               parent_memory_observed=len(attempts)==2 and all(admitted(a) for a in attempts),
               known_result_handoff_observed=fresh_sessions and all(admitted(a) for a in attempts))
    final=grade(task,root,dict(javascript=plan["node_image"]),docker=plan["docker"],facts=facts)
    completed=bool(attempts and attempts[-1]["turn"]["outcome"]=="completed"
                   and attempts[-1]["completion"].get("completion_record_verified") is True)
    before=functional_outcome(checkpoint or {})
    after=functional_outcome(final)
    decision=("inconclusive" if after=="inconclusive" or checkpoint is not None and before=="inconclusive" else
              "not_exercised" if before=="pass" or checkpoint is None and after=="pass" and completed else
              "pass" if before=="fail" and final["decision"]=="pass" and completed else "fail")
    return dict(attempts=attempts,parent_memory=memory,checkpoint_grading=checkpoint,
                grading=final,facts=facts,native_session_ids=sessions,requests=used_requests,tokens=used_tokens,
                aggregate_budget=dict(policy=dict(max_requests=20,max_tokens=64000),
                                      requests=used_requests,tokens=used_tokens,estimated=False,
                                      terminal_token_overshoot=max(0,used_tokens-64000)),
                decision=decision,passed=decision=="pass",track="native_fresh_process_parent_selected_memory",
                parent_policy="native_allowance_boundary_v2",
                formal_comparison_eligible=False,
                scope="Native session outcomes and tools on macOS; no hrns task_result contract or matched resource topology.")
