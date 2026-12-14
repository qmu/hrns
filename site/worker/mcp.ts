/**
 * The **production** Worker entry: it runs for `/mcp`
 * alone (`assets.run_worker_first` names only that path),
 * so every page is still served straight from `dist/` by
 * the asset layer.
 *
 * `/mcp` is the site's public MCP server — anonymous and
 * read-only — answered here, in the Worker itself, from
 * the rows the build wrote (`mcp-rows.json`, by
 * `plgg-cms mcp-rows`). Nothing runs anywhere else.
 */
import {
  isPaneAssetPath,
  paneAssetFetch,
  edgeMcp,
  asSkillBundle,
  type PublicRow,
} from "plgg-cms/edge";
import rows from "./mcp-rows.json";
import skillsJson from "./mcp-skills.json";
import { mcpServer } from "../mcpServer.ts";

function isRow(
  value: unknown,
): value is PublicRow {
  return (
    typeof value === "object" &&
    value !== null &&
    "collection" in value &&
    value.collection === "docs" &&
    "path" in value &&
    typeof value.path === "string" &&
    "lang" in value &&
    (value.lang === "ja" ||
      value.lang === "en") &&
    "url" in value &&
    typeof value.url === "string" &&
    "title" in value &&
    typeof value.title === "string" &&
    "description" in value &&
    typeof value.description === "string" &&
    "headings" in value &&
    Array.isArray(value.headings) &&
    "body" in value &&
    typeof value.body === "string"
  );
}

const bundled: unknown = rows;

// The Agent Skills `npm run build:mcp` bundles from
// skills/ (plgg-cms mcp-skills), served over MCP as
// skill://hrns/<name>/... A malformed bundle fails the
// Worker at load rather than serving a partial catalog.
const skillBundle = asSkillBundle(skillsJson);
if (skillBundle.isErr()) {
  throw new Error("Invalid skill bundle");
}

const mcp = edgeMcp({
  rows: Array.isArray(bundled)
    ? bundled.filter(isRow)
    : [],
  origins: ["https://hrns.qmu.co.jp"],
  name: mcpServer.name,
  title: mcpServer.title,
  skills: skillBundle.content,
});

// The joined qmu sites that may read this site's pane JSON
// to open its pages as columns (answered with CORS).
const embedders: ReadonlyArray<string> = ["https://qmu.co.jp", "https://handbook.qmu.co.jp", "https://plgg.qmu.co.jp", "https://plggpress.qmu.co.jp", "https://plggstrap.qmu.co.jp", "https://plgg-flow.qmu.co.jp", "https://hrns.qmu.co.jp", "https://workaholic.qmu.co.jp", "https://research.qmu.co.jp"];

type AssetFetcher = Readonly<{
  fetch: (request: Request) => Promise<Response>;
}>;

export default {
  fetch: (
    request: Request,
    env: Readonly<{ ASSETS: AssetFetcher }>,
  ): Promise<Response> =>
    new URL(request.url).pathname === "/mcp"
      ? mcp(request)
      : isPaneAssetPath(new URL(request.url).pathname)
        ? paneAssetFetch(embedders, env.ASSETS)(request)
        : env.ASSETS.fetch(request),
};
