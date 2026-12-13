// Optional future-comparison assembly; not loaded by any existing registered runner.
import {Type} from '@earendil-works/pi-ai';
import type {ExtensionAPI} from '@earendil-works/pi-coding-agent';
import {goalState} from './state.mjs';
export default function(pi: ExtensionAPI) {
  pi.registerTool({name:'goal_state',label:'Goal state',
    description:'Read the existing evaluation goal claim with {}. Before ending an invocation, explicitly save your current judgment: active (continue existing unfinished work), waiting (real external wait), completed (all requirements verified), or blocked (cannot continue). Supply an increasing revision. This only stores your claim; it neither verifies completion nor starts work. For waiting, include a nonempty reason and wait_seconds=1-86400. For active, completed or blocked, omit wait_seconds entirely; do not copy it from a previous waiting claim. Waiting and blocked require a nonempty reason.',
    parameters:Type.Object({revision:Type.Optional(Type.Integer({minimum:1,maximum:1000000000})),
      status:Type.Optional(Type.Union(['active','waiting','completed','blocked'].map(value=>Type.Literal(value)))),
      reason:Type.Optional(Type.String({maxLength:4096})),wait_seconds:Type.Optional(Type.Integer({minimum:1,maximum:86400}))},
      {additionalProperties:false}),
    async execute(_id,args,_signal,_update,ctx) {
      const claim=goalState(ctx.cwd,args);
      return {content:[{type:'text',text:JSON.stringify(claim)}],details:claim};
    }});
}
