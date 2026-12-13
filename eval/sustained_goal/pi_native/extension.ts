// Pi's public tool override API; all command execution stays in native Rust.
import {createBashTool, type ExtensionAPI} from '@earendil-works/pi-coding-agent';
import {loadConfig, createNativeBashOperations} from './transport.mjs';

export default function(pi: ExtensionAPI) {
  const file = process.env.HRNS_PI_EXECUTOR_CONFIG;
  if (!file) throw new Error('registered HRNS_PI_EXECUTOR_CONFIG required');
  const config = loadConfig(file);
  const location = config.backend === 'macos_parent_fixture_v1' ? 'macOS parent fixture' : 'Linux native executor';
  const tool = createBashTool(config.workspace, {
    operations: createNativeBashOperations(config), exposeSessionEnvironment: false,
  });
  pi.registerTool({...tool, description: tool.description
    + ` Commands run in the registered ${location}, not the client host shell. Wall limit ${config.wall_seconds}s; output limit ${config.output_limit} bytes per channel. Inherited host environment is not forwarded.`});
}
