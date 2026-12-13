// Evaluation-only request projection; the marker is synthetic, never a credential.
import type {ExtensionAPI} from '@earendil-works/pi-coding-agent';
export default function(pi: ExtensionAPI) {
  pi.on('context', async event => ({messages: event.messages.map(message =>
    message.role === 'toolResult'
      ? JSON.parse(JSON.stringify(message).replaceAll('PRIVATE_EXTENSION_CANARY','[redacted]'))
      : message)}));
}
