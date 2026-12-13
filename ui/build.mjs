import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

import { docChromeCss, docChromeInitScript, kitCss, plggstrapTheme as kitTheme, shareCss, shareInsetVar, sidebarNav, staticThemeToggle, strip } from "plggstrap";
// Columns stand apart: plggstrap's column-gap sits between and around the shared strip's columns.
const plggstrapTheme = { ...kitTheme, metrics: { ...kitTheme.metrics, "column-gap": "24px" } };
import { some } from "plgg";
import { appearanceInitScript, appearanceStorageKey } from "plggstrap/style";
import { renderToString } from "plgg-view";

const root = fileURLToPath(new URL(".", import.meta.url));
const output = process.argv[2] ?? join(root, "index.html");
const temporary = mkdtempSync(join(root, ".build-"));
try {
  const config = join(temporary, "bundle.config.ts");
  writeFileSync(config, "export default " + JSON.stringify({
    target: "app",
    alias: { prefix: "@hrns/ui", srcRoot: "src" },
    root,
    rootDir: "src",
    outDir: relative(root, join(temporary, "bundle")),
    entries: [{ name: "main", input: "main.ts" }],
    formats: ["es"],
    fileNamePattern: "[name].js",
  }));
  execFileSync(process.execPath, [join(root, "node_modules/plgg-bundle/bin/plgg-bundle.mjs"), config], {
    cwd: root,
    stdio: "inherit",
  });
  const template = readFileSync(join(root, "src/page.html"), "utf8");
  const pageScript = template.match(/<script>(?:(?!<\/script>)[\s\S])*<\/script>\s*<!-- workspace script -->/)?.[0];
  if (!pageScript) throw new Error("Missing page script");
  const scripts = [pageScript.slice(8, pageScript.indexOf("</script>")),
    readFileSync(join(temporary, "bundle/main.js"), "utf8")];
  const script = () => `if (!await hrnsAuth.ready) { hrnsAuth.invalidate(); } else {
hrnsAuth.controls();
const bytes = Uint8Array.from(atob("${payload}"), char => char.charCodeAt(0));
const nonce = document.getElementById("hrns-bootstrap").nonce;
const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
const [page, app, css] = await new Response(stream).json();
const sheet = document.createElement("style");
sheet.textContent = css;
document.head.append(sheet);
for (const [source, type] of [[page, "text/javascript"], [app, "module"]]) {
  const script = document.createElement("script");
  script.type = type;
  script.nonce = nonce;
  script.textContent = source;
  document.body.append(script);
}
// The page shows once the scripts have set its first state, so nothing slides into place on load.
const reveal = document.createElement("script");
reveal.type = "module";
reveal.nonce = nonce;
reveal.textContent = "requestAnimationFrame(() => requestAnimationFrame(() => document.documentElement.removeAttribute('data-loading')))";
document.body.append(reveal);
}`;
  const toggle = renderToString(staticThemeToggle).replace(
    "<button ", `<button id="scheme-toggle" data-scheme-key="${appearanceStorageKey}" `,
  ).replace('aria-label="Toggle dark mode"', 'aria-label="表示を切り替える"');
  const stripStart = renderToString(strip([], [])).replace(/<\/div>$/, "");
  // The sidebar is plggstrap's, folding groups as on qmu.co.jp; the script marks the current row.
  const item = (id, label, title, hint) => ({ id, label, href: some("#"), children: [],
    ...(title ? { title } : {}), ...(hint ? { hint } : {}) });
  const nav = renderToString(sidebarNav({
    groups: [
      { label: "メニュー", items: [
        item("tab-session", "セッション"),
        item("tab-fleet", "キュー", "あとで実行する仕事や、ページを閉じても続ける仕事を常時稼働の親に渡します。"),
        item("tab-flow", "ワークフロー", "セッションが通る状態と、各状態で使える操作を決めます。", "・未保存"),
        item("tab-pipelines", "パイプライン", "複数のエージェントに、順番と受け渡しを決めて仕事を分けます。", "・未保存"),
        item("tab-browser", "ブラウザ手順", "ブラウザで行う操作を、保存して確かめられる手順として書きます。", "・未保存"),
        item("tab-computer", "画面操作の記録", "エージェントが画面を操作したときの各ステップと画面写真を見ます。"),
      ] },
    ],
    resolve: href => href, current: () => false, toggle: true, numbered: false, label: "メニュー",
  })).replace("<nav ", '<nav id="workspace-menu" ')
    // Every hrns row is "#", so no row is the current page that would open its group: it starts open.
    .replace('<details class="pm-nav-group"', '<details open class="pm-nav-group"');
  // Only the kit parts the workspace uses; the shell, nav and document rules are always kept.
  const operationStrip = "#sessions-strip:has(.session-column + .operation-column + .operation-column)";
  const operationLayout = shareCss(plggstrapTheme)({ steps: [{ min: "1280px", columns: 3 }] })
    .replaceAll(".pm-share", operationStrip);
  const sessionLayout = `@media (1280px <= width < 1760px){${operationLayout}}
@media (width < 640px){#sessions-strip{${shareInsetVar}:0px;--${plggstrapTheme.prefix}-column-gap:12px}}`;
  const kitParts = ["button", "form", "property", "switch", "checks", "alert", "themeToggle", "conversation", "actionList", "workbench", "dialog", "code", "table", "graph", "embed"];
  const styleKit = kitCss(plggstrapTheme, undefined, kitParts).replace(
    /(\.pm-btn(?:-primary|-danger)?):hover:not\(:disabled\),\1:focus-visible(\{[^}]*\})/g,
    (_, selector, rule) => `@media (hover: hover){${selector}:hover:not(:disabled)${rule}}`,
  );
  // The stylesheets travel compressed with the scripts; the page stays blank until they apply.
  const compressed = gzipSync(JSON.stringify([...scripts, styleKit + docChromeCss(plggstrapTheme) + sessionLayout]), { level: 9 });
  // The gzip OS byte describes the builder, so use the platform-neutral value.
  compressed[9] = 255;
  const payload = compressed.toString("base64");
  const page = template.replace(pageScript, () => "<!-- workspace script -->")
    .replace("<!-- appearance init -->", () => `<script>${appearanceInitScript}</script>`)
    .replace("<!-- kit style -->", () => "<style>html[data-loading] body{visibility:hidden}html[data-loading] *{transition:none!important}</style>")
    .replace("<!-- strip start -->", () => stripStart)
    .replace("<!-- sidebar nav -->", () => nav)
    .replace("<!-- scheme toggle -->", () => toggle)
    .replace("<!-- workspace script -->", () => `<script id="hrns-bootstrap" type="module">\n${script()}</script><script>addEventListener("load",()=>requestAnimationFrame(()=>{${docChromeInitScript(plggstrapTheme)}}))</script>`)
    .replace(/<script(?=[\s>])/g, '<script nonce="__HRNS_PAGE_NONCE__"');
  if (page.split('nonce="__HRNS_PAGE_NONCE__" id="hrns-bootstrap"').length !== 2) {
    throw new Error("Embedded Web UI bootstrap script is missing");
  }
  if (Buffer.byteLength(page) > 256 * 1024) throw new Error("Embedded Web UI exceeds 256 KiB");
  writeFileSync(output, page);
} finally {
  rmSync(temporary, { recursive: true, force: true });
}
