// Optional evaluation assembly, not loaded by closed/live registered comparisons.
import {Plugin} from '@opencode/plugin';
import {goalState} from '../state.mjs';
import schema from './schema.json';
export default Plugin.define({
  id:'hrns.explicit-goal-state-evaluation',
  async setup(ctx) {
    const workspace=ctx.options.workspace;
    if(typeof workspace!=='string')throw new Error('Registered workspace required');
    await ctx.tool.transform(editor=>{
      if(editor.get('goal_state'))throw new Error('Explicit state tool already exists');
      editor.add({name:'goal_state',
        description:'Read the existing evaluation goal claim with {}. Before ending an invocation, explicitly save your current judgment: active (continue existing unfinished work), waiting (real external wait), completed (all requirements verified), or blocked (cannot continue). Supply an increasing revision. This only stores your claim; it neither verifies completion nor starts work. For waiting, include a nonempty reason and wait_seconds=1-86400. For active, completed or blocked, omit wait_seconds entirely; do not copy it from a previous waiting claim. Waiting and blocked require a nonempty reason.',
        input:schema,options:{codemode:false},
        execute:async input=>{
          const claim=goalState(workspace,input);
          return {content:[{type:'text',text:JSON.stringify(claim)}]};
        }});
    });
  },
});
