// Qualification driver for Pi's installed public API, not a product runtime.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {loadConfig, createNativeBashOperations} from './transport.mjs';
const [configPath, packagePath, commandPath] = process.argv.slice(2);
const config = loadConfig(configPath);
const {createBashTool} = await import(pathToFileURL(path.join(packagePath, 'dist/index.js')).href);
const tool = createBashTool(config.workspace, {operations: createNativeBashOperations(config), exposeSessionEnvironment: false});
const commands = JSON.parse(fs.readFileSync(commandPath, 'utf8'));
if (!Array.isArray(commands) || commands.length > 8 || commands.some(c => typeof c !== 'string' || c.length > 65536)) throw new Error('bounded fixture commands required');
const results = [];
for (const command of commands) {
  const result = await tool.execute('fixture-' + results.length, {command}, undefined, undefined, {cwd: config.workspace});
  results.push(result);
}
console.log(JSON.stringify(results));
