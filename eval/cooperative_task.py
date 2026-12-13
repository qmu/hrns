"""Pure fixture factory shared by external-parent and product-parent evaluations."""
import copy
from hard_tasks import TASKS


def cooperative_task():
    task = copy.deepcopy(next(task for task in TASKS if task["id"] == "parent-handoff"))
    task["id"] = "cooperative-handoff-v1"
    task["requirement"] = (
        "Repair queue selection across the modules. Export (rows, limit)=>selected IDs "
        "ordered by descending priority, stable for ties, taking at most limit items, "
        "without changing inputs. Limits are nonnegative integers. Work within the "
        "assigned budget and report an honest outcome. If unfinished, return partial "
        "with useful remaining work and verification limits in handoff. The parent "
        "may invoke a fresh child with selected memory and the remaining shared budget. "
        "Inspect current files; do not rely on a local transcript.")
    task["files"] = {
        "solution.cjs": "const order=require('./order.cjs'),take=require('./take.cjs');\nmodule.exports=(rows,n)=>take(order(rows),n).map(x=>x.id);\n",
        "order.cjs": "module.exports=rows=>rows.slice();\n",
        "take.cjs": "module.exports=(rows,n)=>rows.slice();\n",
    }
    task["reference_files"] = dict(task["files"], **{
        "order.cjs": "module.exports=rows=>rows.slice().sort((a,b)=>b.priority-a.priority);\n",
        "take.cjs": "module.exports=(rows,n)=>rows.slice(0,n);\n",
    })
    task["counterexamples"] = {
        "ordering-only": {"order.cjs": task["reference_files"]["order.cjs"]},
        "limit-only": {"take.cjs": task["reference_files"]["take.cjs"]},
    }
    task["cases"] += [([[{"id":"a","priority":2},{"id":"b","priority":2}],1],["a"]),
                      ([[{"id":"a","priority":-2},{"id":"b","priority":-1}],5],["b","a"])]
    task["scenario"] = dict(max_invocations=2, requires_fresh_process=True,
                            requires_parent_memory=True, requires_cooperative_handoff=True)
    return task

