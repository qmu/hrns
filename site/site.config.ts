import { mcpServer } from "./mcpServer.ts";
const english = process.env.SITE_LOCALE === "en";
const label = (ja: string, en: string) => english ? en : ja;
const page = (link: string, ja: string, en: string) => ({
  text: label(ja, en), link, items: [],
});

const self = "https://hrns.qmu.co.jp";
const corporate = "https://qmu.co.jp";
const qmuSites = [
  "https://plgg.qmu.co.jp",
  "https://plggpress.qmu.co.jp",
  "https://plggstrap.qmu.co.jp",
  "https://plgg-flow.qmu.co.jp",
  "https://hrns.qmu.co.jp",
  "https://research.qmu.co.jp",
].filter((site) => site !== self);

export default {
  title: "hrns",
  copyright: "qmu co.,Inc.",
  // a plain link that leaves the site, not a partner column
  footerLink: { text: "qmu.co.jp", link: corporate },
  description: label(
    "Lua で拡張できるコーディングエージェント hrns の使い方",
    "User guide to hrns, a coding agent with an embedded Lua runtime",
  ),
  base: english ? "/en/" : "/",
  srcExclude: english ? [] : ["/en", "/en/**"],
  slugger: "github",
  mcp: mcpServer,
  nav: [],
  sidebar: [
    {
      text: label("はじめに", "Getting started"),
      items: [
        page("/guide/what-is-hrns", "hrns とは", "What is hrns?"),
        page("/guide/install", "導入", "Installation"),
        page("/guide/models", "モデルの接続", "Connecting a model"),
        page("/guide/editions", "三つの版", "Editions"),
      ],
    },
    {
      text: label("使う", "Using hrns"),
      items: [
        page("/guide/tui", "ターミナル UI", "Terminal UI"),
        page("/guide/headless", "ヘッドレス実行", "Headless runs"),
        page("/guide/tools", "組み込みツール", "Built-in tools"),
        page("/guide/subagents", "サブエージェントと並列実行", "Subagents"),
        page("/guide/security", "セキュリティ", "Security"),
      ],
    },
    {
      text: label("運用", "Operations"),
      items: [
        page("/ops/queue-daemon", "キューと常駐親", "Queue and daemon"),
        page("/ops/web", "Web UI", "Web UI"),
        page("/ops/pipelines", "工程・子の生成と配備", "Pipelines and deployment"),
        page("/ops/fan", "hrns fan", "hrns fan"),
        page("/ops/mcp", "MCP サーバー", "MCP server"),
        page("/ops/observability", "計測と OpenTelemetry", "Metrics and OpenTelemetry"),
      ],
    },
    {
      text: label("拡張", "Extensions"),
      items: [
        page("/extend/lua", "Lua 拡張", "Extending hrns with Lua"),
        page("/extend/skills", "Agent Skills", "Agent Skills"),
        page("/extend/lua-guide", "Lua API ガイド", "Lua API guide"),
        page("/extend/lua-reference", "Lua API リファレンス", "Lua API reference"),
        page("/extend/ask-when-needed", "必要なときだけ確認", "Selective confirmation"),
        page("/extend/plugins", "プラグイン管理", "Managing plugins"),
      ],
    },
    {
      text: label("リファレンス", "Reference"),
      items: [
        page("/reference/cli", "コマンドライン", "Command line"),
        page("/reference/config", "設定ファイル", "Configuration"),
        page("/reference/architecture", "内部構成", "Architecture"),
        page("/reference/benchmark", "比較とベンチマーク", "Benchmarks"),
        page("/reference/limits", "利用上の制限", "Limitations"),
      ],
    },
  ],
  languages: [
    { label: "日本語", base: "/", prompt: "表示言語を選ぶ", code: "ja" },
    { label: "English", base: "/en/", prompt: "Select language", code: "en" },
  ],
  social: [{ icon: "github", link: "https://github.com/qmu/hrns" }],
  dev: { allowedHosts: ["localhost"] },
  partners: qmuSites,
  embedders: [corporate, ...qmuSites],
  // the public origin: canonical links are absolute and the
  // build writes the sitemap and robots.txt line
  url: "https://hrns.qmu.co.jp",
  // installable, and pages once read stay readable offline
  pwa: {},
};
