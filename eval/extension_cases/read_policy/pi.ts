// Evaluation-only policy for one synthetic file; not a general sandbox.
import type {ExtensionAPI} from '@earendil-works/pi-coding-agent';
export default function(pi: ExtensionAPI) {
  pi.on('tool_call', async event => {
    if (event.toolName === 'read' && event.input.path === 'private.txt')
      return {block:true,reason:'Read denied by registered evaluation policy'};
  });
}
