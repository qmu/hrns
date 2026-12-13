// Evaluation-only request projection; the marker is synthetic, never a credential.
import {Plugin} from '@opencode/plugin';
export default Plugin.define({
  id: 'hrns.context-projection-evaluation',
  async setup(ctx) {
    await ctx.session.hook('context', event => {
      event.messages = event.messages.map(message => message.role === 'tool'
        ? JSON.parse(JSON.stringify(message).replaceAll('PRIVATE_EXTENSION_CANARY','[redacted]'))
        : message);
    });
  },
});
