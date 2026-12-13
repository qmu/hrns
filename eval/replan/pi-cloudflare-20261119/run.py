"""Run the registered minibench, installing the pre-dispatch budget check only in Pi."""
import subprocess
import sys
from pathlib import Path
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1]))
import minibench

class BudgetedProcess(subprocess.Popen):
    def __init__(self, args, *positional, **kwargs):
        if isinstance(args, list) and args[:2] == ["pi", "-p"]:
            kwargs["env"] = dict(kwargs["env"], NODE_OPTIONS=f'--require="{here / "budget.cjs"}"')
        super().__init__(args, *positional, **kwargs)

if __name__ == "__main__":
    subprocess.Popen = BudgetedProcess
    minibench.main()
