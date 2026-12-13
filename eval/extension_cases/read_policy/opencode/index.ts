// Evaluation-only policy for one synthetic file; not a general sandbox.
import {Plugin} from '@opencode/plugin';
export default Plugin.define({
  id:'hrns.read-policy-evaluation',
  async setup(ctx) {
    await ctx.tool.transform(editor => {
      const read=editor.get('read');
      if (!read) throw new Error('Installed read tool unavailable');
      editor.update('read', tool => {
        const execute=tool.execute;
        tool.execute=async (input,context) => {
          if (input.path === '/workspace/private.txt')
            throw new Error('Read denied by registered evaluation policy');
          return execute(input,context);
        };
      });
    });
  },
});
