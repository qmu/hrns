// Bound the single Pi process's estimated inference cost before each dispatch.
const originalFetch = globalThis.fetch;
let remaining = 10;
globalThis.fetch = function (url, options) {
  const endpoint = new URL(typeof url === "string" || url instanceof URL ? url : url.url);
  if (endpoint.hostname !== "gateway.ai.cloudflare.com" || !endpoint.pathname.endsWith("/openai/responses"))
    throw new Error("Unregistered comparison endpoint");
  if (typeof options?.body !== "string") throw new Error("Unbudgeted request body");
  const body = JSON.parse(options.body);
  if (body.model !== "gpt-6.1-sol") throw new Error("Unregistered comparison model");
  const output = body.max_output_tokens ?? 128000;
  if (!Number.isSafeInteger(output) || output < 1 || output > 128000) throw new Error("Unknown output bound");
  const input = Buffer.byteLength(options.body) + 4096;
  const reserve = (input * 5 + output * 15) / 1000000;
  if (reserve > remaining) throw new Error("Comparison cost allowance exhausted");
  remaining -= reserve;
  return originalFetch.call(this, url, options);
};
