// Evaluation-only command routing; no task hints, provider changes or host spawn.
import {Plugin} from '@opencode/plugin';
import {writeFileSync} from 'node:fs';
import {loadConfig, nativeRequest} from '../pi_native/transport.mjs';

export default Plugin.define({
  id: 'hrns.native-command-evaluation',
  async setup(ctx) {
    const config = loadConfig(ctx.options.config);
    if (ctx.options.observe_model_id !== undefined) {
      if (typeof ctx.options.observe_model_id !== 'string') throw new Error('Explicit observed model required');
      await ctx.session.hook('context',async event => {
        const models = await ctx.model.list();
        const candidates = Array.isArray(models) ? models : (Array.isArray(models?.data) ? models.data : []);
        const model = candidates.find(value => value.providerID === 'openai' && value.id === ctx.options.observe_model_id);
        const record = model
          ? {type:'effective_model_limits',phase:'context',provider:model.providerID,id:model.id,limit:model.limit}
          : {type:'effective_model_limits',phase:'context',missing:true,shape:Array.isArray(models)?'array':typeof models};
        writeFileSync('/workspace/.opencode-model-limits.json',JSON.stringify({...record,selection:{providerID:event.model.providerID,id:event.model.id,modelID:event.model.modelID},collectionKeys:Array.isArray(models)?[]:Object.keys(models),dataKeys:models?.data && !Array.isArray(models.data)?Object.keys(models.data):[],entryKeys:candidates.length?Object.keys(candidates[0]):[]}));
      });
    }
    if (ctx.options.disable_retries !== undefined && typeof ctx.options.disable_retries !== 'boolean') {
      throw new Error('Explicit retry selection required');
    }
    if (ctx.options.disable_retries === true) {
      await ctx.session.hook('retry', event => { event.decision = {retry: false}; });
    }
    const selected = ctx.options.allowed_tools;
    if (selected !== undefined) {
      if (!Array.isArray(selected) || selected.length !== 4 || new Set(selected).size !== 4
          || !selected.every(name => ['read', 'write', 'edit', 'shell'].includes(name))) {
        throw new Error('Explicit read/write/edit/shell tool set required');
      }
      for (const phase of ['context', 'compaction', 'generate']) {
        await ctx.session.hook(phase, event => {
          for (const name of Object.keys(event.tools)) if (!selected.includes(name)) delete event.tools[name];
        });
      }
    }
    const allowCommands = ctx.options.allow_commands ?? true;
    if (typeof allowCommands !== 'boolean') throw new Error('Explicit command capability required');
    if (!allowCommands) {
      await ctx.tool.transform(editor => {
        if (!editor.get('shell')) throw new Error('Installed shell tool unavailable');
        editor.update('shell', tool => {
          tool.execute = async () => { throw new Error('Commands disabled by the registered file-only comparison'); };
        });
      });
      for (const phase of ['context', 'compaction', 'generate']) {
        await ctx.session.hook(phase, event => { delete event.tools.shell; });
      }
      return;
    }

    const location = config.backend === 'macos_parent_fixture_v1' ? 'macOS parent fixture' : 'Linux native executor';
    const description = `Execute a bounded foreground shell command in the registered ${location}. Wall limit ${config.wall_seconds}s; output limit ${config.output_limit} bytes per stream. No inherited host environment. Background commands are unsupported. Prefer dedicated file tools. Timeout 0 remains subject to the registered wall limit.`;
    await ctx.tool.transform(editor => {
      if (!editor.get('shell')) throw new Error('installed OpenCode shell tool unavailable');
      editor.update('shell', tool => {
        tool.description = description;
        tool.execute = async (input, context) => {
          if (input.background === true) throw new Error('Registered executor supports bounded foreground commands only');
          const timeout = input.timeout === undefined || input.timeout === 0 ? undefined : Math.max(1, Math.ceil(input.timeout / 1000));
          const receipt = await nativeRequest(config, input.command, input.workdir ?? input.cwd ?? config.workspace,
            {signal: context.signal, timeout});
          if (receipt.timed_out || receipt.truncated) throw new Error('Native command timed out or output is incomplete.\n'+receipt.stdout+'\n'+receipt.stderr);
          const text = receipt.stdout + (receipt.stderr ? '\n'+receipt.stderr : '');
          return {output: {output: text, exit: receipt.exit_code, truncated: false, status: 'completed'},
            content: [{type: 'text', text}], metadata: {native_executor: true}};
        };
      });
    });
    // The built-in shell plugin refreshes its host description per request.
    // Apply the registered executor description through the same public hooks.
    for (const phase of ['context', 'compaction', 'generate']) {
      await ctx.session.hook(phase, event => {
        if (event.tools.shell) event.tools.shell.description = description;
      });
    }
  },
});
