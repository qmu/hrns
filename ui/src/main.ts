declare const hrnsAuth: {request(path: string | URL, options?: RequestInit): Promise<Response>};
import { renderMarkdown } from "./markdown";
import { fromNullable, none, some } from "plgg";
import { attr, el, id_, managedHost, onClick, onEvent, text, type Html } from "plgg-view";
import { makeRenderer } from "plgg-view/client";
import {
  decodeTrail, encodeTrail, foldTrail, readPreference, resolveTrail, restep,
  revealColumn, revealOptions, savePreference, settledTrail, shareClass, spanTwoClass, stepFrom,
  stripGeometry, stripMetrics, stripStyle, visibleColumnStart, type Trail,
} from "plggstrap/columns";

type Run = {
  id: string;
  modified_ms: number | null;
  steps: number;
  provider_status: string | null;
  error: string | null;
  has_screenshots: boolean;
};
type Row = {
  step: number;
  provider_status?: string;
  error?: string;
  actions?: unknown[];
  screenshot_saved?: boolean;
  events_completed?: number;
};
type Detail = {
  id: string;
  steps: Row[];
  screenshots: number[];
  has_last: boolean;
};
/** One `agent` event: a team member's state in one team run. */
type AgentEvent = {
  type: "agent"; run: number; index: number; member: string; role: string; harness: string; model: string;
  effort?: string; service_tier?: string; title: string; status: string; line: string; elapsed_ms: number;
  answer?: string; verdict?: string; reason?: string; tokens_used?: number;
};
const agentCode = (agent: {run: number; index: number}): string => `a${agent.run}-${agent.index}`;
/** The newest state of every team member, in run and member order. */
function teamAgents(events: EventRecord[]): AgentEvent[] {
  const latest = new Map<string, AgentEvent>();
  for (const event of events) if (event.type === "agent") {
    const agent = event as unknown as AgentEvent;
    latest.set(agentCode(agent), agent);
  }
  return [...latest.values()].sort((a, b) => a.run - b.run || a.index - b.index);
}
const roleLabels: Record<string, string> = {plan: "計画", review: "レビュー", implement: "実装"};
const agentRoute = (agent: AgentEvent): string =>
  [agent.harness, agent.model, agent.effort, agent.service_tier].filter(Boolean).join(" ");
function agentStatus(agent: AgentEvent): string {
  const seconds = Math.round(agent.elapsed_ms / 1000);
  const state = agent.status === "running" ? "実行中" : agent.status === "completed" ? "完了" : agent.status === "timed_out" ? "時間切れ" : "失敗";
  const verdict = agent.verdict === "pass" ? " · 合格" : agent.verdict === "fail" ? " · 不合格" : agent.verdict ? " · 判定なし" : "";
  return `${state} · ${seconds}秒${verdict}`;
}

type EventRecord = {
  type: string;
  name?: string;
  call_id?: string;
  display?: string;
  arguments?: string;
  result?: string;
  mcp_app_id?: string;
  child?: string;
  task?: string;
  diff?: string;
  is_error?: boolean;
  deferred?: boolean;
  text?: string;
  system?: string;
  harness_revision?: string;
  model?: string;
  tools?: {name?: string; function?: {name?: string}}[];
  conditions?: RunConditions;
  resumed?: boolean;
  message?: { content?: string };
  requests?: number;
  tokens?: number;
  estimated_usage?: boolean;
  estimated_total_tokens?: boolean;
  cumulative_token_overflow?: boolean;
  ms?: number;
  code?: string;
  summary?: string;
  queue_followup_ids?: string[];
  status?: string;
  exit_code?: number;
  exit_signal?: number;
  run_started?: boolean;
  interrupted?: boolean;
  stop_requested?: boolean;
  stderr_tail?: string;
};
type ToolCall = { start: EventRecord; end?: EventRecord; run: RecordedRun };
type RunConditions = {
  model?: string; effort?: string | null; command_access?: string; requests?: number; tokens?: number;
  command_loopback?: boolean; root?: string; writes?: boolean; exec?: boolean; approval?: string | null; extensions?: string[];
};
type Invocation = {
  model?: string; effort?: string | null; command_access?: string; exec?: boolean; computer_use?: boolean;
  command_loopback?: boolean; root?: string; writes?: boolean; approval?: string | null; selected_extensions?: string[];
  limits?: {requests_per_turn: number; tokens_per_turn: number};
};
type WorkerStatus = Pick<EventRecord, "exit_code" | "exit_signal" | "stop_requested" | "stderr_tail" | "interrupted"> & {
  session?: string; active?: boolean;
};
type SessionState = {
  current: string; names?: string[]; times: Record<string, number>; titles: Record<string, string>;
  events: EventRecord[]; status: WorkerStatus; label: string; accessHint: string; usage: string;
};
type Usage = { requests?: number; tokens?: number; estimated?: boolean };
type Job = {
  id?: string;
  status?: string;
  error?: string;
  pipeline_reports?: string[];
  repair_suffix_report?: string;
  repair_plans?: { path?: string; sha256?: string }[];
};
type ReportRow = { report: string; step_id: string; task: string };
type ReportStep = { code: string; row: ReportRow };
type Editor = "pipelines" | "browser";
type Root = "sessions" | "queue" | "computer" | Editor | "workflow";
type Checkpoint = ReportRow & { code: string; status: string; checkpoint?: string };
type Transition = { from: string; to: string; label?: string };
type DocumentEditor = {
  list(): Promise<string[]>;
  read(path: string): Promise<Message | null>;
  create(): void;
  busy(): boolean;
  steps(): string[];
  index(): number;
  select(index: number): boolean;
  retain(): Message | null;
};

declare global {
  interface Window {
    hrnsPage: {
      openQueue(): Promise<void>;
      canQueue(): boolean;
      readOnly(): boolean;
      aboutReady(): Promise<void>;
      markedStatus(status?: string): string;
      markLabel(label: string): string;
      readJob(id: string): Promise<Job>;
      sessionState(): SessionState;
      accessLabel(level?: string, loopback?: boolean, glossOnly?: boolean): string;
      flagLabel(kind: string, value: string): string;
      appendFlags(target: HTMLElement, value: string, list?: boolean): void;
      readSessionSummary(name: string): Promise<SessionSummary>;
      saveSessionScroll(): void;
      submit(text?: string): Promise<void>;
      resolveApproval(session: string, code: string, yes: boolean): Promise<boolean>;
      usage(events: EventRecord[]): Usage;
      usageLabel(usage: Usage): string;
      tokenCount(tokens: number): string;
      estimateHint: string;
      restoreSessionScroll(): void;
      invocation(): Invocation | undefined;
      syncSession(name: string, drain: boolean): Promise<void>;
      readFleet(): Promise<{ rows?: ReportRow[]; error?: string }>;
      fleetCells(row: ReportRow): string[];
      paintQueueResult(id: string, result: Job, markdown: typeof renderMarkdown): void;
      clearQueueSelection(): void;
      editors: {
        browser: DocumentEditor;
        pipelines: DocumentEditor & {
          reports(): Promise<void>;
          checkpoints(index: number): Checkpoint[];
          selectCheckpoint(report: string): void;
        };
      };
      workflow: {
        ready(): Promise<void>;
        refreshTools(): void;
        states(): string[];
        label(name: string): string;
        transitions(): Transition[];
        select(name: string | undefined, index: number | null): void;
      };
    };
    hrns: {
      desktop(action: "auto" | "open" | "back" | "end"): boolean;
      takeAppContext(session: string): {items: AppContext[]; labels: string[]; clear(id?: string): void};
      openSession(name: string): void;
      openQueueForm(form: "new" | "build"): void;
      openFleetReport(path: string, step: string): void;
      openJob(id: string, result?: boolean): Promise<void>;
      refreshJob(): Promise<void>;
      openRepair(): void;
      openEditor(editor: Editor, path: string): void;
      newEditor(editor: Editor): void;
      refreshEditor(editor: Editor): void;
      editorStep(editor: Editor | "workflow", step?: number | string, transition?: number): void;
      editorCheckpoint(report: string): void;
      openRoot(code: Root): void;
      openNewSession(name: string): void;
      chooseSession(): void;
      openConversationView(kind: ConversationView, data: unknown): void;
      refreshDiff(): void;
      editorChanged(editor: "pipelines" | "workflow"): void;
      editorSaved(editor: Editor, path: string): void;
    };
  }
}

const viewTitles = {conditions: "条件", status: "状況", plan: "計画", diff: "変更", tools: "操作履歴", memory: "記憶", mcp: "MCP", approvals: "承認", skills: "スキル", pipeline_report: "パイプラインの報告"} as const;
type ConversationView = keyof typeof viewTitles;
function isConversationView(value: string | undefined): value is ConversationView {
  return value !== undefined && Object.hasOwn(viewTitles, value);
}
let viewData: unknown;
let suppliedView: {kind: ConversationView; session: string; data: unknown} | undefined;
type Column =
  | { kind: "workspace" }
  | { kind: "runs" }
  | { kind: "live" }
  | { kind: "run"; run: Run }
  | { kind: "step"; step: string }
  | { kind: "shot"; step: string }
  | { kind: "sessions" }
  | { kind: "session"; name: string }
  | { kind: "conversation-view"; view: ConversationView }
  | { kind: "turn"; unit: number; session?: string }
  | { kind: "agent"; code: string }
  | { kind: "child"; session: string; from?: { unit: number; session?: string } }
  | { kind: "call"; call: ToolCall; session?: string }
  | { kind: "call-result"; call: ToolCall; session?: string }
  | { kind: "queue" }
  | { kind: "queue-form"; form: "new" | "build" }
  | { kind: "fleet-report"; row: ReportRow }
  | { kind: "job"; id: string }
  | { kind: "job-result" }
  | { kind: "report"; step: ReportStep }
  | { kind: "repair"; path: string; sha256?: string }
  | { kind: "library"; editor: Editor }
  | { kind: "document"; editor: Editor; code: string }
  | { kind: "editor-step"; editor: Editor; index: number; label: string }
  | { kind: "checkpoint"; row: Checkpoint }
  | { kind: "workflow" }
  | { kind: "state"; name: string }
  | { kind: "transition"; index: number };

type Message = () => void;

function element(id: string): HTMLElement {
  const node = document.getElementById(id);
  if (!node) throw new Error("Missing Web UI element: " + id);
  return node;
}

const workspace = element("workspace");
const strips = {
  computer: element("view-computer"),
  sessions: element("view-sessions"),
  queue: element("view-fleet"),
  pipelines: element("view-pipelines"),
  browser: element("view-browser"),
  workflow: element("view-flow"),
};
const menu = {
  computer: element("tab-computer"),
  sessions: element("tab-session"),
  queue: element("tab-fleet"),
  pipelines: element("tab-pipelines"),
  browser: element("tab-browser"),
  workflow: element("tab-flow"),
};
const formatNumber = new Intl.NumberFormat("ja-JP");
const preference = "hrns:menu-rail";
let compact = readPreference(preference);
const sidebar = element("sidebar");
// plggmatic's chrome replaces the bar's menu control with its own sidebar toggle, as on qmu.co.jp.
const menuOpen = () => document.querySelector<HTMLElement>("#menu-open, .pm-sidebar-toggle");
const drawer = document.querySelector<HTMLInputElement>("#pm-shell-menu");
const narrow = matchMedia("(width < 1024px)");
const schemeToggle = element("scheme-toggle");
const geometry = stripGeometry(stripMetrics);
const page = window.hrnsPage;
let runs: Run[] | undefined;
let detail: Detail | undefined;
let trail: Trail = [];
let liveSession: string | undefined;
let liveBack = false, composing = false;
element("prompt").addEventListener("compositionstart", () => { composing = true; });
element("prompt").addEventListener("compositionend", () => {
  composing = false;
  if (liveSession && liveBack) reveal(strips.sessions);
  document.dispatchEvent(new Event("hrns-sessions-updated"));
});
let pending = false;
let message = "";
let brokenImage = "";
let screenshotUrl = "";
let screenshotPath = "";
let screenshotRequest: AbortController | undefined;
function clearScreenshot(): void {
  screenshotRequest?.abort();
  screenshotRequest = undefined;
  if (screenshotUrl) URL.revokeObjectURL(screenshotUrl);
  screenshotUrl = screenshotPath = "";
}
let revision = 0;
let sessionEnded = false;
let keepConversationLeading = false;
addEventListener("hrns-auth-ended", () => {
  sessionEnded = true;
  revision++;
  resize.disconnect();
  menuObserver.disconnect();
  clearInterval(childPollTimer);
  clearScreenshot();
});
let job: Job | undefined;
let jobError = "";
let reports: ReportRow[] = [];
let reportError = "";
let calls: ToolCall[] = [];
// The operations that led to each hrns message, in transcript order (call numbers, 1-based).
let messageUnits: number[][] = [];
let sessionNames: string[] = [];
const draftSessions = new Set<string>();

type Library = {
  listed: string[];
  active?: string;
  last?: Trail;
  local: Map<string, string>;
  drafts: Map<string, Message>;
};
const libraries: Record<Editor, Library> = {
  pipelines: { listed: [], local: new Map(), drafts: new Map() },
  browser: { listed: [], local: new Map(), drafts: new Map() },
};
// plggmatic draws the menu. Each row is named by its words alone (not its "未読込" or "未保存" notes),
// and the "unsaved" hints get the names the script toggles.
for (const row of document.querySelectorAll<HTMLElement>("#workspace-menu .pm-nav-link")) {
  const words = row.querySelector(".pm-nav-label")?.textContent;
  if (words) row.setAttribute("aria-label", words);
}
for (const [row, marker] of [["tab-flow", "flow-row-dirty"], ["tab-pipelines", "pipeline-menu-dirty"],
  ["tab-browser", "browser-menu-dirty"]] as const) {
  const hint = element(row).querySelector<HTMLElement>(".pm-hint");
  if (hint) { hint.id = marker; hint.hidden = true; }
}
function syncEditorDirty(): boolean {
  if (sessionEnded) return false;
  let unsaved = false;
  for (const [root, editor, marker] of [
    ["workflow", "flow", "flow-row-dirty"],
    ["pipelines", "pipeline", "pipeline-menu-dirty"],
    ["browser", "browser", "browser-menu-dirty"],
  ] as const) {
    const dirty = !element(editor + "-dirty").hidden ||
      (root !== "workflow" && libraries[root].drafts.size > 0);
    element(marker).hidden = !dirty;
    if (dirty) menu[root].setAttribute("aria-describedby", marker);
    else menu[root].removeAttribute("aria-describedby");
    const save = element(editor + "-save") as HTMLButtonElement;
    for (const button of document.querySelectorAll<HTMLButtonElement>(`.editor-detail-save[data-editor="${editor}"]`)) {
      button.disabled = save.disabled;
      button.classList.toggle("pm-btn-primary", !element(editor + "-dirty").hidden);
    }
    for (const mark of document.querySelectorAll<HTMLElement>(`.editor-detail-dirty[data-editor="${editor}"]`))
      mark.hidden = element(editor + "-dirty").hidden;
    unsaved ||= dirty;
  }
  const activeRoot = root(trail[0]);
  const strip = activeRoot && strips[activeRoot];
  const path = element("mobile-column").dataset.path;
  const column = strip && [...strip.querySelectorAll<HTMLElement>(".pm-strip-column")].find(item => item.dataset.pmColumn === path);
  if (strip && column && matchMedia("(width < 640px)").matches) syncMobileHead(strip, column);
  return unsaved;
}
document.addEventListener("hrns-editor-dirty", syncEditorDirty);
window.addEventListener("beforeunload", event => {
  if (syncEditorDirty()) {
    event.preventDefault();
    event.returnValue = true;
  }
});
let workflowTrail: Trail = ["workflow"];
let transient = 0;
let checkpointView = "";

function validDocument(editor: Editor, code: string): boolean {
  const library = libraries[editor];
  return library.listed.includes(code) || library.local.has(code);
}

function ordinal(code: string, prefix: string): number {
  if (!code.startsWith(prefix) || !/^[1-9][0-9]*$/.test(code.slice(prefix.length))) return -1;
  return Number(code.slice(prefix.length)) - 1;
}

function root(code: string | undefined): Root | undefined {
  if (code === "sessions" || code === "queue" || code === "computer" ||
      code === "pipelines" || code === "browser" || code === "workflow") return code;
}

// The sidebar marks the open trail. plggmatic's chrome marks sidebar links by their address, and every
// hrns link is "#", so it would clear the mark: the mark is put back whenever something changes it.
let homeMarked = false;
let sessionHead = "";
function markMenu(): void {
  for (const code of Object.keys(menu)) {
    const item = root(code);
    if (!item) continue;
    const active = !strips[item].hidden && !(item === "sessions" && homeMarked);
    if (active !== (menu[item].getAttribute("aria-current") === "page")) {
      if (active) menu[item].setAttribute("aria-current", "page");
      else menu[item].removeAttribute("aria-current");
    }
  }
}
const menuObserver = new MutationObserver(markMenu);
menuObserver.observe(element("workspace-menu"), {subtree: true, attributeFilter: ["aria-current"]});

function sizeStrip(strip: HTMLElement): void {
  strip.setAttribute("style", stripStyle(geometry(strip.clientWidth, 0, "closed")));
}

function layout(): void {
  if (sessionEnded) return;
  workspace.toggleAttribute("data-pm-shell-min", compact);
  // plggmatic's chrome reads the shut sidebar from the document element.
  document.documentElement.toggleAttribute("data-pm-shell-min", compact);
  for (const strip of Object.values(strips)) {
    if (strip.hidden) continue;
    sizeStrip(strip);
    reveal(strip, "auto");
  }
  element("menu-toggle").setAttribute("aria-expanded", String(!compact));
  element("menu-toggle").setAttribute("aria-label", compact ? "メニューを広げる" : "メニューを折りたたむ");
}

// Only the reader's own choice is remembered: plggmatic's chrome also shuts the sidebar when a third
// column opens (an untrusted click), and that is for this view only.
function toggleSidebar(remember: boolean): void {
  compact = !compact;
  if (remember) savePreference(preference, compact);
  layout();
}
element("menu-toggle").onclick = event => toggleSidebar(event.isTrusted);

function setDrawer(open: boolean): void {
  const wasOpen = workspace.hasAttribute("data-pm-shell-open");
  workspace.toggleAttribute("data-pm-shell-open", open);
  if (drawer && drawer.checked !== open) {
    drawer.checked = open;
    drawer.dispatchEvent(new Event("change"));
  }
  const button = document.getElementById("menu-open");
  button?.setAttribute("aria-expanded", String(open));
  button?.setAttribute("aria-label", open ? "メニューを閉じる" : "メニューを開く");
  sidebar.inert = narrow.matches && !open;
  if (open) {
    sidebar.querySelector<HTMLElement>('.pm-nav-link[aria-current="page"]')?.focus();
  } else if (wasOpen && narrow.matches) {
    menuOpen()?.focus();
  }
}

// The header's hamburger: on a wide screen it opens and shuts the sidebar; on a phone, the drawer.
const initialMenuOpen = document.getElementById("menu-open");
if (initialMenuOpen) initialMenuOpen.onclick = () => {
  if (!narrow.matches) { toggleSidebar(true); return; }
  setDrawer(!workspace.hasAttribute("data-pm-shell-open"));
};
drawer?.addEventListener("change", () => setDrawer(narrow.matches && drawer.checked));
element("menu-backdrop").onclick = () => setDrawer(false);
narrow.addEventListener("change", () => setDrawer(false));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && workspace.hasAttribute("data-pm-shell-open")) {
    event.preventDefault();
    setDrawer(false);
  }
});
setDrawer(false);

// How long ago a session last changed: minutes, then hours, then days.
function ago(when: number): string {
  const minutes = Math.max(0, Math.floor((Date.now() - when) / 60000));
  if (minutes < 1) return "たった今";
  if (minutes < 60) return minutes + "分前";
  if (minutes < 24 * 60) return Math.floor(minutes / 60) + "時間前";
  return Math.floor(minutes / (24 * 60)) + "日前";
}

function updateSchemeControl(): void {
  const next = document.documentElement.classList.contains("dark") ? "明るい表示" : "暗い表示";
  element("scheme-label").textContent = next;
  schemeToggle.setAttribute("aria-label", next + "に切り替える");
  schemeToggle.title = next + "に切り替える";
}

schemeToggle.onclick = () => {
  const dark = document.documentElement.classList.toggle("dark");
  try { localStorage.setItem(schemeToggle.dataset.schemeKey!, dark ? "dark" : "light"); } catch {}
  updateSchemeControl();
};
updateSchemeControl();

const resize = new ResizeObserver(layout);
resize.observe(workspace);
for (const strip of Object.values(strips)) resize.observe(strip);

type RecordedRun = {
  tools?: EventRecord["tools"];
  events: EventRecord[];
  start?: EventRecord;
  system?: string;
  done?: EventRecord;
  exit?: EventRecord;
  queued?: EventRecord;
  finalAssistant?: EventRecord;
};
let recordedRuns: RecordedRun[] = [];
let callCodes = new Map<EventRecord, number>();
let shownEvents: EventRecord[] | undefined;
let shownLength = -1;
let shownState = "";
const approvalReceipts = new Set<string>();

function readSessionState(): void {
  const state = page.sessionState();
  const activeName = state.status.active ? state.status.session : undefined;
  sessionNames = [...new Set([...(state.names ?? []), ...draftSessions, state.current, activeName])].filter(
    (name): name is string => !!name && /^[A-Za-z0-9_-]{1,48}$/.test(name),
  );
  ({ calls, callCodes, runs: recordedRuns, units: messageUnits } = buildModel(state.events));
}

// What a conversation's events say happened: its runs, its calls, and the calls behind each message.
type Model = { calls: ToolCall[]; callCodes: Map<EventRecord, number>; runs: RecordedRun[]; units: number[][] };
function buildModel(events: EventRecord[]): Model {
  const calls: ToolCall[] = [];
  const callCodes = new Map<EventRecord, number>();
  const recordedRuns: RecordedRun[] = [];
  const messageUnits: number[][] = [];
  let current: RecordedRun = { events: [] };
  let waiting = new Map<string, ToolCall[]>();
  let system: string | undefined;
  let tools: EventRecord["tools"];
  for (const event of events) {
    if (event.type === "run_start") {
      if (current.events.length) recordedRuns.push(current);
      system = event.system ?? system;
      tools = event.tools ?? tools;
      current = { events: [], start: event, system, tools };
      waiting = new Map();
    }
    if (event.type === "tui_worker_exit" && event.run_started === false && current.events.length) {
      recordedRuns.push(current);
      current = { events: [] };
    }
    current.events.push(event);
    if (event.type === "done") current.done = event;
    if (event.type === "queue_yield") current.queued = event;
    if (event.type === "tui_worker_exit") current.exit = event;
    if (event.type === "assistant") current.finalAssistant = event;
    if ((event.type !== "tool_start" && event.type !== "tool_end") || typeof event.name !== "string") continue;
    const key = event.call_id ?? event.name;
    const starts = waiting.get(key) ?? [];
    if (event.type === "tool_start") {
      const call = { start: event, run: current };
      calls.push(call);
      callCodes.set(event, calls.length);
      starts.push(call);
      waiting.set(key, starts);
    } else {
      current.finalAssistant = undefined;
      const call = starts.shift();
      if (call) call.end = event;
      else {
        calls.push({ start: event, end: event, run: current });
        callCodes.set(event, calls.length);
      }
    }
  }
  if (current.events.length) recordedRuns.push(current);
  // Group the calls by the hrns message they led to, as the transcript shows them. Addresses name
  // these groups, so they are known as soon as the events are, before anything is drawn.
  for (const run of recordedRuns) {
    let pending: number[] = [];
    const close = () => { if (pending.length) messageUnits.push(pending); pending = []; };
    for (const event of run.events) {
      const code = callCodes.get(event);
      if (code) pending.push(code);
      else if (narrates(run, event)) close();
    }
    close();
  }
  return { calls, callCodes, runs: recordedRuns, units: messageUnits };
}

// A child agent's conversation, read beside its parent's. The same code draws both: while a child is
// drawn or resolved, its model stands in for the page's own.
type Child = { events: EventRecord[]; next: number; model: Model; reading?: Promise<void> };
const children = new Map<string, Child>();
function withModel<T>(session: string | undefined, work: () => T): T {
  const child = session ? children.get(session) : undefined;
  if (!child) return work();
  const own = { calls, callCodes, recordedRuns, messageUnits };
  ({ calls, callCodes, runs: recordedRuns, units: messageUnits } = child.model);
  try { return work(); }
  finally { ({ calls, callCodes, recordedRuns, messageUnits } = own); }
}
function readChild(name: string): Promise<void> {
  const child = children.get(name) ?? { events: [], next: 0, model: buildModel([]) };
  children.set(name, child);
  child.reading ??= (async () => {
    const url = new URL("/api/events?session=" + encodeURIComponent(name) + "&from=" + child.next, location.href);
    const result = await hrnsAuth.request(url).then(response => response.json()).catch(() => null) as
      {events?: (EventRecord | {event: EventRecord})[]; next?: number} | null;
    if (result?.events?.length && typeof result.next === "number" && result.next > child.next) {
      child.events.push(...result.events.map(row => "event" in row ? row.event : row));
      child.next = result.next;
      child.model = buildModel(child.events);
      if (trail.includes(childCode(name)) || resolve(trail).some(({column}) => column.kind === "child" && column.session === name)) paint();
    }
  })().finally(() => { child.reading = undefined; });
  return child.reading;
}
const childCode = (name: string) => "c" + name;
// The child a call started, if it started one: named by the result, or by the start notice while it runs.
function childOf(call: ToolCall): string | undefined {
  if (call.start.name !== "subagent") return;
  try {
    const session = (JSON.parse(call.end?.result ?? "null") as {session?: unknown} | null)?.session;
    if (typeof session === "string") return session;
  } catch { /* not a record */ }
  const events = call.run.events;
  const from = events.indexOf(call.start);
  for (const event of events.slice(from + 1)) {
    if (event.type === "subagent_start" && typeof event.child === "string") return event.child;
    if (event.type === "tool_start") break;
  }
}
// The child started by call `code` of a message, when that call started one.
function siblingChild(from: { unit: number; session?: string }, code: string): string | undefined {
  if (!/^c[1-9][0-9]*$/.test(code)) return;
  return withModel(from.session, () => {
    const number = Number(code.slice(1));
    return messageUnits[from.unit - 1]?.includes(number) ? childOf(calls[number - 1]) : undefined;
  });
}
// The children open side by side right of a message's operations, as trail segments.
function openChildren(unit: number, session: string | undefined, depth: number): string[] {
  const open: string[] = [];
  for (const code of trail.slice(depth)) {
    if (!/^c[1-9][0-9]*$/.test(code) || !siblingChild({ unit, session }, code)) break;
    open.push(code);
  }
  return open;
}
// Follow the children that are open, for as long as they are open.
const childPollTimer = window.setInterval(() => {
  if (sessionEnded || document.hidden) return;
  for (const {column} of resolve(trail)) if (column.kind === "child") void readChild(column.session);
}, 1000);

// A message hrns wrote before its final answer.
function narrates(run: RecordedRun, event: EventRecord): boolean {
  if (event.type !== "assistant") return false;
  const value = event.message?.content;
  const isFinal = event === run.finalAssistant && (run.done?.text === value || !!run.exit || run.done?.status === "failed");
  return typeof value === "string" && !!value.trim() && !isFinal;
}

function unknownCall(call: ToolCall): string {
  return typeof call.end?.result === "string"
    ? "結果を確認できていません。操作の記録を確認してください。"
    : "結果が記録されていません。実行の記録を確認してください。";
}
const isActiveSession = (state: SessionState) => state.status.active && state.status.session === state.current;
const isRunActive = (run: RecordedRun, state: SessionState) =>
  isActiveSession(state) && run === recordedRuns.at(-1) && !run.done && !run.exit;
const firstLine = (content: string) => content.split(/\r?\n/, 1)[0].slice(0, 180);

function execFacts(call: ToolCall): [string, string][] {
  const match = call.start.name === "exec" &&
    /^exit_code=(-?\d+|nil) timed_out=(true|false) truncated=(true|false)/.exec(call.end?.result ?? "");
  return match ? [
    ["終了コード", match[1] === "nil" ? "不明 · 実行の記録を確認してください。" : match[1]],
    ["時間切れ", match[2] === "true" ? "あり" : "なし"],
    ["切り詰め", match[3] === "true" ? "あり" : "なし"],
  ] : [];
}

function callState(call: ToolCall, state: SessionState): string {
  if (!call.end) return isRunActive(call.run, state) ? "実行中" : "不明";
  if (call.end.deferred || /^exit_code=[^\n]* outcome_unknown=true/.test(call.end.result ?? "")) return "不明";
  if (!call.end.is_error && typeof call.end.result !== "string" && call.end.is_error !== false) return "不明";
  const exec = execFacts(call);
  if (call.end.is_error || errorMessage(call.end.result ?? "") !== undefined || exec.length && (exec[0][1] !== "0" || exec[1][1] === "あり")) return "失敗";
  return "完了";
}

function errorMessage(result: string): string | undefined {
  try {
    const value = JSON.parse(result)?.error;
    if (typeof value === "string") return value;
  } catch { /* Plain-text operation result. */ }
}

function argumentData(call: ToolCall): Record<string, unknown> | null {
  const args = call.end?.arguments ?? call.start.arguments;
  if (!args) return null;
  try {
    const value: unknown = JSON.parse(args);
    return value !== null && typeof value === "object" && !Array.isArray(value)
      ? value as Record<string, unknown> : null;
  } catch { return null; }
}

function argumentSummary(call: ToolCall): string {
  const name = call.start.name;
  if (name === "mcp_call" || name === "mcp_search")
    return firstLine(call.start.display ?? call.end?.display ?? "");
  const args = argumentData(call);
  if (name === "exec" && Array.isArray(args?.argv)) return firstLine(JSON.stringify(args.argv));
  const preferred = name === "exec" ? args?.command :
    ["read", "write", "edit"].includes(name ?? "") ? args?.path : undefined;
  const value = preferred ?? call.start.display ?? Object.values(args ?? {}).find(v => typeof v === "string");
  if (typeof value !== "string") return "";
  // A path inside the working root reads as the file it names; the full path is in the detail.
  const root = (page.invocation() as {root?: unknown} | undefined)?.root;
  const inRoot = typeof preferred === "string" && name !== "exec" && typeof root === "string" && root &&
    value.startsWith(root.replace(/\/$/, "") + "/");
  return firstLine(inRoot ? value.slice(root.replace(/\/$/, "").length + 1) : value);
}

function resultSummary(call: ToolCall, status: string): string {
  if (status === "実行中") return "";
  if (status === "不明") return unknownCall(call);
  const result = call.end?.result ?? "";
  if (call.start.name === "mcp_search") {
    const counts = /^<mcp-search-results total="(\d+)" returned="(\d+)"/.exec(result);
    if (counts) return counts[2] + "/" + counts[1] + " 件";
  }
  const exec = execFacts(call);
  const code = exec[0]?.[1];
  if (status === "失敗") {
    const error = errorMessage(result);
    if (error !== undefined) return firstLine(error.replace(/^runtime error: /, ""));
  }
  return code ? "終了コード " + code + (exec[1][1] === "あり" ? " · 時間切れ" : "") : firstLine(result);
}

function node<K extends keyof HTMLElementTagNameMap>(tag: K, content?: string, className?: string): HTMLElementTagNameMap[K] {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = content;
  if (className) item.className = className;
  return item;
}

// A count beside its icon. The words are in the tooltip and in the name read aloud.
const statIcons = {
  tools: '<path d="M10 2.2a3.4 3.4 0 0 0-3 4.7L2.3 11.6a1.5 1.5 0 0 0 2.1 2.1L9.1 9a3.4 3.4 0 0 0 4.5-4.2L11.5 6.9 9.4 6.6 9.1 4.5 11.2 2.4A3.4 3.4 0 0 0 10 2.2z"/>',
  requests: '<path d="M5 13V3M2.5 5.5 5 3l2.5 2.5M11 3v10M8.5 10.5 11 13l2.5-2.5"/>',
};
function stat(icon: keyof typeof statIcons, count: string, label: string, className = ""): HTMLElement {
  const item = node("span", undefined, ("run-stat " + className).trim());
  item.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">${statIcons[icon]}</svg>`;
  item.title = label;
  item.setAttribute("role", "img");
  item.setAttribute("aria-label", label);
  item.append(count);
  return item;
}

function domProps(facts: [string, string][]): HTMLElement {
  const list = node("dl", undefined, "pm-props");
  for (const [label, value] of facts) {
    const row = node("div", undefined, "pm-prop");
    row.append(node("dt", label, "pm-prop-label"), node("dd", value, "pm-prop-control"));
    list.append(row);
  }
  return list;
}

function markCalls(): void {
  for (const box of element("log").querySelectorAll<HTMLElement>("[data-unit]")) {
    const selected = trail[0] === "sessions" && box.dataset.unit === trail[2];
    if (selected) box.setAttribute("aria-current", "true");
    else box.removeAttribute("aria-current");
    const head = box.querySelector<HTMLButtonElement>("button.turn-head");
    if (head) {
      head.setAttribute("aria-expanded", String(selected));
      head.title = selected ? "操作の一覧を閉じる" : "この返事までの操作を開く";
      const label = head.getAttribute("aria-label");
      if (label) head.setAttribute("aria-label", label.replace(/を(開く|閉じる)$/, selected ? "を閉じる" : "を開く"));
    }
  }
}

function operationsNote(codes: number[]): string {
  const state = page.sessionState();
  const states = codes.map(code => callState(calls[code - 1], state));
  const failures = states.filter(status => status === "失敗").length;
  const running = states.filter(status => status === "実行中").length;
  return `ツール利用 ${formatNumber.format(codes.length)} 回` + (running ? ` · 実行中 ${formatNumber.format(running)} 回` : "") +
    (failures ? `（失敗 ${formatNumber.format(failures)} 回）` : "");
}

// Keep the pressed thing where the pointer is while columns open beside it and the text reflows.
function holdInPlace(selector: string): void {
  const log = element("log");
  const first = log.querySelector<HTMLElement>(selector);
  if (!first) return;
  const top = first.getBoundingClientRect().top;
  const started = performance.now();
  let still = 0;
  const step = () => {
    const now = log.querySelector<HTMLElement>(selector);
    const drift = now ? now.getBoundingClientRect().top - top : 0;
    if (drift) log.scrollTop += drift;
    still = drift ? 0 : still + 1;
    // Stop once the layout has settled, so that the hold never fights a later scroll.
    const elapsed = performance.now() - started;
    if (elapsed < 400 && !(elapsed > 120 && still >= 3)) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// One hrns message: a header that says who wrote it and what it took, and that is the one button
// opening the operations behind it; below, the text, which is for reading and selecting.
function messageBox(content: HTMLElement | undefined, pending: number[], depth = 2): HTMLElement | undefined {
  if (!content && !pending.length) return;
  const box = node("div", undefined, "hrns-turn pm-reply");
  const index = pending.length ? messageUnits.findIndex(codes => codes[0] === pending[0]) : -1;
  pending.length = 0;
  const head = node(index >= 0 ? "button" : "div", undefined, "turn-head pm-reply-head");
  head.append(node("span", "hrns", "turn-who pm-reply-who"));
  // The label and cost the text block carried move into the header.
  const label = content?.querySelector(":scope > small");
  const cost = label?.querySelector(".turn-cost");
  if (cost) head.append(cost);
  label?.remove();
  if (index >= 0) {
    const unit = "m" + (index + 1);
    box.dataset.unit = unit;
    const button = head as HTMLButtonElement;
    button.type = "button";
    button.classList.add("turn-operations");
    const note = operationsNote(messageUnits[index]);
    button.append(stat("tools", note.replace(/^ツール利用 ([\d,]+) 回/, "$1"), note, "turn-operations-count turn-ops pm-reply-ops"));
    const open = trail[depth] === unit;
    button.setAttribute("aria-expanded", String(open));
    button.title = open ? "操作の一覧を閉じる" : "この返事までの操作を開く";
    // Read aloud as separate parts, not one run of words.
    const costText = head.querySelector(".turn-cost")?.textContent?.trim();
    button.setAttribute("aria-label", ["hrns の返事", costText, operationsNote(messageUnits[index]) + "を" + (open ? "閉じる" : "開く")]
      .filter(Boolean).join("。"));
    if (depth !== 2 && open) box.setAttribute("aria-current", "true");
    // Pressing a selected message closes what it opened: the state is always one press from the other.
    button.onclick = () => {
      if (depth === 2) holdInPlace(`[data-unit="${unit}"]`);
      if (trail[depth] === unit) void navigate(trail.slice(0, depth), "push");
      else openStep(depth, unit);
    };
    // The whole message is the target, not only its header. Its own controls and links keep their
    // job, and a press that ends a text selection does not open anything.
    box.addEventListener("click", event => {
      const target = event.target as Element;
      if (target.closest("button, a, summary, input, textarea, select, iframe")) return;
      if (String(window.getSelection() ?? "").length) return;
      // Pressing the message only ever opens; an open one stays open. Closing is the foot's own control.
      if (trail[depth] !== unit) button.click();
    });
  }
  // No header above the text: the way to the operations sits below it, at the message's foot.
  if (content) box.append(content);
  if (head.childNodes.length > 1 || index >= 0) box.append(head);
  return box;
}

// A child's conversation, drawn with the same parts as the page's own: what it was asked, what it wrote,
// and behind each message the operations that led to it.
function fillChild(host: HTMLElement): void {
  const name = host.dataset.child!;
  const depth = Number(host.dataset.depth);
  const child = children.get(name);
  if (!child) return;
  const scroll = host.parentElement?.scrollTop ?? 0;
  const content = document.createDocumentFragment();
  withModel(name, () => {
    for (const run of recordedRuns) {
      const block = node("section", undefined, "recorded-run pm-exchange");
      const pending: number[] = [];
      const place = (text?: HTMLElement) => { const box = messageBox(text, pending, depth); if (box) block.append(box); };
      let final: string | undefined;
      for (const event of run.events) {
        if (callCodes.get(event)) pending.push(callCodes.get(event)!);
        else if (event.type === "user") block.append(textBlock("親からの依頼", event.text ?? "", "run-request from-parent"));
        else if (narrates(run, event)) place(textBlock("子エージェント", event.message!.content!, "run-narration", true));
        else if (event.type === "assistant" && typeof event.message?.content === "string" && event.message.content.trim())
          final = event.message.content;
      }
      place(final ? textBlock("子エージェント", final, "run-narration", true) : undefined);
      content.append(block);
    }
  });
  host.replaceChildren(content);
  if (host.parentElement) host.parentElement.scrollTop = scroll;
}

function turnOperations(unit: number, depth = 3, session?: string): Html<Message>[] {
  const state = page.sessionState();
  const codes = messageUnits[unit - 1] ?? [];
  const open = openChildren(unit, session, depth);
  const spawned = codes.filter(code => childOf(calls[code - 1])).map(code => "c" + code);
  return [...(spawned.length > 1 ? [el<Message>("button", [attr("type", "button"), attr("class", "pm-btn children-all"),
    onClick(() => { void navigate(trail.slice(0, depth).concat(spawned), "push"); })], [text(`子エージェント ${spawned.length} 件を並べる`)])] : []),
    el("ul", [attr("class", "turn-rows pm-actions-list")], codes.map(code => {
    const call = calls[code - 1];
    const status = callState(call, state);
    const start = call.start.ms, end = call.end?.ms;
    const ms = call.start !== call.end && typeof start === "number" && typeof end === "number" && end >= start ? end - start : undefined;
    return el("li", [], [el("button", [
      attr("type", "button"), attr("data-call", "c" + code),
      attr("class", "pm-action pm-action-cells history-row operation-row" + (status === "失敗" ? " operation-failed pm-action-failed" : "")),
      ...(open.includes("c" + code) || trail[depth] === "c" + code ? [attr("aria-current", "true")] : []),
      onClick(() => {
        const own = "c" + code;
        // Children stay open side by side; another call replaces what is open.
        if (childOf(call) && open.length) {
          void navigate(trail.slice(0, depth).concat(open.includes(own) ? open.filter(c => c !== own) : [...open, own]), "push");
        } else if (trail[depth] === own) void navigate(trail.slice(0, depth), "push");
        else openStep(depth, own);
      }),
    ], [
      el("span", [attr("class", "pm-action-cell pm-action-status")], [text(page.markLabel(status))]),
      el("code", [attr("class", "pm-action-cell pm-action-code")], [text(call.start.name ?? "")]),
      el("span", [attr("class", "pm-action-cell operation-argument")], [text(argumentSummary(call))]),
      el("span", [attr("class", "pm-action-meta operation-duration")], [text(ms == null ? "" :
        formatNumber.format(ms < 1000 ? ms : ms / 1000) + (ms < 1000 ? " ms" : " 秒"))]),
      el("span", [attr("class", "pm-action-note operation-outcome")], [text(resultSummary(call, status))]),
    ])]);
  }))];
}

function operationRow(code: number, state: SessionState): HTMLElement {
  const call = calls[code - 1];
  const status = callState(call, state);
  const row = node("button", undefined, "pm-action pm-action-cells operation-row");
  row.type = "button";
  row.dataset.call = "c" + code;
  row.classList.toggle("operation-failed", status === "失敗");
  row.classList.toggle("pm-action-failed", status === "失敗");
  row.onclick = () => openStep(2, row.dataset.call!);
  row.append(node("span", page.markLabel(status), "pm-action-cell pm-action-status"),
    node("code", call.start.name, "pm-action-cell pm-action-code"), node("span", argumentSummary(call), "pm-action-cell operation-argument"));
  const outcome = node(call.end?.result && !execFacts(call).length ? "code" : "span", resultSummary(call, status), "pm-action-note operation-outcome");
  const start = call.start.ms, end = call.end?.ms;
  if (call.start !== call.end && typeof start === "number" && typeof end === "number" &&
      Number.isFinite(start) && Number.isFinite(end) && start >= 0 && end >= start) {
    const ms = end - start;
    row.append(node("span", formatNumber.format(ms < 1000 ? ms : ms / 1000) +
      (ms < 1000 ? " ms" : " 秒"), "pm-action-meta operation-duration"));
  }
  row.append(outcome);
  return row;
}

function inlineOperation(call: ToolCall): HTMLDetailsElement | undefined {
  const kind = call.start.name;
  const raw = call.end?.result;
  if (!["exec", "write", "edit", "apply_patch"].includes(kind ?? "")) return;
  let result: unknown = raw;
  if (typeof raw === "string") {
    try { result = JSON.parse(raw); } catch { /* plain output */ }
  }
  const fields = typeof result === "object" && result !== null ? result as Record<string, unknown> : {};
  const output = kind === "exec"
    ? [fields.output, fields.stdout, fields.stderr].filter(value => typeof value === "string").join("\n") || String(raw ?? "")
    : call.end?.diff ?? (typeof fields.diff === "string" ? fields.diff : typeof raw === "string" && raw.startsWith("diff --git ") ? raw : "");
  if (!output) return;
  const details = node("details", undefined, "pm-disclosure operation-inline");
  details.dataset.disclosure = "inline-" + calls.indexOf(call);
  details.append(node("summary", kind === "exec" ? "出力" : "差分"), node("pre", output.slice(0, 65536)));
  return details;
}

function textBlock(label: string, content: string, kind: string, markdown = false): HTMLElement {
  const said = /\brun-request\b/.test(kind);
  const block = node("div", undefined, "ev " + kind + (said ? " pm-said" : " pm-reply-part"));
  block.append(node("small", label, said ? "pm-said-label" : "pm-reply-label"), markdown ? renderMarkdown(content) : node("div", content, "event-text"));
  if (kind === "run-report" && content) {
    const copy = node("button", undefined, "pm-btn pm-icon-btn copy-icon");
    copy.type = "button";
    copy.title = "コピー";
    copy.setAttribute("aria-label", "コピー");
    copy.innerHTML = '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="5" y="5" width="8.5" height="8.5" rx="1.5"/><path d="M3.5 10.5h-.5a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1h6.5a1 1 0 0 1 1 1v.5"/></svg>';
    copy.onclick = async () => {
      try { await navigator.clipboard.writeText(content); copy.title = "コピーしました"; }
      catch { copy.title = "コピーできませんでした"; }
      copy.setAttribute("aria-label", copy.title);
    };
    block.append(copy);
  }
  return block;
}

function disclosure(label: string, body: HTMLElement[], key: string): HTMLDetailsElement {
  const details = node("details", undefined, "pm-disclosure event-detail pm-hint");
  details.dataset.disclosure = key;
  details.append(node("summary", label), ...body);
  return details;
}

function approvalControls(event: EventRecord, state: SessionState, resolved: Set<string>): HTMLElement {
  const block = textBlock("判断が必要です", event.summary ?? "", "decision");
  for (const yes of [true, false]) {
    const button = node("button", yes ? "一度だけ許可" : "拒否", "pm-btn" + (yes ? "" : " pm-btn-danger"));
    button.type = "button";
    const code = event.code ?? "";
    const key = state.current + ":" + code;
    button.disabled = page.readOnly() || !code || resolved.has(code) || approvalReceipts.has(key) || !!state.status.active;
    button.onclick = async () => {
      const buttons = block.querySelectorAll("button");
      for (const b of buttons) b.disabled = true;
      if (await page.resolveApproval(state.current, code, yes)) approvalReceipts.add(key);
      else for (const b of buttons) b.disabled = false;
    };
    block.append(button);
  }
  return block;
}

function operationCounts(run: RecordedRun, state: SessionState): [number, number] {
  const operations = calls.filter(call => call.run === run);
  return [operations.length, operations.filter(call => callState(call, state) === "失敗").length];
}

function ratio(value: number | undefined, limit: number | undefined): string {
  return (value == null ? "未計測" : formatNumber.format(value)) +
    (limit == null ? "" : " / " + formatNumber.format(limit));
}

function runEnding(run: RecordedRun, state: SessionState): HTMLElement | undefined {
  const exit = run.exit;
  const code = exit?.exit_code;
  const stopped = exit?.interrupted;
  const diagnostic = exit?.stderr_tail;
  const outcome = run.done;
  if (stopped || exit?.exit_signal != null || (code != null && code !== 0) || outcome?.status === "failed") {
    // A stop the user asked for is said plainly; the worker's own words stay behind a disclosure.
    const [done] = operationCounts(run, state);
    const text = stopped ? `止めました（操作 ${formatNumber.format(done)} 件のあと）。ここまでの変更とセッションは残っています。` : [
      "失敗",
      exit?.exit_signal != null ? "終了シグナル " + exit.exit_signal :
        code != null ? "終了コード " + code : "終了コード 未計測",
    ].join("\n");
    const failure = node("div", undefined, stopped ? "pm-callout" : "pm-callout pm-callout-danger");
    failure.append(node("div", text));
    if (outcome?.text) {
      const [operations, failures] = operationCounts(run, state);
      const report = textBlock("hrns", outcome.text, "run-report", true);
      if (false as boolean) report.firstElementChild?.after(node("small", `観測した操作 ${formatNumber.format(operations)} 件 · 失敗 ${formatNumber.format(failures)} 件`));
      failure.append(report);
    }
    // A stop the user asked for needs no worker log; a failure keeps it behind a disclosure.
    if (diagnostic && !stopped) failure.append(disclosure("ワーカーの記録", [node("pre", diagnostic)], "worker-" + (recordedRuns.indexOf(run))));
    return failure;
  }
  if (typeof outcome?.text === "string" && outcome.text.trim()) {
    const block = textBlock("hrns", outcome.text, "run-report", true);
    const [operations, failures] = operationCounts(run, state);
    if (false as boolean) block.firstElementChild?.after(node("small", `観測した操作 ${formatNumber.format(operations)} 件 · 失敗 ${formatNumber.format(failures)} 件`));
    if (outcome.status && !["answered", "completed"].includes(outcome.status)) {
      block.append(node("small", outcome.status === "queued" ? "待機中 · キューでジョブを確認できます。" :
        "不明 · 結果を確認できていません。実行の記録を確認してください。"));
    }
    return block;
  }
  if (run.queued && !run.exit) {
    return node("p", "待機中 · 常時稼働の親に仕事を渡しました。ジョブの結果はキューで確認できます。", "pm-hint");
  }
  if (run.exit || run.start && !isRunActive(run, state)) {
    return node("p", "不明 · 結果を確認できていません。実行の記録を確認してください。", "pm-hint");
  }
}

const defaultEffort = "モデルの既定";
function tokensText(tokens?: number): string {
  return (tokens == null ? "未計測" : page.tokenCount(tokens)) + " トークン";
}

function limitsText(requests?: number, tokens?: number): string {
  return ratio(requests, undefined) + " リクエスト / " + tokensText(tokens);
}

function conditionChanges(start: EventRecord | undefined, current: Invocation | undefined): [string, string, string][] {
  if (!start || !current) return [];
  const previous = start.conditions;
  const model = previous?.model || start.model;
  const beforeEffort = previous && Object.hasOwn(previous, "effort") ? previous.effort ?? defaultEffort : undefined;
  const nowEffort = Object.hasOwn(current, "effort") ? current.effort ?? defaultEffort : undefined;
  const differences: [string, string, string][] = [];
  const compare = (label: string, before?: string, now?: string) => {
    if (before !== undefined && now !== undefined && before !== now) differences.push([label, before, now]);
  };
  compare("モデル", model, current.model || undefined);
  compare("推論の強さ", beforeEffort, nowEffort);
  compare("作業場所", previous?.root, current.root);
  if (previous?.command_access && current.command_access &&
      (previous.command_access !== current.command_access || previous.command_loopback != null && current.command_loopback != null)) {
    compare("コマンドの範囲", page.accessLabel(previous.command_access, previous.command_loopback),
      page.accessLabel(current.command_access, current.command_loopback));
  }
  if (typeof previous?.writes === "boolean" && typeof current.writes === "boolean") {
    compare("ファイルの変更", previous.writes ? "できる" : "読み取り専用", current.writes ? "できる" : "読み取り専用");
  }
  if (previous && Object.hasOwn(previous, "approval") && Object.hasOwn(current, "approval")) {
    compare("確認", previous.approval ?? "なし（確認待ちなしで実行）", current.approval ?? "なし（確認待ちなしで実行）");
  }
  if (previous?.extensions && current.selected_extensions) {
    const label = (names: string[]) => [...names].sort().map(name => page.flagLabel("extension", name)).join("、") || "なし";
    compare("拡張", label(previous.extensions), label(current.selected_extensions));
  }
  if (typeof previous?.exec === "boolean" && typeof current.exec === "boolean") {
    compare("コマンドの実行", previous.exec ? "できる" : "しない", current.exec ? "できる" : "しない");
  }
  if (previous?.requests != null && previous.tokens != null && current.limits) {
    compare("1 回の実行の上限", limitsText(previous.requests, previous.tokens),
      limitsText(current.limits.requests_per_turn, current.limits.tokens_per_turn));
  }
  return differences;
}

function conditionIdentity(run?: RecordedRun): string {
  const start = run?.start;
  return JSON.stringify([start?.conditions, start?.model, start?.harness_revision, run?.system, run?.tools]);
}

// What changed in the harness since the run before, said as one line.
function runShift(before: RecordedRun | undefined, run: RecordedRun): string {
  const a = before?.start?.conditions, b = run.start?.conditions;
  if (!a || !b) return "この実行の条件";
  const show = (v: unknown) => v == null || v === "" ? "既定" : Array.isArray(v) ? v.join("、") || "なし" : typeof v === "boolean" ? (v ? "あり" : "なし") : String(v);
  const changes = ([["モデル", "model"], ["推論", "effort"], ["権限", "command_access"], ["コマンド実行", "exec"], ["書き込み", "writes"], ["拡張", "extensions"]] as const)
    .filter(([, key]) => JSON.stringify((a as any)[key]) !== JSON.stringify((b as any)[key]))
    .map(([name, key]) => `${name} ${show((a as any)[key])} → ${show((b as any)[key])}`);
  return changes.length ? "ここから " + changes.join("、") : "この実行の条件";
}

function runConditions(run: RecordedRun, invocation: Invocation | undefined, label: string, before?: RecordedRun): HTMLDetailsElement {
  const start = run.start!;
  const c = start.conditions;
  const access = c?.command_access ?? /access: (hermetic|workspace|full)\./.exec(run.system ?? "")?.[1];
  const names = run.tools?.flatMap(tool => tool.function?.name ?? tool.name ?? []);
  const difference = new Map(conditionChanges(run.start, invocation).map(([label, , now]) => [label, now]));
  const facts: [string, string][] = [
    ["作業場所", c?.root ?? "記録なし"],
    ["モデル", c?.model || start.model || "記録なし"],
    ["推論の強さ", c && Object.hasOwn(c, "effort") ? c.effort ?? defaultEffort : "記録なし"],
    ["コマンドの範囲", access ? page.accessLabel(access, c?.command_loopback) : "記録なし"],
    ["コマンドの実行", c?.exec == null ? "記録なし" : c.exec ? "できる" : "しない"],
    ["1 回の実行の上限", c?.requests != null || c?.tokens != null ? limitsText(c.requests, c.tokens) : "記録なし"],
    ["ファイルの変更", c?.writes == null ? "記録なし" : c.writes ? "できる" : "読み取り専用"],
    ["確認", c && Object.hasOwn(c, "approval") ? c.approval ?? "なし（確認待ちなしで実行）" : "記録なし"],
    ["拡張", c?.extensions ? c.extensions.map(name => page.flagLabel("extension", name)).join("、") || "なし" : "記録なし"],
    ["使える操作", names ? formatNumber.format(names.length) + " 件" + (names.length ? " · " + names.join("、") : "") : "記録なし"],
    ["前の実行の続き", start.resumed == null ? "記録なし" : start.resumed ? "はい" : "いいえ"],
    ["ハーネスの改訂", start.harness_revision ?? "記録なし"],
  ];
  const conditions = domProps(facts);
  for (const [index, [label]] of facts.entries()) {
    const now = difference.get(label);
    const value = conditions.children[index].lastElementChild as HTMLElement;
    if (label === "コマンドの範囲" || label === "拡張") {
      value.textContent = "";
      page.appendFlags(value, facts[index][1], label === "拡張");
    }
    if (now !== undefined) {
      value.classList.add("pm-block");
      const hint = node("span", "現在は ", "pm-hint pm-inline condition-now");
      page.appendFlags(hint, now, label === "拡張");
      value.append(hint);
    }
  }
  const limit = conditions.children[5];
  if (limit instanceof HTMLElement) limit.title = "各リクエストの前に確認します。最後の応答で上限を超えることがあります。";
  const revision = conditions.lastElementChild?.lastElementChild;
  if (start.harness_revision) {
    const hint = node("span", "（プロンプトと Lua の組の識別子）", "pm-hint");
    hint.title = "読み込んだ Lua ソースとワークフロー定義から計算します。プロンプトを組み立てるコードと定型文も含みます。";
    revision?.classList.add("pm-block");
    revision?.append(hint);
  }
  const summary = [c?.model || start.model || "",
    c && Object.hasOwn(c, "effort") ? c.effort ?? defaultEffort : "",
    access ? page.accessLabel(access, c?.command_loopback, true) : "",
    c?.requests != null || c?.tokens != null ? "1 回 " + limitsText(c.requests, c.tokens) : ""].filter(Boolean).join(" · ");
  const body = node("div", undefined, "conditions-body");
  const prompt = disclosure("システムプロンプト",
    [node("pre", run.system ?? "記録されていません。", "pm-pre-wrap system-source")], "system-" + label);
  prompt.addEventListener("toggle", () => {
    const scroller = prompt.closest<HTMLElement>("#session-conditions, #log");
    if (prompt.open && scroller) {
      scroller.scrollTop += prompt.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
    }
  });
  body.append(conditions, prompt);
  const details = disclosure(label === "latest" ? (summary ? "条件: " + summary : "条件") : runShift(before, run), [body], label);
  if (label === "latest") (details.querySelector("summary") as HTMLElement).title = summary;
  details.classList.add(label === "latest" ? "pm-disclosure-flat" : "pm-disclosure-quiet");
  return details;
}

function inlineRecordValue(value: unknown): boolean {
  return value === null || typeof value === "number" || typeof value === "boolean" ||
    typeof value === "string" && [...value].length <= 80;
}

function shortRecordFields(value: unknown): boolean {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const fields = Object.values(value);
  return fields.length <= 6 && fields.every(inlineRecordValue);
}

function rawEvent(event: EventRecord, index: number): HTMLElement {
  const block = node("section", undefined, "ev raw-event");
  block.append(node("small", event.type));
  const body = node("div", undefined, "pm-raw raw-event-body");
  for (const [key, value] of Object.entries(event)) {
    const report = key === "text" && event.type === "done" && typeof value === "string";
    if (inlineRecordValue(value)) {
      body.append(node("div", key + " " + JSON.stringify(value)));
      continue;
    }
    const fields = value && typeof value === "object" && !Array.isArray(value) ? Object.values(value) : undefined;
    if (shortRecordFields(value)) {
      const entries = Object.entries(value as Record<string, unknown>);
      body.append(node("div", key + " " + (entries.map(([name, field]) =>
        name + " " + JSON.stringify(field)).join(" · ") || "{}"), "pm-scroll-x raw-inline-fields"));
      continue;
    }
    const count = typeof value === "string" ? [...value].length : Array.isArray(value) ? value.length : fields?.length ?? 0;
    const unit = typeof value === "string" ? "文字" : "件";
    const field = node("details", undefined, "pm-disclosure");
    field.dataset.disclosure = "raw-" + index + "-" + key;
    field.append(node("summary", joinFacts(key, formatNumber.format(count) + " " + unit)));
    const printed = () => node("pre", report ? value : JSON.stringify(value, null, 2),
      report ? "pm-raw raw-report-source" : undefined);
    if (report || field.open) field.append(printed());
    else field.ontoggle = () => {
      if (field.open && field.childElementCount === 1) field.append(printed());
    };
    body.append(field);
  }
  block.append(body);
  return block;
}

const joinFacts = (...parts: string[]): string => parts.map(part => part.trim()).join(" · ");

function joinFactNodes(...parts: string[]): (string | HTMLElement)[] {
  // The full-width closing parenthesis already has a half-width side bearing.
  return joinFacts(...parts).split(/(）)(?= · )/).map((part, index) =>
    index % 2 ? node("span", part, "fact-closing-parenthesis") : part);
}



function paintTranscript(force = false, saveScroll = true): void {
  const state = page.sessionState();
  const empty = !state.status.active && !state.events.some(event => event.type === "user");
  element("view-session").toggleAttribute("data-pm-empty", empty);
  // Home: the conversations to pick up again, newest first.
  const recent = sessionNames.filter(name => name !== state.current && !/-child-\d+$/.test(name) && state.times[name])
    .sort((a, b) => state.times[b] - state.times[a]).slice(0, 3);
  element("home-recent").replaceChildren(...(recent.length ? [node("p", "続きから", "pm-hint")] : []), ...recent.map(name => {
    const row = node("button", undefined, "pm-action home-recent-row");
    row.append(node("span", state.titles[name] || name, "pm-action-title"));
    row.type = "button";
    row.onclick = () => { void navigate(["sessions", name], "push"); };
    return row;
  }));
  const raw = element("session-raw").getAttribute("aria-checked") === "true";
  const invocation = page.invocation();
  const currentState = JSON.stringify([state.status, state.accessHint, raw, invocation]);
  const last = recordedRuns.at(-1);
  const latest = recordedRuns.slice().reverse().find(run => run.start);
  if (!force && shownEvents === state.events && shownLength === state.events.length && shownState === currentState) {
    markCalls();
    return;
  }
  const log = element("log");
  if (saveScroll) page.saveSessionScroll();
  const expanded = new Map(shownEvents === state.events ?
    [...log.querySelectorAll<HTMLDetailsElement>("details[data-disclosure]")].map(d => [d.dataset.disclosure, d.open]) : []);
  const header = element("session-conditions");
  const open = shownEvents === state.events && !!header.querySelector("details[open]");
  const promptOpen = open && !!header.querySelector("details details[open]");
  header.replaceChildren();
  if (latest) {
    const conditions = runConditions(latest, invocation, "latest");
    conditions.open = true;  // shown as a column of its own; nothing to unfold
    const prompt = conditions.querySelector("details");
    if (prompt) prompt.open = promptOpen;
    header.append(conditions);
  }
  header.hidden = !latest;
  shownEvents = state.events;
  shownLength = state.events.length;
  shownState = currentState;
  const content = document.createDocumentFragment();
  const resolved = new Set(state.events.filter(e => e.type === "approval_resolved").map(e => e.code ?? ""));
  if (raw) {
    for (const [index, event] of state.events.entries()) {
      content.append(rawEvent(event, index));
      if (event.type === "approval_needed") content.append(approvalControls(event, state, resolved));
    }
  } else {
    let followupPending = false;
    for (const [index, run] of recordedRuns.entries()) {
      const block = node("section", undefined, "recorded-run pm-exchange");
      const pending: number[] = [];
      let lastBox: HTMLElement | undefined;
      const place = (content?: HTMLElement) => {
        const box = messageBox(content, pending);
        if (box) { block.append(box); lastBox = box; }
      };
      if (run === last) block.dataset.latestRun = "";
      if (run.start) {
        if (run !== latest && conditionIdentity(run) !== conditionIdentity(latest))
          block.append(runConditions(run, invocation, "run-" + index, recordedRuns[index - 1]));
      }
      for (const [ordinal, event] of run.events.entries()) {
        const code = callCodes.get(event);
        const app = event.mcp_app_id;
        if (event.type === "tool_end" && typeof app === "string" && /^[0-9a-f]{32}$/.test(app)) {
          block.append(mcpAppFrame(app));
        }
        // The todo extension's list shows as a checklist, as in the terminal; the latest one stays.
        if (event.type === "tool_end" && event.name === "todo" && typeof event.result === "string" && !event.is_error) {
          block.querySelector(":scope > .todo-list")?.remove();
          block.append(node("pre", event.result, "todo-list pm-hint"));
        }
        if (code) pending.push(code);
        else switch (event.type) {
          case "run_start": case "turn_start": case "tool_start": case "tool_end":
          case "done": case "queue_yield": case "tui_worker_exit": case "subagent_start": case "subagent_end": break;
          case "tui_queue_followup_start":
            followupPending = true;
            break;
          case "tui_queue_followup_start_failed":
            followupPending = false;
            block.append(node("p", "セッションを自動で再開できませんでした。キューで結果を確認してください。", "pm-hint"));
            break;
          case "skill_diagnostic":
            if (event.text) block.append(node("p", event.text, "pm-hint"));
            break;
          case "user_note": block.append(textBlock("あなた", event.text ?? "", "run-request")); break;
          case "user": {
            const isFollowup = event.queue_followup_ids?.length ||
              event.text?.startsWith("Automatic hrns queue completion, not a new user instruction.");
            if (!isFollowup) block.append(textBlock("あなた", event.text ?? "", "run-request"));
            else block.append(node("p",
              "キューの仕事が終わり、セッションを自動で再開しました。結果はキューで確認できます。", "pm-hint"));
            followupPending = false;
            break;
          }
          case "assistant": {
            const value = event.message?.content;
            if (typeof value === "string" && narrates(run, event)) {
              const narration = textBlock("hrns", value, "run-narration", true);
              place(narration);
            }
            break;
          }
          case "agent": {
            // One board per team run, replaced as its members move; each member opens as a column.
            const agent = event as unknown as AgentEvent;
            const members = teamAgents(run.events.slice(0, ordinal + 1)).filter(item => item.run === agent.run);
            block.querySelector(`:scope > [data-team-run="${agent.run}"]`)?.remove();
            const board = node("div", undefined, "pm-stage-recent team-board");
            board.dataset.teamRun = String(agent.run);
            const head = node("p", `チーム · ${members.filter(item => item.status === "running").length ? "実行中" : "終了"}`, "pm-hint team-head");
            const open = node("button", "カラムで並べる", "pm-btn");
            open.type = "button";
            open.onclick = () => void navigate([...trail.slice(0, 2), ...members.map(agentCode)], "push");
            head.append(" ", open);
            board.append(head);
            for (const item of members) {
              const row = node("button", undefined, "pm-action team-row");
              row.type = "button";
              row.dataset.status = item.status;
              row.classList.toggle("pm-action-failed", item.status === "failed");
              const state = node("span", agentStatus(item), "pm-action-meta pm-state");
              state.dataset.pmState = item.status;
              row.append(node("span", `${item.member} · ${roleLabels[item.role] ?? item.role} · ${agentRoute(item)} · ${item.title}`, "pm-action-title"), state);
              if (item.status === "running" && item.line) row.append(node("span", item.line, "pm-action-note"));
              row.onclick = () => openStep(2, agentCode(item));
              board.append(row);
            }
            block.append(board);
            break;
          }
          case "approval_needed": block.append(approvalControls(event, state, resolved)); break;
          case "harness_changed": block.append(node("p", `ここから hrns のプロンプトと Lua が更新されています（${String((event as {previous?: string}).previous ?? "").slice(0, 7)} → ${String((event as {current?: string}).current ?? "").slice(0, 7)}）`, "pm-hint run-shift")); break;
          default: block.append(disclosure(event.type, [node("pre", JSON.stringify(event, null, 2))],
            "event-" + index + "-" + ordinal));
        }
      }
      const ending = runEnding(run, state);
      if (ending?.classList.contains("run-report")) place(ending);
      else {
        place();
        if (ending) block.append(ending);
      }
      // A run stopped before anything was measured has no numbers to show.
      const unmeasured = run.exit?.interrupted && page.usage(run.events).requests == null;
      if (ending && !unmeasured) {
        const usage = page.usage(run.events);
        const limits = run.start?.conditions;
        const ms = run.done?.ms;
        const footer = node("p", undefined, "pm-hint run-usage");
        const requests = ratio(usage.requests, undefined);
        const limit = limits ? "（上限 " + limitsText(limits.requests, limits.tokens) + "）" : "";
        footer.append(stat("requests", requests, "APIリクエスト " + (usage.requests == null ? requests : requests + " 回") + limit), " · ");
        // The tool count is the way to the operations when the message has them.
        const opener = lastBox?.querySelector<HTMLElement>(":scope > button.turn-head") ?? null;
        const used = formatNumber.format(run.events.filter(event => event.type === "tool_start").length);
        const tools = stat("tools", used, "ツール利用 " + used + " 回", "run-tools");
        const inFoot = opener && lastBox && lastBox.children.length > 1 ? opener : null;
        inFoot?.querySelector(".turn-who")?.remove();
        // In the foot the opener is a link-like word, not the card's head.
        inFoot?.classList.remove("pm-reply-head");
        footer.append(inFoot ?? tools, " · ");
        footer.title = limits ? "上限 " + limitsText(limits.requests, limits.tokens) : "";
        if (usage.estimated) {
          const estimate = node("span", "約 ");
          estimate.title = page.estimateHint;
          footer.append(estimate);
        }
        footer.append(tokensText(usage.tokens) +
          (ms == null ? "" : " · " + (ms < 60000 ? (ms / 1000).toFixed(1) + " 秒" : Math.floor(ms / 60000) + " 分 " + Math.round(ms % 60000 / 1000) + " 秒")));
        // One foot line per message: what it took, and (when it has operations) the way to them.
        // The foot holds, left to right: the way to the operations (when there are any), what the
        // message took, and the copy action. Nothing sits on the message's text.
        // A box with no text (operations after the last message) is one header line: its usage joins it.
        const bareHead = lastBox && lastBox.children.length === 1 ? lastBox.querySelector<HTMLElement>(":scope > .turn-head") : null;
        if (bareHead) {
          const cost = node("span", undefined, "turn-cost");
          cost.title = footer.title;
          cost.append(...footer.childNodes);
          bareHead.insertBefore(cost, bareHead.querySelector(".turn-ops"));
        } else if (lastBox) {
          const foot = node("div", undefined, "turn-foot pm-reply-foot");
          const cost = node("span", undefined, "run-usage pm-reply-usage");
          cost.title = footer.title;
          cost.append(...footer.childNodes);
          foot.append(cost);
          const copy = lastBox.querySelector(":scope > .run-report > button.pm-btn");
          if (copy) { copy.classList.add("turn-copy"); foot.append(copy); }
          lastBox.append(foot);
        } else block.append(footer);
      }
      content.append(block);
    }
    if (followupPending) content.append(node("p",
      "セッションが自動で再開されたか確認できていません。キューで結果を確認してください。", "pm-hint"));
  }
  element("transcript").replaceChildren(content);
  for (const item of log.querySelectorAll<HTMLDetailsElement>("details[data-disclosure]")) {
    item.open = expanded.get(item.dataset.disclosure) ?? item.open;
  }
  markCalls();
  page.restoreSessionScroll();
}

// The conversation's menu: every view of it opens as a column beside it.
for (const item of element("session-menu").querySelectorAll<HTMLElement>("[data-view]")) {
  item.onclick = () => { element("session-menu").hidden = true; openStep(2, item.dataset.view!); };
}
element("session-menu-open-narrow").onclick = () => { const menu = element("session-menu"); menu.hidden = !menu.hidden; };
addEventListener("pointerdown", event => {
  const menu = element("session-menu");
  if (!menu.hidden && event.target instanceof Element &&
      !event.target.closest("#session-menu, #session-menu-open, #session-menu-open-narrow")) menu.hidden = true;
});
addEventListener("keydown", event => { if (event.key === "Escape") element("session-menu").hidden = true; });
const rawSwitch = element("session-raw");
try { rawSwitch.setAttribute("aria-checked", String(localStorage.getItem("hrns:raw-events") === "1")); } catch {}
rawSwitch.onclick = () => {
  const enabled = rawSwitch.getAttribute("aria-checked") !== "true";
  rawSwitch.setAttribute("aria-checked", String(enabled));
  try { localStorage.setItem("hrns:raw-events", enabled ? "1" : "0"); } catch {}
  paintTranscript(true);
};

const jobId = /^[A-Za-z0-9_-]{1,40}$/;
const browserId = /^[a-f0-9]{32}$/;
const stepId = /^[A-Za-z0-9_-]{1,48}$/;
const fleetCode = (path: string, step: string) => "report:" + JSON.stringify([path, step]);
const queueForm = (code: string | undefined): code is "new" | "build" => code === "new" || code === "build";
const repairPlan = () => job?.repair_plans?.at(-1);

function reportSteps(): ReportStep[] {
  const paths = Array.isArray(job?.pipeline_reports) ? [...job.pipeline_reports] : [];
  if (job?.repair_suffix_report && !paths.includes(job.repair_suffix_report)) paths.push(job.repair_suffix_report);
  return reports.flatMap(row => {
    const index = paths.indexOf(row.report);
    return index >= 0 && stepId.test(row.step_id) ? [{ code: `s${index + 1}-${row.step_id}`, row }] : [];
  });
}

function steps(record: Detail): string[] {
  const numbers = [...new Set([...record.steps.map(row => row.step), ...record.screenshots])];
  const codes = numbers.filter(n => Number.isSafeInteger(n) && n > 0).sort((a, b) => a - b).map(String);
  if (record.has_last) codes.push("last");
  return codes;
}

const hasScreenshot = (record: Detail, step: string): boolean =>
  step === "last" ? record.has_last : record.screenshots.includes(Number(step));

const resolve = resolveTrail<Column>({
  root: () => ({ kind: "workspace" }),
  resolve(previous, code) {
    switch (previous.kind) {
      case "workspace":
        switch (code) {
          case "computer": return some<Column>({ kind: "runs" });
          case "sessions": return some<Column>({ kind: "sessions" });
          case "queue": return some<Column>({ kind: "queue" });
          case "pipelines":
          case "browser": return some<Column>({ kind: "library", editor: code });
          case "workflow": return some<Column>({ kind: "workflow" });
          default: return none();
        }
      case "library":
        return validDocument(previous.editor, code) && libraries[previous.editor].active === code
          ? some<Column>({ kind: "document", editor: previous.editor, code }) : none();
      case "document": {
        const index = ordinal(code, "s");
        const label = page.editors[previous.editor].steps()[index];
        return label !== undefined ? some<Column>({ kind: "editor-step", editor: previous.editor, index, label }) : none();
      }
      case "editor-step": {
        if (previous.editor !== "pipelines") return none();
        const row = page.editors.pipelines.checkpoints(previous.index).find(row => row.code === code);
        return row ? some<Column>({ kind: "checkpoint", row }) : none();
      }
      case "checkpoint":
      case "transition":
        return none();
      case "workflow":
        return page.workflow.states().includes(code) ? some<Column>({ kind: "state", name: code }) : none();
      case "state": {
        const index = ordinal(code, "t");
        const transition = page.workflow.transitions()[index];
        return transition && (transition.from === previous.name || transition.to === previous.name)
          ? some<Column>({ kind: "transition", index }) : none();
      }
      case "sessions":
        return (sessionNames.includes(code) || page.sessionState().current === code) ? some<Column>({ kind: "session", name: code }) : none();
      case "agent":
        return teamAgents(page.sessionState().events).some(agent => agentCode(agent) === code) ? some<Column>({kind: "agent", code}) : none();
      case "live": return none();
      case "session": {
        if (code === "live" && previous.name === liveSession) return some<Column>({kind:"live"});
        if (isConversationView(code)) return some<Column>({kind: "conversation-view", view: code});
        if (/^a[0-9]+-[0-9]+$/.test(code) && previous.name === page.sessionState().current)
          return teamAgents(page.sessionState().events).some(agent => agentCode(agent) === code) ? some<Column>({kind: "agent", code}) : none();
        if (previous.name === page.sessionState().current && /^m[1-9][0-9]*$/.test(code))
          return messageUnits[Number(code.slice(1)) - 1] ? some<Column>({ kind: "turn", unit: Number(code.slice(1)) }) : none();
        const call = previous.name === page.sessionState().current && /^c[1-9][0-9]*$/.test(code)
          ? calls[Number(code.slice(1)) - 1] : undefined;
        return call ? some<Column>({ kind: "call", call }) : none();
      }
      case "turn": return withModel(previous.session, () => {
        const number = /^c[1-9][0-9]*$/.test(code) ? Number(code.slice(1)) : 0;
        const call = messageUnits[previous.unit - 1]?.includes(number) ? calls[number - 1] : undefined;
        if (!call) return none();
        // A call that started a child opens the child's conversation, not a record of the call.
        const child = childOf(call);
        return some<Column>(child ? { kind: "child", session: child, from: { unit: previous.unit, session: previous.session } }
          : { kind: "call", call, session: previous.session });
      });
      case "child": {
        // Another child the same message started opens beside this one.
        const from = previous.from;
        const sibling = from && /^c[1-9][0-9]*$/.test(code) ? siblingChild(from, code) : undefined;
        if (sibling) return some<Column>({ kind: "child", session: sibling, from });
        return /^m[1-9][0-9]*$/.test(code) && children.get(previous.session)?.model.units[Number(code.slice(1)) - 1]
          ? some<Column>({ kind: "turn", unit: Number(code.slice(1)), session: previous.session }) : none();
      }
      case "conversation-view": {
        const call = previous.view === "tools" ? calls[ordinal(code, "c")] : undefined;
        return call ? some<Column>({kind:"call", call}) : none();
      }
      case "call":
        return code === "result" && previous.call.end
          ? some<Column>({ kind: "call-result", call: previous.call, session: previous.session }) : none();
      case "queue": {
        if (job?.id === code) return some<Column>({ kind: "job", id: code });
        if (queueForm(code)) return page.canQueue() ? some<Column>({ kind: "queue-form", form: code }) : none();
        const row = reports.find(row => fleetCode(row.report, row.step_id) === code);
        return row ? some<Column>({ kind: "fleet-report", row }) : none();
      }
      case "queue-form":
      case "fleet-report":
        return none();
      case "job":
        return code === "result" ? some<Column>({ kind: "job-result" }) : none();
      case "job-result": {
        const step = reportSteps().find(step => step.code === code);
        if (step) return some<Column>({ kind: "report", step });
        if (code !== "plan") return none();
        break;
      }
      case "report":
        if (code !== "plan") return none();
        break;
      case "repair":
      case "call-result":
        return none();
      case "runs": {
        const run = runs?.find(row => row.id === code);
        return run ? some<Column>({ kind: "run", run }) : none();
      }
      case "run":
        return detail?.id === previous.run.id && steps(detail).includes(code)
          ? some<Column>({ kind: "step", step: code }) : none();
      case "step":
        return code === "shot" && detail && hasScreenshot(detail, previous.step)
          ? some<Column>({ kind: "shot", step: previous.step }) : none();
      case "shot":
        return none();
    }
    const plan = repairPlan();
    return plan?.path ? some<Column>({ kind: "repair", path: plan.path, sha256: plan.sha256 }) : none();
  },
});

// encodeTrail already percent-encodes each step, keeping "." for the separator alone. The trail
// is therefore written into the query as it is and read back raw: passing it through
// URLSearchParams would encode it a second time (pipeline%252Ejson).
function trailAddress(next: Trail): URL {
  const url = new URL(location.href);
  url.searchParams.delete("x");
  const code = encodeTrail(next);
  const rest = url.searchParams.toString();
  url.search = code ? (rest ? rest + "&" : "") + "x=" + code : rest;
  return url;
}

function writeAddress(next: Trail, mode: "push" | "replace"): void {
  const url = trailAddress(next);
  if (url.href === location.href) return;
  if (mode === "push") history.pushState(null, "", url);
  else history.replaceState(null, "", url);
}

function readAddress(): Trail {
  const raw = location.search.slice(1).split("&").find(part => part.startsWith("x="));
  return decodeTrail(fromNullable(raw === undefined ? null : raw.slice(2)));
}

function endpoint(route: string, parameters: Record<string, string> = {}): string {
  const query = new URLSearchParams(parameters);
  return "/api/computer/" + route + "?" + query;
}

async function read<T>(route: string, parameters?: Record<string, string>): Promise<T> {
  const response = await hrnsAuth.request(endpoint(route, parameters));
  if (!response.ok) throw new Error("Cannot read computer evidence");
  return response.json();
}

async function loadComputer(next: Trail, current: number, refresh: boolean): Promise<void> {
  if (refresh) {
    runs = undefined;
    detail = undefined;
  }
  try {
    if (!runs) {
      const data = await read<{ runs: Run[] }>("runs");
      if (current !== revision) return;
      runs = data.runs.filter(run => browserId.test(run.id));
    }
    const run = resolve(next)[2]?.column;
    if (run?.kind === "run" && detail?.id !== run.run.id) {
      try {
        const data = await read<Detail>("run", { id: run.run.id });
        if (current !== revision) return;
        if (data.id !== run.run.id) throw new Error("Unexpected computer run ID");
        detail = data;
      } catch {
        if (current !== revision) return;
        message = "実行記録を読み込めません";
      }
    }
  } catch {
    if (current !== revision) return;
    message = "実行履歴を読み込めません";
  }
}

async function loadQueueTrail(next: Trail, current: number): Promise<void> {
  const id = next[1];
  if (queueForm(id) && next.length === 2) {
    await page.openQueue();
    if (current !== revision) return;
  }
  if (id?.startsWith("report:")) {
    const fleet = await page.readFleet();
    if (current !== revision) return;
    reports = fleet.rows ?? [];
    jobError = fleet.error ?? "";
  }
  if (!id || !jobId.test(id) || queueForm(id) && next.length === 2) {
    job = undefined;
    page.clearQueueSelection();
    return;
  }
  const [result, fleet] = await Promise.all([
    page.readJob(id),
    page.readFleet(),
  ]);
  if (current !== revision) return;
  job = result.id === id ? result : undefined;
  jobError = result.id === id ? "" : result.error ?? "";
  reports = fleet.rows ?? [];
  reportError = fleet.error ?? "";
  if (job) page.paintQueueResult(id, job, renderMarkdown);
  else page.clearQueueSelection();
}

function keepDraft(editor: Editor): void {
  const library = libraries[editor];
  if (!library.active) return;
  const restore = page.editors[editor].retain();
  if (restore) library.drafts.set(library.active, restore);
  else library.drafts.delete(library.active);
}

async function loadEditor(editor: Editor, next: Trail, current: number, byAddress: boolean, reload: boolean): Promise<Trail> {
  const library = libraries[editor];
  const adapter = page.editors[editor];
  const code = next[1];
  if (!code || byAddress || library.active !== code) {
    const listed = await adapter.list();
    if (current !== revision) return next;
    library.listed = listed;
  }
  if (!code || !validDocument(editor, code)) return next;
  if (library.active !== code || reload && library.listed.includes(code)) {
    if (adapter.busy()) return next;
    const path = library.listed.includes(code) ? code : library.local.get(code);
    const restore = (!reload ? library.drafts.get(code) : null) ?? (path ? await adapter.read(path) : null);
    if (current !== revision || !restore || adapter.busy()) return next;
    keepDraft(editor);
    library.drafts.delete(code);
    restore();
    library.active = code;
  }
  // Apply the current raw fields only when another step is selected.
  const index = ordinal(next[2] ?? "", "s");
  if (adapter.steps()[index] !== undefined && !adapter.select(index)) {
    return [editor, code, "s" + (adapter.index() + 1)];
  }
  if (editor === "pipelines") {
    if (byAddress || next.length < 4) {
      const reading = page.editors.pipelines.reports();
      if (byAddress) await reading;
    }
    const checkpoint = page.editors.pipelines.checkpoints(index).find(row => row.code === next[3]);
    if (current === revision && checkpoint) page.editors.pipelines.selectCheckpoint(checkpoint.report);
  }
  return next;
}

async function navigate(next: Trail, mode: "push" | "replace", refresh = false, newSession = false): Promise<void> {
  if (sessionEnded) return;
  const selectedRoot = root(next[0]);
  if (!selectedRoot) return;
  if (liveSession && (selectedRoot !== "sessions" || next[1] !== liveSession || next[2] !== "live")) {
    liveSession = undefined;
    dispatchEvent(new Event("desktop-close"));
  }
  const current = ++revision;
  message = "";
  jobError = "";
  brokenImage = "";
  pending = true;
  const strip = strips[selectedRoot];
  // Closing a message's operations keeps an already leading conversation in place.
  const conversation = next.length === 2 && selectedRoot === "sessions"
    && trail[0] === "sessions" && next[1] === trail[1] && /^m[1-9][0-9]*$/.test(trail[2] ?? "")
    ? strip.querySelector<HTMLElement>(".session-column") : null;
  const keepConversation = conversation !== null && Math.abs(
    conversation.getBoundingClientRect().left - strip.getBoundingClientRect().left
  ) <= (parseFloat(getComputedStyle(conversation).scrollMarginInlineStart) || 0) + 1;
  const switched = strip.hidden;
  if (switched) {
    if (!strips.sessions.hidden) {
      page.saveSessionScroll();
    }
    for (const code of Object.keys(menu)) {
      const item = root(code);
      if (!item) continue;
      const active = item === selectedRoot;
      strips[item].hidden = !active;
      if (active) menu[item].setAttribute("aria-current", "page");
      else menu[item].removeAttribute("aria-current");
    }
    if (trail[0] === "computer") dispatchEvent(new Event("desktop-close"));
    if (selectedRoot === "queue") void page.openQueue();
  }
  if (root(trail[0]) !== selectedRoot || switched || refresh) {
    trail = [selectedRoot];
    paint();
  }
  if (selectedRoot === "computer") {
    await loadComputer(next, current, refresh);
  } else if (selectedRoot === "sessions") {
    const name = next[1];
    const state = page.sessionState();
    if (!state.names || name && name !== state.current && !newSession && !state.names.includes(name)) {
      await page.syncSession(state.current, false);
    }
    if (current !== revision) return;
    readSessionState();
    if (name && !newSession && !sessionNames.includes(name)) {
      return navigate(["sessions", state.current], "replace", false, true);
    } else if (name && (name !== page.sessionState().current || shownEvents !== page.sessionState().events || next.length > 2 && next[2] !== "live" && mode === "replace")) {
      await page.syncSession(name, true);
      if (current !== revision) return;
      readSessionState();
    }
    if (name && isConversationView(next[2])) {
      const kind = next[2];
      if (suppliedView?.session === name && suppliedView.kind === kind) {
        viewData = suppliedView.data;
        if (kind !== "memory" && kind !== "pipeline_report") suppliedView = undefined;
      } else if (kind === "conditions") {
        viewData = undefined;  // drawn from the run's own record, already in the page
      } else if (kind === "pipeline_report") {
        viewData = {error:"/pipeline --report PATH"};
      } else {
        const sessionQuery = "session=" + encodeURIComponent(name);
        const path = kind === "approvals" ? "/api/approvals?" + sessionQuery : kind === "diff" ? "/api/diff" :
          "/api/conversation-view?type=" + kind + "&" + sessionQuery;
        const url = new URL(path, location.href);
        const result: unknown = await hrnsAuth.request(url).then(response => response.json()).catch(() => ({error:"読み込めません"}));
        if (current !== revision) return;
        viewData = result;
      }
    }
  } else if (selectedRoot === "pipelines" || selectedRoot === "browser") {
    next = await loadEditor(selectedRoot, next, current, mode === "replace", refresh);
  } else if (selectedRoot === "workflow") {
    await page.workflow.ready();
    if (current !== revision) return;
    page.workflow.refreshTools();
    const state = resolve(next)[2]?.column;
    const transition = resolve(next)[3]?.column;
    page.workflow.select(state?.kind === "state" ? state.name : undefined,
      transition?.kind === "transition" ? transition.index : null);
  } else if (selectedRoot === "queue" && (!next[1] || next[1] !== job?.id || mode === "replace")) {
    await loadQueueTrail(next, current);
  }
  // A child's own columns can be resolved only once its conversation has been read.
  for (let depth = 0; depth < 4 && selectedRoot === "sessions"; depth++) {
    const unread = resolve(next).map(({column}) => column)
      .filter((column): column is Extract<Column, {kind: "child"}> => column.kind === "child" && !children.has(column.session));
    if (!unread.length) break;
    await Promise.all(unread.map(column => readChild(column.session)));
    if (current !== revision) return;
  }
  if (current !== revision) return;
  await page.aboutReady();
  if (current !== revision) return;
  pending = false;
  const valid = settledTrail(resolve(next));
  keepConversationLeading = keepConversation && valid.length === 2;
  trail = valid;
  if (selectedRoot === "workflow") workflowTrail = trail;
  if (selectedRoot === "pipelines" || selectedRoot === "browser") libraries[selectedRoot].last = trail;
  writeAddress(message && mode === "replace" ? next : valid, mode);
  paint();
  sizeStrip(strip);
  reveal(strip);
}

function syncMobileHead(strip: HTMLElement, column: HTMLElement): void {
  if (sessionEnded) return;
  const bar = element("mobile-column");
  const controls = ".graph-back, .detail-back:not([hidden]), .editor-detail-save, .trail-close";
  const buttons = [...column.querySelectorAll<HTMLButtonElement>(controls)];
  const title = [...column.querySelectorAll(".pm-shell-title > :not([hidden])")].map(item => item.textContent).join("");
  const label = (control: HTMLButtonElement) => control.getAttribute("aria-label") ?? control.textContent ?? "";
  const path = column.dataset.pmColumn;
  const key = JSON.stringify([path, title, buttons.map(button => [label(button), button.disabled, button.className])]);
  if (bar.dataset.column === key) return;
  bar.dataset.column = key;
  bar.dataset.path = path;
  bar.replaceChildren(node("span", title, "pm-strip-bar-title"));
  for (const [index, control] of buttons.entries()) {
    const button = node("button", control.textContent ?? "×", control.className);
    button.type = "button";
    button.disabled = control.disabled;
    button.setAttribute("aria-label", label(control));
    button.onclick = () => {
      const current = [...strip.querySelectorAll<HTMLElement>(".pm-strip-column")]
        .find(item => item.dataset.pmColumn === path);
      current?.querySelectorAll<HTMLButtonElement>(controls)[index]?.click();
    };
    bar.append(button);
  }
}

for (const strip of Object.values(strips)) {
  strip.addEventListener("scroll", () => {
    if (strip.hidden || !matchMedia("(width < 640px)").matches) return;
    const frame = strip.getBoundingClientRect();
    const center = (frame.left + frame.right) / 2;
    const column = [...strip.querySelectorAll<HTMLElement>(".pm-strip-column")].find(item => {
      const box = item.getBoundingClientRect();
      return box.left <= center && box.right > center;
    });
    if (column) syncMobileHead(strip, column);
  }, { passive: true });
}

function reveal(strip: HTMLElement, behavior: "smooth" | "auto" =
  matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"): void {
  const frame = strip.querySelector(".pm-strip");
  const marker = strip.querySelector(".pm-strip-reveal");
  if (!(frame instanceof HTMLElement) || !(marker instanceof HTMLElement)) return;
  const columns = [...frame.querySelectorAll<HTMLElement>(".pm-strip-column")];
  const last = columns.at(-1);
  if (!last) return;
  // Widths and how many columns show at once are plggmatic's shared strip (see the frame's class):
  // equal columns, a span-2 column twice as wide, one / two / three by the window width.
  const widths = columns.map(column => column.getBoundingClientRect().width);
  const leading = strip === strips.sessions && trail.length === 2 && keepConversationLeading;
  const start = leading ? columns.length - 1 : visibleColumnStart(widths, strip.clientWidth, 0);
  const backToChat = strip === strips.sessions && trail[2] === "live" && liveBack && start === columns.length - 1;
  const firstIndex = backToChat ? start - 1 : start;
  columns.forEach((column, index) => {
    const back = column.querySelector<HTMLButtonElement>(".detail-back");
    if (back) back.hidden = index !== start || start === 0;
  });
  const first = columns[firstIndex];
  syncMobileHead(strip, backToChat ? first : last);
  if (!(first instanceof HTMLElement)) return;
  // A viewport-wide marker lets revealColumn align the whole visible group.
  // Its trailing space lets the first whole column reach the left edge.
  // Keep the frame's padding to the left of the first shown column, as at the start of the strip.
  const inset = parseFloat(getComputedStyle(frame).paddingLeft) || 0;
  marker.style.left = first.getBoundingClientRect().left - frame.getBoundingClientRect().left - inset + "px";
  marker.style.width = strip.clientWidth + "px";
  revealColumn(strip, marker, { ...revealOptions, behavior });
}

function control(label: string, action: Message, id = "", disabled = false): Html<Message> {
  return el("button", [
    attr("type", "button"), attr("class", "pm-btn"), ...(id ? [id_(id)] : []),
    ...(disabled ? [attr("disabled", "")] : []), onClick(action),
  ], [text(label)]);
}

function openStep(depth: number, code: string): void {
  void navigate(stepFrom(trail, depth, code), "push");
}

function computerStatus(record: { provider_status?: string | null, error?: string | null }, step = false): string {
  if (record.error) return page.markedStatus("failed");
  if (!step && record.provider_status === "actions")
    return "? 不明 · 結果を確認できていません。最後のステップとセッションを確認してください。";
  return page.markedStatus(step && record.provider_status === "actions" ? "completed" : record.provider_status ?? undefined);
}

function runList(): Html<Message>[] {
  const items = (runs ?? []).map(run => {
    const date = run.modified_ms === null ? "日時の記録なし" : new Date(run.modified_ms).toLocaleString("ja-JP");
    const label = `${computerStatus(run)} · ${run.id} · ${date} · ${formatNumber.format(run.steps)} ステップ${run.has_screenshots ? " · 画像あり" : ""}`;
    return el("li", [], [control(label, () => openStep(1, run.id))]);
  });
  return [
    el("p", [], [text("セッションで行った画面操作を開き、各ステップの結果と保存された画像を確認します。")]),
    ...(page.invocation()?.computer_use === false ? [el<Message>("div", [attr("class", "pm-callout pm-callout-note"), id_("computer-capability")], [
      el("p", [], [text("シークレットブローカーとブラウザ用イメージを設定し、ChatGPT にサインインして端末版の hrns で画面操作を実行します。記録はこの画面で開きます。")]),
      el("table", [attr("class", "pm-table-facts")], [el("tbody", [], [
        ["設定ファイルのキー", "secret_broker, docker.browser"],
        ["起動オプション", "--preset full --access full --extensions +computer_use"],
        ["起動例", "hrns --preset full --access full --config /operator/hrns.json --extensions +computer_use --root /path/to/workspace"],
      ].map(([label, value]) => el("tr", [], [
        el("th", [attr("scope", "row")], [text(label)]),
        el("td", [], [label === "設定ファイルのキー" ? el("code", [], [text(value)]) :
          el("code", [attr("class", "pm-scroll-x command-example")], value.split(/ (?=--)/).flatMap((part, index) => [
            ...(index ? [text(" ")] : []),
            el("span", [], [text(part)]),
          ]))]),
      ])))]),
    ])] : []),
    control("再読み込み", () => { void navigate(trail, "replace", true); }, "computer-refresh", pending),
    el("p", [id_("computer-status"), attr("role", "status")], [
      text(pending ? "読み込み中…" : message || (items.length ? "" : "まだ記録はありません。セッションで画面操作（operate_browser）が行われると、ここに残ります。")),
    ]),
    el("ul", [id_("computer-runs"), attr("class", "pm-actions-list")], items),
  ];
}

function stepLabel(code: string): string {
  return code === "last" ? "最後のスクリーンショット" : "ステップ " + code;
}

function stepView(record: Detail, code: string): Html<Message>[] {
  const codes = steps(record);
  const index = codes.indexOf(code);
  const row = code === "last" ? record.steps.at(-1) : record.steps.find(row => String(row.step) === code);
  const change = (delta: number) => () => {
    const sibling = codes[index + delta];
    if (sibling) void navigate(restep(trail, 2, sibling), "push");
  };
  return [
    el("div", [attr("class", "pm-actions")], [
      control("前のステップ", change(-1), "computer-prev", index <= 0),
      control("次のステップ", change(1), "computer-next", index >= codes.length - 1),
    ]),
    el("div", [id_("computer-step-status")], [factList([
      ["状態", row ? computerStatus(row, true) : page.markedStatus()],
      ["ステップ", row ? formatNumber.format(row.step) : stepLabel(code)],
      ["完了した操作", row?.events_completed == null ? "未計測" : formatNumber.format(row.events_completed) + " 件"],
      ...(row?.error ? [["サーバーの応答", row.error] as [string, string]] : []),
    ])]),
    el("details", [attr("class", "pm-disclosure")], [
      el("summary", [], [text("操作の記録")]),
      el("pre", [id_("computer-step-actions")], [text(Array.isArray(row?.actions) ? row.actions.map(action => JSON.stringify(action)).join("\n") : "操作の記録はありません。")]),
    ]),
    hasScreenshot(record, code)
      ? control("スクリーンショット", () => openStep(3, "shot"), "computer-open-screenshot")
      : el("p", [attr("class", "pm-callout pm-callout-note"), attr("role", "status")], [
        text(row?.screenshot_saved === false ? "このステップの画像は保存されていません" : "スクリーンショットはありません"),
      ]),
  ];
}

function screenshot(record: Detail, step: string): Html<Message>[] {
  const src = endpoint("screenshot", { id: record.id, step });
  if (brokenImage === src) {
    return [el("p", [id_("computer-image-status"), attr("class", "pm-error"), attr("role", "status")], [text("スクリーンショットを読み込めません")])];
  }
  if (screenshotPath !== src) {
    clearScreenshot();
    screenshotPath = src;
    const request = new AbortController();
    screenshotRequest = request;
    void hrnsAuth.request(src, {signal: request.signal}).then(response => {
      if (!response.ok) throw new Error("screenshot unavailable");
      return response.blob();
    }).then(blob => {
      if (request.signal.aborted) return;
      screenshotUrl = URL.createObjectURL(blob);
      paint();
    }).catch(() => {
      if (request.signal.aborted) return;
      brokenImage = src;
      paint();
    });
  }
  if (!screenshotUrl) return [];
  return [el("img", [
    id_("computer-image"), attr("alt", "画面操作のスクリーンショット"),
    onEvent("error", () => some(() => { brokenImage = src; paint(); })),
  ], [])];
}

const renderers = {
  computer: makeRenderer<Message>(strips.computer, action => action()),
  sessions: makeRenderer<Message>(strips.sessions, action => action()),
  queue: makeRenderer<Message>(strips.queue, action => action()),
  pipelines: makeRenderer<Message>(strips.pipelines, action => action()),
  browser: makeRenderer<Message>(strips.browser, action => action()),
  workflow: makeRenderer<Message>(strips.workflow, action => action()),
};

type SessionSummary = { outcome: string; operations: number; failures: number };
const sessionNotes = new Map<string, {modified: number; label: string}>();
const unknownSession = "結果不明";

function completeNote(operations: number, failures: number): string {
  void operations;
  return (failures ? "終了" : "完了") + (failures ? `（失敗 ${formatNumber.format(failures)} 回）` : "");
}

const sessionRows = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting || !(entry.target instanceof HTMLElement)) continue;
    const row = entry.target;
    const name = row.dataset.summary!;
    const modified = Number(row.dataset.modified);
    sessionRows.unobserve(row);
    void page.readSessionSummary(name).then(summary => {
      const label = summary.outcome === "completed" ? completeNote(summary.operations, summary.failures)
        : ({failed: "失敗", stopped: "取消", queued: "キューに引き継ぎました"} as Record<string, string>)[summary.outcome]
          ?? unknownSession;
      if (page.sessionState().times[name] !== modified) return;
      sessionNotes.set(name, {modified, label});
      if (row.isConnected) row.textContent = /^(完了|結果不明)/.test(label) ? "" : label;
    }).catch(() => { if (row.isConnected) row.textContent = ""; });
  }
});

function sessionList(): Html<Message>[] {
  const state = page.sessionState();
  const all = [...new Set([...(state.names ?? []), ...draftSessions, state.current])];
  // A child agent's conversation is reached from its parent, not listed beside it.
  // An empty conversation is not a row of its own: 新しいセッション on top stands for it.
  const names = all.filter(name => { const parent = /^(.*)-child-\d+$/.exec(name)?.[1]; return !parent || !all.includes(parent); })
    .filter(name => state.times[name] != null);
  const open = trail[0] === "sessions" && trail.length >= 2;
  const atNew = open && state.times[state.current] == null;
  const date = new Intl.DateTimeFormat("ja-JP", {dateStyle: "short"});
  const day = new Intl.DateTimeFormat("ja-JP", {month: "numeric", day: "numeric"});
  const time = new Intl.DateTimeFormat("ja-JP", {hour: "2-digit", minute: "2-digit"});
  const thisYear = new Date().getFullYear();
  // An ordinary finished conversation needs no state word; only what a person must notice is shown.
  const notable = (label: string) => /^(完了|結果不明|不明|まだ実行していません|結果を読み込んでいます)/.test(label) ? "" : label;
  const fresh = el("li", [], [el("button", [
    attr("type", "button"), attr("class", "pm-action"), id_("new-conversation"), attr("aria-label", "新しいセッション"),
    ...(atNew ? [attr("aria-current", "true"), attr("aria-pressed", "true")] : []),
    onClick(() => { void openNewConversation(); }),
  ], [el("span", [attr("class", "pm-action-title session-name")], [text("新しいセッション")])])]);
  return [
    el("ul", [id_("sessions"), attr("class", "pm-actions-list")], [fresh, ...names.map(name => {
      const modified = state.times[name];
      const active = state.status.active && state.status.session === name;
      const cached = sessionNotes.get(name);
      const needSummary = modified != null && !active && name !== state.current && cached?.modified !== modified;
      return el("li", [], [el("button", [
        attr("type", "button"), attr("class", "pm-action"), attr("aria-label", name), attr("title", name),
        ...(open && name === state.current ? [attr("aria-current", "true"), attr("aria-pressed", "true")] : []),
        onClick(() => {
          if (workspace.hasAttribute("data-pm-shell-open")) setDrawer(false);
          void navigate(["sessions", name], "push", false, true);
        }),
      ], [
        el("span", [attr("class", "pm-action-title session-name")], [text(state.titles[name] || (draftSessions.has(name) || !modified ? "新しいセッション" : name))]),
        ...(modified == null ? [] : [el<Message>("time", [attr("class", "pm-action-meta"),
          attr("datetime", new Date(modified).toISOString())], [text(ago(modified))])]),
        el("small", [attr("class", "pm-action-note session-row-state"),
          ...(needSummary ? [attr("data-summary", name), attr("data-modified", String(modified))] : []),
        ], [text(notable(active ? "実行中" : name === state.current ? sessionNote(state) :
          needSummary ? "結果を読み込んでいます" : cached?.label ?? (draftSessions.has(name) ? "まだ実行していません" : unknownSession)))]),
      ])]);
    })]),
  ];
}

function paintSessionList(): void {
  // The list is drawn as a column by paint(); here its rows are watched for their summaries and the
  // open conversation is kept in sight.
  sessionRows.disconnect();
  const host = strips.sessions;
  host.querySelectorAll("[data-summary]").forEach(row => sessionRows.observe(row));
  const current = page.sessionState().current;
  if (current !== listedCurrent) {
    const row = host.querySelector("#sessions [aria-current]");
    // Scroll once the row is laid out; a hidden or not yet sized list would ignore it.
    requestAnimationFrame(() => {
      if (row instanceof HTMLElement && row.isConnected && row.offsetParent && row.offsetHeight) {
        listedCurrent = current;
        // Only the list scrolls: scrollIntoView would also pull the column strip back to the list,
        // which on a phone hides the conversation that was just opened.
        let list = row.parentElement;
        while (list && !/auto|scroll/.test(getComputedStyle(list).overflowY)) list = list.parentElement;
        if (list) {
          const box = row.getBoundingClientRect(), view = list.getBoundingClientRect();
          if (box.top < view.top) list.scrollTop -= view.top - box.top;
          else if (box.bottom > view.bottom) list.scrollTop += box.bottom - view.bottom;
        }
      }
    });
  }
}
let listedCurrent = "";

function computerRunId(call: ToolCall): string | undefined {
  if (call.start.name !== "operate_browser") return;
  try {
    const receipt = JSON.parse(call.end?.result ?? "");
    return /^\.hrns\/computer-use\/([a-f0-9]{32})\/steps\.jsonl$/.exec(receipt?.log_path)?.[1];
  } catch { return; }
}

function toolInput(call: ToolCall): Html<Message> {
  const args = argumentData(call);
  if (!args || !Object.keys(args).length) {
    return el("pre", [id_("tool-arguments"), attr("class", "pm-scroll-y")],
      [text(call.end?.arguments ?? call.start.arguments ?? call.start.display ?? "記録されていません。")]);
  }
  return el("dl", [id_("tool-arguments"), attr("class", "pm-props")], Object.entries(args).map(([key, value]) => {
    const printed = typeof value === "string" ? value : JSON.stringify(value, null, 2);
    const pre = call.start.name === "exec" || printed.length > 80 || printed.includes("\n") ||
      (typeof value === "object" && value !== null);
    return el("div", [attr("class", "pm-prop")], [
      el("dt", [attr("class", "pm-prop-label")], [
        ({command: "コマンド", path: "パス", content: "内容"} as Record<string, string>)[key]
          ? text(({command: "コマンド", path: "パス", content: "内容"} as Record<string, string>)[key])
          : el("code", [], [text(key)]),
      ]),
      el("dd", [attr("class", "pm-prop-control")], [pre ? el("pre", [], [text(printed)]) : text(printed)]),
    ]);
  }));
}

function operationOutput(call: ToolCall, facts: [string, string][]): Html<Message>[] {
  const result = call.end?.result;
  if (!result) return [];
  const raw = () => el<Message>("details", [attr("class", "pm-disclosure")], [
    el("summary", [attr("title", "hrns が受け取ったままの値")], [text("元の値"), el("span", [attr("class", "pm-hint")], [text("（hrns が受け取ったままの値）")])]), el("pre", [], [text(result)]),
  ]);
  if (facts.length) {
    const output = /\nstdout:\n([\s\S]*?)\nstderr:\n([\s\S]*)$/.exec(result);
    if (!output) return [raw()];
    return [["標準出力", output[1]], ["標準エラー", output[2]]].map(([label, value]) =>
      el("section", [], [el("h4", [], [text(label)]), el("pre", [attr("class", "command-output")], [text(value || "（空）")])]));
  }
  const error = errorMessage(result);
  return error === undefined ? [el("pre", [], [text(result)])] : [el("pre", [attr("class", "pm-pre-wrap")], [text(error)]), raw()];
}

function toolResult(call: ToolCall, expanded: boolean): Html<Message>[] {
  const status = callState(call, page.sessionState());
  const receipt = computerRunId(call);
  const facts = execFacts(call);
  const body = [
    ...(expanded ? [] : [el<Message>("h3", [], [text("入力")]), toolInput(call)]),
    el<Message>("h3", [], [text("結果")]),
    el<Message>("div", [...(expanded ? [] : [id_("tool-result")]), attr("class", status === "失敗" ? "pm-callout pm-callout-danger" : "")], [
      el("p", [], [text(status === "不明" ? "不明 · " + unknownCall(call) : status)]),
      ...(facts.length ? [el<Message>("dl", [attr("class", "pm-props")], facts.map(([label, value]) =>
        el("div", [attr("class", "pm-prop")], [
          el("dt", [attr("class", "pm-prop-label")], [text(label)]),
          el("dd", [attr("class", "pm-prop-control")], [text(value)]),
        ])))] : []),
      ...operationOutput(call, facts),
    ]),
  ];
  if (receipt) body.push(expanded
    ? control("画面操作の記録を開く", () => { void navigate(["computer", receipt], "push", true); })
    : control("画面操作の記録を開く", () => openStep(trail.length, "result"), "session-open-result"));
  return body;
}

function slot(id: string): Html<Message> {
  return el("div", [attr("data-slot", id)], []);
}

function reportView(step: ReportStep): Html<Message>[] {
  return [
    reportFields(page.fleetCells(step.row)),
    ...(repairPlan()?.path ? [control("修復計画を開く", () => openStep(4, "plan"))] : []),
  ];
}

const mounted: Record<Root, string[]> = {
  computer: ["desktop-live"], sessions: ["session-conditions", "desktop-live", "desktop-actions"],
  queue: ["queue-list-content", "queue-job-content", "queue-result-content", "queue-form", "harness-queue-panel"],
  pipelines: ["pipeline-library", "pipeline-graph", "pipeline-fields"],
  browser: ["browser-library", "browser-graph", "browser-fields"],
  workflow: ["flow-graph", "flow-editor", "flow-transition-editor"],
};

function factList(facts: [string, string][]): Html<Message> {
  return el("dl", [attr("class", "pm-props")], facts.map(([label, value]) =>
    el("div", [attr("class", "pm-prop")], [
      el("dt", [attr("class", "pm-prop-label")], [text(label)]),
      el("dd", [attr("class", "pm-prop-control")], [text(value)]),
    ]),
  ));
}

function reportFields(cells: string[]): Html<Message> {
  const headings = ["依頼", "状態", "プリセット", "実行先", "モデル", "親が指定した経路", "リクエスト", "トークン", "ワーカーの最大メモリ", "ワーカーの実行時間", "引き継ぎ"];
  return el("div", [], [
    factList(headings.map((label, index) => [label, cells[index] ?? "未計測"])),
    el("p", [attr("class", "pm-hint")], [text("SSH のメモリと実行時間は接続先のワーカーで計測します。")]),
  ]);
}

function prepare(command: string): void {
  const input = element("prompt") as HTMLTextAreaElement;
  input.value = command;
  input.dispatchEvent(new Event("input"));
  input.focus();
}

type SkillsView = {
  enabled: boolean;
  reason: string | null;
  page: number;
  pages: number;
  roots: {scope: "project" | "user"; path: string; present: boolean}[];
  inspection?: {binding_sha256: string; summary: {fields: [string, string][]}};
  directory?: {server: string; uri: string; entries: [string, boolean][]};
  skills: {
    name: string; description: string; scope: "project" | "user" | "mcp"; model_invocable: boolean;
    server?: string; collision?: boolean; approval_status?: "approved_session" | "approved_persistent" | "unapproved";
    in_session: boolean; active: boolean; display_path: string; license: string | null;
    compatibility: string | null; allowed_tools: string[]; metadata: Record<string, string>;
  }[];
  diagnostics: {level: "error" | "warning"; code: string; path: string; skill: string | null; message: string}[];
};

function skillsView(data: SkillsView): Html<Message>[] {
  if (data.inspection) {
    return [factList([["SHA-256", data.inspection.binding_sha256], ...data.inspection.summary.fields])];
  }
  if (data.directory) {
    const {server, uri, entries} = data.directory;
    return [
      el("h3", [], [text(`MCP: ${server} · ${uri}`)]),
      el("ul", [], entries.map(([entry, directory]) => el("li", [], [
        text(entry),
        ...(directory
          ? [control("開く", () => void page.submit(`/skills browse ${server} ${entry}`))]
          : entry.endsWith("/SKILL.md")
            ? [control("内容を確認", () => void page.submit(`/skills inspect ${server}:${entry}`)),
               control("承認する", () => void page.submit(`/skills approve ${server}:${entry}`))]
            : []),
      ]))),
    ];
  }
  const scope = (value: "project" | "user") => value === "project" ? "プロジェクト" : "ユーザー";
  return [
    ...(!data.enabled ? [el<Message>("p", [], [text(data.reason || "スキルは無効です。")])] : []),
    ...data.skills.map(skill => {
      const approval = skill.approval_status === "approved_session" ? "承認済み・セッション"
        : skill.approval_status === "approved_persistent" ? "承認済み・保存" : "承認が必要";
      const badges = [
        skill.scope === "mcp" ? `MCP: ${skill.server} · ${approval}` : scope(skill.scope),
        ...(skill.active ? ["このセッションで有効"] : []),
        ...(skill.collision ? ["同名のスキルあり"] : []),
        ...(!skill.model_invocable ? ["手動のみ"] : []),
        ...(!skill.in_session ? ["新しいセッションで利用可"] : []),
      ];
      const facts: [string, string][] = [
        ["パス", skill.display_path],
        ...Object.entries(skill.metadata),
      ];
      if (skill.license) facts.push(["ライセンス", skill.license]);
      if (skill.compatibility) facts.push(["動作条件", skill.compatibility]);
      if (skill.allowed_tools.length) facts.push(["参考表示（権限は広がりません）", skill.allowed_tools.join(", ")]);
      return el<Message>("section", [], [
        el("h3", [], [text(skill.name)]),
        el("p", [attr("class", "skill-badges")], badges.map(label => el("span", [], [text(label)]))),
        el("p", [], [text(skill.description)]),
        factList(facts),
        control("入力欄に用意", () => prepare("/skill " + skill.name + " "), "", !data.enabled || !skill.in_session),
        ...(skill.scope === "mcp" ? [
          control("ファイルとダイジェストを確認", () => void page.submit("/skills inspect " + skill.name)),
          control("承認する", () => void page.submit("/skills approve " + skill.name)),
        ] : []),
      ]);
    }),
    ...(data.enabled && !data.skills.length ? [el<Message>("p", [], [text("スキルは見つかりませんでした。")])] : []),
    ...(data.pages > 1 ? [el<Message>("div", [attr("class", "pm-actions")], [
      control("前のページ", () => void page.submit("/skills " + (data.page - 1)), "", data.page <= 1),
      el("span", [], [text(data.page + " / " + data.pages)]),
      control("次のページ", () => void page.submit("/skills " + (data.page + 1)), "", data.page >= data.pages),
    ])] : []),
    ...(data.roots.length ? [el<Message>("section", [], [
      el("h3", [], [text("探索先")]),
      factList(data.roots.map(root => [scope(root.scope), root.path + (root.present ? "" : "（なし）")])),
    ])] : []),
    ...(data.diagnostics.length ? [el<Message>("section", [], [
      el("h3", [], [text("診断")]),
      el("ul", [], data.diagnostics.map(row => el("li", [], [
        text((row.level === "error" ? "エラー" : "警告") + " · "),
        el("code", [], [text(row.code)]),
        text(" · " + [row.path, row.skill, row.message].filter(Boolean).join(" · ")),
      ]))),
    ])] : []),
  ];
}

type McpView = {
  session: string; enabled: boolean; running: boolean; mode: string; policy: string;
  threshold: { tools: number; bytes: number };
  bytes: Record<string, number | null> | null;
  errors: string[];
  servers: {name: string; source: string; state: string; transport: string; login: string | null; approval: string | null; error: string | null;
    model_tools: number | null; app_only_tools: number | null; loaded_in_session: number | null;
    resources: boolean | null; prompts: boolean | null; active_origin: boolean | null; limited: boolean}[];
  tools: {id: string; name: string | null; server: string | null; schema_bytes: number | null; called: boolean | null}[];
  cached_tools: {server: string; name: string; schema_bytes: number}[] | null;
  notice?: string;
};

async function mcpAction(data: McpView, mode?: string): Promise<void> {
  const result = await appApi(mode ? "/api/mcp/mode" : "/api/mcp/refresh",
    mode ? {session: data.session, mode} : {session: data.session});
  if (trail[2] !== "mcp" || trail[1] !== data.session) return;
  const session = result.session ?? data.session;
  suppliedView = {kind: "mcp", session, data: result.view ? {...result.view, notice: result.notice} :
    {...data, running: !!result.started, notice: result.started ? "MCP カタログを再取得中" :
      result.error ?? "MCP の操作に失敗しました"}};
  await navigate(["sessions", session, "mcp"], session === data.session ? "replace" : "push",
    false, session !== data.session);
}

document.addEventListener("hrns-mcp-refreshed", () => {
  if (trail[2] === "mcp") void navigate(trail, "replace", false, true);
});

function mcpView(data: McpView): Html<Message>[] {
  const number = (value: number | null | undefined, unit = "") => value == null ? "不明" : value + unit;
  const available = (value: boolean | null) => value == null ? "不明" : value ? "あり" : "なし";
  const states: Record<string, string> = {ready_cached:"取得済", undiscovered:"未取得", disabled:"無効", error:"エラー"};
  const errors: Record<string, string> = {invalid_configuration:"設定を読めません", catalogue_limit:"カタログの上限に到達",
    connection_failed:"接続できません", tool_list_failed:"道具一覧を取得できません",
    origin_state_unavailable:"認可記録を読めません"};
  const modes: Record<string, string> = {adaptive:"自動", eager:"即時", deferred:"遅延", resources_only:"リソースのみ", inactive:"未使用"};
  return [
    ...(data.notice ? [el("p", [attr("role", "status")], [text(data.notice)])] : []),
    factList([["セッションのモード", modes[data.mode] ?? data.mode], ["設定", modes[data.policy] ?? data.policy],
      ["自動のしきい値", data.threshold.tools + " 件 / " + data.threshold.bytes + " B"],
      ["初回の節約", number(data.bytes?.saved_bytes, " B") + " · " + number(data.bytes?.saved_percent, "%")],
      ["全件即時", number(data.bytes?.raw_eager_tool_bytes, " B")],
      ["初回の送信", number(data.bytes?.sent_total_bytes, " B") + " · 定義 " +
        number(data.bytes?.sent_tool_bytes, " B") + " · 案内 " + number(data.bytes?.sent_prompt_bytes, " B")]]),
    ...(data.enabled ? [el("div", [attr("class", "skill-badges")], [
      control("再取得", () => void mcpAction(data), "", data.running),
      ...["adaptive", "deferred", "eager"].map(mode =>
        control(modes[mode], () => void mcpAction(data, mode), "", data.running)),
    ])] : [el("p", [], [text("有効化するには --access full --extensions +mcp_servers")])]),
    ...data.errors.map(error => el("p", [], [text(errors[error] ?? error)])),
    ...data.servers.map(row => el("section", [], [el("h3", [], [text(row.name)]),
      factList([["状態", states[row.state] ?? row.state], ["設定元", row.source ?? "不明"], ["接続", row.transport],
        ...(row.login ? [["OAuth", row.login] as [string, string]] : []),
        ...(row.approval ? [["承認", row.approval] as [string, string]] : []),
        ["道具", "モデル " + number(row.model_tools) + " · App 専用 " + number(row.app_only_tools)],
        ["リソース / プロンプト", available(row.resources) + " / " + available(row.prompts)],
        ["このセッション", number(row.loaded_in_session, " 件読込") +
          (row.active_origin == null ? " · 公開状態不明" : row.active_origin ? " · 公開済" : "")],
        ...(row.error ? [[ "エラー", errors[row.error] ?? row.error ] as [string, string]] : []),
        ...(row.limited ? [["取得範囲", "上限到達"] as [string, string]] : [])])
    ])),
    el("h3", [], [text("このセッションで読み込んだ道具")]),
    el("ul", [], data.tools.map(tool => el("li", [], [text([
      tool.called === true ? "呼出済" : tool.called == null ? "呼出不明" : data.mode === "deferred" ? "検索読込" : "公開済",
      tool.name && tool.server ? tool.server + "/" + tool.name : tool.id, number(tool.schema_bytes, " B"),
    ].join(" · "))]))),
    ...(data.cached_tools ? [el("h3", [], [text("キャッシュされた道具")]),
      el("ul", [], data.cached_tools.map(tool => el("li", [], [text(tool.server + "/" + tool.name + " · " + tool.schema_bytes + " B")])))] : []),
  ];
}

function conversationView(kind: ConversationView, value: unknown): Html<Message>[] {
  const data = value as Record<string, unknown> | undefined;
  if (data?.error) return [el("p", [], [text(String(data.error))])];
  if (kind === "mcp") return value ? mcpView(value as McpView) : [];
  if (kind === "approvals") {
    const session = trail[1];
    const records = (data?.records ?? []) as {record_id: string; scope: {kind: string};
      subject_kind: string; binding_sha256: string; summary: {title: string}}[];
    if (!records.length) return [el("p", [], [text("有効な承認はありません")])];
    return records.map(record => el("section", [], [
      el("h3", [], [text(record.summary.title)]),
      factList([["範囲", record.scope.kind === "session" ? "このセッション" : "保存済み"],
        ["対象", record.subject_kind], ["SHA-256", record.binding_sha256]]),
      control("取り消す", async () => {
        const result = await appApi("/api/approvals/revoke", {session, record_id: record.record_id});
        if (trail[1] !== session || trail[2] !== "approvals") return;
        if (result.error) suppliedView = {kind, session, data: {error:result.error}};
        await navigate(trail, "replace", false, true);
      }, "", page.readOnly()),
    ]));
  }
  if (kind === "skills") return value ? skillsView(value as SkillsView) : [];
  if (kind === "memory") {
    const page = data?.page as Record<string, unknown> | undefined;
    if (!page) return [];
    const nodes = (Array.isArray(page.nodes) ? page.nodes : []) as {id: string; source: string; summary_excerpt?: string}[];
    const next = data?.type === "map"
      ? `/memory ${data?.node ?? "-"} ${page.next_offset} ${page.generation}`
      : `/memory ${data?.mode === "search" ? "source" : data?.mode} ${data?.id} ${page.next_byte_offset}`;
    return [
      ...nodes.map(row => el("section", [], [
        el("h3", [], [text(row.id)]), el("p", [], [text(row.summary_excerpt ?? "")]),
        control("原文", () => prepare("/memory source " + row.source)),
        control("要約", () => prepare("/memory summary " + row.id)),
      ])),
      ...(typeof page.content === "string" ? [el("pre", [], [text(page.content)])] : []),
      ...(page.eof !== true ? [control("続き", () => prepare(next))] : []),
    ];
  }
  if (kind === "pipeline_report") {
    const rows = (Array.isArray(data?.steps) ? data.steps : []) as {id: string; status: string; model?: string; requests?: number; tokens?: number; estimated?: boolean}[];
    return [factList([["パス", String(data?.path ?? "")], ["状態", String(data?.status ?? "")]]),
      el("ul", [], rows.map(row => el("li", [], [text([
        row.id, row.status, row.model, row.requests == null ? "未計測" : row.requests + " 回",
        row.tokens == null ? "未計測" : (row.estimated ? "約 " : "") + tokensText(row.tokens),
      ].filter(Boolean).join(" · "))])))];
  }
  if (kind === "plan") {
    const rows = (Array.isArray(value) ? value : []) as {id: string; description: string; status: string; evidence: string}[];
    const labels: Record<string, string> = {pending:"未着手", in_progress:"進行中", done:"完了", blocked:"保留"};
    return rows.length ? [el("ol", [], rows.map(row => el("li", [], [
      text([labels[row.status], row.description, row.evidence].filter(Boolean).join(" · ")),
    ])))] : [el("p", [], [text("計画なし")])];
  }
  if (kind === "tools") {
    const rows = (Array.isArray(value) ? value : []) as {name: string; call_id?: string}[];
    // Rows without a call id are paired with the calls of the same name in order, newest rows last.
    const taken = new Set<number>();
    const paired = [...rows].reverse().map(row => {
      const found = calls.map((call, index) => ({call, index})).reverse().find(({call, index}) => !taken.has(index) &&
        (row.call_id ? call.end?.call_id === row.call_id : (call.end?.name ?? call.start.name) === row.name));
      if (found) taken.add(found.index);
      return found?.index ?? -1;
    }).reverse();
    return [el("ul", [attr("class", "pm-actions-list")], rows.map((row, position) => {
      const index = paired[position];
      if (index < 0) return el("li", [], [text(row.name)]);
      const call = calls[index];
      const status = callState(call, page.sessionState());
      return el("li", [], [el("button", [
        attr("type", "button"), attr("class", "pm-action pm-action-cells history-row" + (status === "失敗" ? " pm-action-failed" : "")),
        onClick(() => openStep(3, "c" + (index + 1))),
      ], [
        el("span", [attr("class", "pm-action-cell pm-action-status")], [text(page.markLabel(status))]),
        el("code", [attr("class", "pm-action-cell pm-action-code")], [text(row.name)]),
        el("span", [attr("class", "pm-action-cell")], [text(argumentSummary(call))]),
      ])]);
    }))];
  }
  if (kind === "diff") {
    const diff = typeof data?.diff === "string" ? data.diff : "";
    const files = Array.isArray(data?.untracked) ? data.untracked : [];
    return [
      ...diff.split(/(?=^diff --git )/m).filter(Boolean).map(part => el("section", [], [
        el("h3", [attr("class", "diff-file")], [text(part.split("\n", 1)[0].replace(/^diff --git a\/(.*) b\/\1$/, "$1").replace(/^diff --git /, ""))]),
        el("pre", [attr("class", "pm-code diff-body")], part.slice(part.indexOf("\n") + 1).split("\n")
          .filter(line => !/^(index |--- |\+\+\+ )/.test(line))
          .map(line => el<Message>("span", [attr("class", line.startsWith("+") ? "pm-code-line pm-code-add" : line.startsWith("-") ? "pm-code-line pm-code-del" :
            line.startsWith("@@") ? "pm-code-line pm-code-hunk" : "pm-code-line")], [text(line + "\n")]))),
      ])),
      ...(files.length ? [el("h3", [], [text("未追跡")]), el("ul", [], files.map(file => el("li", [], [text(String(file))])))] : []),
      ...(data?.truncated ? [el("p", [], [text("表示上限")])] : []),
    ];
  }
  const usage = data?.usage as {requests: number; tokens: number; estimated: boolean} | null;
  const limits = data?.limits as {requests: number; tokens: number} | undefined;
  return [factList([
    ["接続", String(data?.connection ?? "未設定")], ["モデル", [data?.model, data?.effort].join(":")],
    ["権限", String(data?.access ?? "")], ["確認", String(data?.policy ?? "なし")],
    ["セッション", String(data?.session ?? "")], ["状態", data?.running ? "実行中" : "待機中"],
    ["バンドル", String(data?.bundle ?? "")], ["プラグイン", Array.isArray(data?.resolved_plugins) ? data.resolved_plugins.join(" · ") : ""],
    ["文脈", typeof data?.context_remaining === "number" ? "残り " + data.context_remaining + "%" : "未計測"],
    ["キュー", data?.queue ? "接続済み" : "未接続"],
    ["リクエスト", usage ? formatNumber.format(usage.requests) : "未計測"],
    ["トークン", usage ? (usage.estimated ? "約 " : "") + page.tokenCount(usage.tokens) : "未計測"],
    ["上限", limits ? formatNumber.format(limits.requests) + " リクエスト · " + tokensText(limits.tokens) : "未計測"],
  ])];
}

function paint(): void {
  if (sessionEnded) return;
  const selectedRoot = root(trail[0]);
  if (!selectedRoot) return;
  const strip = strips[selectedRoot];
  const address = encodeTrail(trail);
  const openMenu = selectedRoot === "sessions" && strip.dataset.renderedTrail === address
    ? strip.querySelector<HTMLDetailsElement>(".session-column .pm-doc-actions[open]") : null;
  if (openMenu) {
    // Keep the actual buttons mounted while the reader is choosing an action.
    openMenu.ontoggle = () => {
      if (openMenu.open) return;
      openMenu.ontoggle = null;
      if (openMenu.isConnected && encodeTrail(trail) === address) {
        paint();
        reveal(strip, "auto");
      }
    };
    paintTranscript();
    return;
  }
  strip.dataset.renderedTrail = address;
  checkpointView = "";
  // The list of conversations is a column of its own, left of the conversation it opened. Home (an
  // empty conversation waiting for a request) stands alone.
  const sessionState = page.sessionState();
  const home = homeAlone && selectedRoot === "sessions" && trail.length === 2 && !sessionState.status.active &&
    !sessionState.events.some(event => event.type === "user");
  // Home is its own place: the brand is marked, not the セッション entry.
  homeMarked = home;
  if (selectedRoot === "sessions") {
    if (home) menu.sessions.removeAttribute("aria-current");
    else menu.sessions.setAttribute("aria-current", "page");
  }
  for (const brand of document.querySelectorAll<HTMLElement>(".pm-shell-brand, .pm-shell-bar-brand")) {
    if (home) brand.setAttribute("aria-current", "page");
    else brand.removeAttribute("aria-current");
  }
  const visibleTrail = resolve(trail).slice(home ? 2 : 1);
  if (!visibleTrail.some(({column}) => column.kind === "shot")) clearScreenshot();
  const titles: string[] = [];
  const columns = visibleTrail.map(({ column, prefix }, index) => {
    let title: string;
    let body: Html<Message>[];
    let width = "fit";
    let note = "";
    switch (column.kind) {
      case "workspace":
        return el<Message>("div", [], []);
      case "library":
        title = menu[column.editor].querySelector(".pm-nav-label")!.textContent!;
        width = "list";
        body = [slot(column.editor === "pipelines" ? "pipeline-library" : "browser-library")];
        break;
      case "document":
        const saved = !libraries[column.editor].local.has(column.code);
        const path = (element("browser-path") as HTMLInputElement).value;
        title = column.editor === "browser" ? "ブラウザ手順" + (path ? " · " + path : "")
          : saved ? column.code : "パイプラインの図";
        width = column.editor === "pipelines" && visibleTrail[index + 1]?.column.kind === "editor-step"
          ? "fit" : "wide";
        body = [slot(column.editor === "pipelines" ? "pipeline-graph" : "browser-graph")];
        break;
      case "editor-step":
        title = column.editor === "pipelines" ? "ステップ" : "操作";
        note = "選んだ項目を編集します。";
        width = "read";
        body = [slot(column.editor === "pipelines" ? "pipeline-fields" : "browser-fields")];
        const editor = column.editor === "pipelines" ? "pipeline" : "browser";
        const status = element(editor + "-status");
        body.unshift(el("p", [attr("class", "pm-compact-only editor-detail-status " + status.className), attr("data-editor", editor),
          attr("role", "status"), ...(!status.textContent ? [attr("hidden", "")] : [])], [text(status.textContent ?? "")]));
        if (column.editor === "pipelines") {
          body.push(el("ul", [id_("pipeline-checkpoints")], page.editors.pipelines.checkpoints(column.index).map(row =>
            el("li", [], [control(row.report, () => openStep(3, row.code))]),
          )));
        }
        break;
      case "checkpoint":
        title = "ステップの記録";
        checkpointView = JSON.stringify(column.row);
        body = [el("p", [], [text("ステップの記録 · " + column.row.report)]), reportFields(page.fleetCells(column.row))];
        break;
      case "workflow":
        title = "ワークフロー";
        width = "wide";
        body = [slot("flow-graph")];
        break;
      case "state":
        title = page.workflow.label(column.name);
        note = "選んだ状態と使える操作を編集します。";
        body = [slot("flow-editor"), el("ul", [id_("flow-state-transitions")],
          page.workflow.transitions().flatMap((transition, index) =>
            transition.from === column.name || transition.to === column.name
              ? [el("li", [], [control(transition.label || `${transition.from} → ${transition.to}`, () => openStep(2, "t" + (index + 1)))])]
              : [],
          ),
        )];
        break;
      case "transition":
        title = "遷移";
        note = "状態が切り替わる条件を確認します。";
        width = "wide";
        body = [slot("flow-transition-editor")];
        break;
      case "sessions":
        title = "セッション";
        width = "list";
        body = sessionList();
        break;
      case "session":
        title = column.name;
        note = sessionNote(page.sessionState());
        width = "conversation";
        // An ordinary empty slot is cleared by the renderer on every paint.
        body = [managedHost("view-session", [attr("data-slot", "view-session")], {
          mount(host) {
            const view = element("view-session");
            host.append(view);
            return () => element("trail-storage").append(view);
          },
          update() {},
        })];
        break;
      case "live":
        title = "画面操作";
        width = "read";
        body = [slot("desktop-actions"), slot("desktop-live")];
        break;
      case "conversation-view":
        title = viewTitles[column.view];
        width = "read";
        body = column.view === "conditions" ? [slot("session-conditions")] : conversationView(column.view, viewData);
        break;
      case "turn":
        title = "操作";
        note = withModel(column.session, () => operationsNote(messageUnits[column.unit - 1] ?? []).replace(/^ツール利用 /, ""));
        width = "read";
        body = withModel(column.session, () => turnOperations(column.unit, prefix.length, column.session));
        break;
      case "child": {
        const child = children.get(column.session);
        const task = child?.events.find(event => event.type === "user")?.text ?? "";
        title = "子エージェント";
        note = firstLine(task);
        width = "read";
        body = [el("div", [attr("class", "child-log"), attr("data-child", column.session), attr("data-depth", String(prefix.length))], [])];
        break;
      }
      case "agent": {
        const agent = teamAgents(page.sessionState().events).find(item => agentCode(item) === column.code);
        title = agent ? `${agent.member} · ${agent.title}` : "メンバー";
        note = agent ? `${roleLabels[agent.role] ?? agent.role} · ${agentRoute(agent)}` : "";
        width = "read";
        body = agent ? [
          el("p", [attr("class", "pm-state"), attr("data-pm-state", agent.status)], [text(agentStatus(agent))]),
          el("p", [], [text(agent.title)]),
          ...(agent.status === "running" && agent.line ? [el<Message>("pre", [attr("class", "pm-pre-wrap team-line")], [text(agent.line)])] : []),
          ...(agent.reason ? [el<Message>("p", [attr("class", "pm-error")], [text(agent.reason)])] : []),
          ...(agent.tokens_used ? [el<Message>("p", [attr("class", "pm-hint")], [text(`トークン ${page.tokenCount(agent.tokens_used)}`)])] : []),
          ...(agent.answer ? [el<Message>("pre", [attr("class", "pm-pre-wrap team-answer")], [text(agent.answer)])] : []),
        ] : [el("p", [], [text("このメンバーの記録はありません。")])];
        break;
      }
      case "call":
        title = column.call.start.name!;
        note = withModel(column.session, () => callState(column.call, page.sessionState()));
        width = "read";
        body = withModel(column.session, () => toolResult(column.call, false));
        break;
      case "call-result":
        title = "結果";
        note = "操作の入力と結果の記録を読みます。";
        body = withModel(column.session, () => toolResult(column.call, true));
        break;
      case "queue":
        width = trail.length === 1 ? "full" : "read";
        title = "キュー";
        body = [slot("queue-list-content"), el("p", [id_("queue-lookup-status"), attr("class", "pm-error"), attr("role", "status")], [text(jobError ? "結果を読み込めません: " + jobError : "")])];
        break;
      case "queue-form":
        title = column.form === "new" ? "仕事を渡す" : "エージェントを生成する";
        body = [slot(column.form === "new" ? "queue-form" : "harness-queue-panel")];
        break;
      case "fleet-report":
        title = "ステップの記録";
        body = [el("p", [], [text(column.row.report)]), reportFields(page.fleetCells(column.row))];
        break;
      case "job":
        title = column.id;
        note = page.markedStatus(job?.status);
        body = [slot("queue-job-content"), control("結果を開く", () => openStep(2, "result"), "job-open-result")];
        break;
      case "job-result":
        title = "結果";
        body = [slot("queue-result-content"),
          el("ul", [id_("queue-step-reports")], reportSteps().map(step =>
            el("li", [], [control(step.row.task, () => openStep(3, step.code))]),
          )),
          ...(reportError ? [el<Message>("p", [attr("class", "pm-error"), attr("role", "status")], [text("パイプラインの結果を読み込めません: " + reportError)])] : []),
        ];
        break;
      case "report":
        title = column.step.row.task;
        body = reportView(column.step);
        break;
      case "repair":
        title = "修復計画";
        body = [
          el("p", [id_("queue-plan-path")], [text(column.path)]),
          ...(column.sha256 ? [el<Message>("p", [], [text("SHA-256 " + column.sha256)])] : []),
          control("修復計画を開く", () => openDocument("pipelines", column.path), "queue-plan-pipeline"),
        ];
        break;
      case "runs":
        title = "画面操作の記録";
        width = "list";
        body = [slot("desktop-live"), ...runList()];
        break;
      case "run": {
        title = column.run.id;
        const codes = detail?.id === column.run.id ? steps(detail) : [];
        body = [factList([
          ["状態", computerStatus(column.run)],
          ["更新", column.run.modified_ms == null ? "記録なし" : new Date(column.run.modified_ms).toLocaleString("ja-JP")],
          ["ステップ", formatNumber.format(column.run.steps) + " ステップ"],
          ...(column.run.error ? [["サーバーの応答", column.run.error] as [string, string]] : []),
        ]), ...(codes.length ? [el("ul", [id_("computer-step")], codes.map(code =>
          el("li", [], [control(stepLabel(code), () => openStep(2, code))]),
        ))] : [el("p", [], [text(pending ? "読み込み中…" : message || "ステップの記録はありません。操作が記録されるとここに並びます。")])])];
        break;
      }
      case "step":
        title = stepLabel(column.step);
        body = detail ? stepView(detail, column.step) : [];
        break;
      case "shot":
        width = "read";
        title = "画面写真";
        note = "操作時に保存された画面写真を確認します。";
        body = detail ? screenshot(detail, column.step) : [];
        break;
    }
    const parentKind = visibleTrail[index - 1]?.column.kind;
    const parentTitle = parentKind === "session" ? "セッション" :
      parentKind === "runs" ? "画面操作の記録" : titles[index - 1];
    titles.push(title);
    const editorGraph = column.kind === "document" || column.kind === "workflow";
    const editorDetail = column.kind === "editor-step" || column.kind === "state" || column.kind === "transition";
    if (page.readOnly() && !["session", "queue", "library", "workflow"].includes(column.kind)) {
      const afterLead = column.kind === "runs" || column.kind === "sessions";
      body.splice(afterLead ? 1 : 0, 0, el("p", [attr("class", "pm-callout pm-callout-note")],
        [text("読み取り専用で起動しています")]));
    }
    const detailEditor = column.kind === "editor-step" ? (column.editor === "pipelines" ? "pipeline" : "browser") : undefined;
    const save = detailEditor ? element(detailEditor + "-save") as HTMLButtonElement : undefined;
    const dirty = detailEditor ? !element(detailEditor + "-dirty").hidden : false;
    const operation = column.kind === "live" || column.kind === "turn" || column.kind === "child" || column.kind === "call" || column.kind === "call-result" || column.kind === "conversation-view";
    return el("section", [
      attr("class", "pm-col pm-shell-page pm-strip-column" +
        (selectedRoot === "computer" ? " computer-column" : column.kind === "session" ? " session-column pm-strip-wide" :
          column.kind === "sessions" ? " sessions-list pm-strip-flush" : "") +
        (editorGraph ? " editor-graph" : editorDetail ? " editor-detail" : "") +
        (operation ? " operation-column" : column.kind === "queue" ? " queue-column pm-halves-host" : "") +
        // plggmatic's shared strip: a session and the wide views take two columns' worth.
        (width === "wide" || width === "full" ? ` ${spanTwoClass}` : "")),
      attr("data-pm-column", encodeTrail(prefix)),
      attr("data-width", width),
    ], [
      el("header", [attr("class", "pm-shell-head")], [
        el("span", [attr("class", "pm-shell-title")], [el("button", [
          attr("type", "button"), attr("class", "pm-title-button"),
          ...(selectedRoot === "computer" ? [] : [attr("aria-label", title + "の列を表示")]),
          onClick(() => { void navigate(foldTrail(trail, prefix.length), "push"); }),
        ], [text(column.kind === "session" ? page.sessionState().titles[column.name] || (page.sessionState().times[column.name] ? title : "新しいセッション") : title)]), ...(detailEditor ? [el("span", [
          attr("class", "pm-hint pm-nowrap editor-detail-dirty"), attr("data-editor", detailEditor),
          ...(dirty ? [] : [attr("hidden", "")]),
        ], [text(" ・未保存")])] : [])]),
        ...(detailEditor && save ? [el("button", [
          attr("type", "button"), attr("data-editor", detailEditor),
          attr("aria-describedby", detailEditor + "-fields-reason"),
          attr("class", "pm-btn pm-compact-only editor-detail-save" + (dirty ? " pm-btn-primary" : "")),
          ...(save.disabled ? [attr("disabled", "")] : []), onClick(() => save.click()),
        ], [text("保存")])] : []),
        ...(note ? [el<Message>("span", [attr("class", "pm-shell-note"), attr("title", note)], [text(note)])] : []),
        ...(editorDetail ? [el("button", [
          attr("type", "button"), attr("class", "pm-btn pm-compact-only graph-back"),
          onClick(() => { void navigate(foldTrail(trail, selectedRoot === "workflow" ? 1 : 2), "push"); }),
        ], [text("図に戻る")])] : index > 0 && column.kind !== "session" ? [el("button", [
          attr("type", "button"), attr("class", "pm-btn detail-back"), attr("hidden", ""),
          onClick(() => {
            if (column.kind === "live") window.hrns.desktop("back");
            else void navigate(foldTrail(trail, visibleTrail[index - 1].prefix.length), "push");
          }),
        ], [text(column.kind === "live" ? "会話に戻る" : column.kind === "document" ? "一覧に戻る" : parentTitle + "に戻る")])] : []),
        // plggmatic's column menu closes a column by pressing this fold; every column after the first has one.
        ...(index > 0 ? [el("button", [
          attr("type", "button"), attr("class", "pm-fold pm-btn-sm pm-end trail-close"), attr("aria-label", "列を閉じる"),
          onClick(() => {
            const from = column.kind === "child" ? column.from : undefined;
            if (!from) { void navigate(foldTrail(trail, visibleTrail[index - 1].prefix.length), "push"); return; }
            // Close this child only; the children beside it stay.
            const own = prefix.length - 1;
            let start = own;
            while (start > 0 && siblingChild(from, trail[start - 1])) start--;
            const open = openChildren(from.unit, from.session, start);
            void navigate(trail.slice(0, start).concat(open.filter(code => code !== trail[own])), "push");
          }),
        ], [text("閉じる")])] : []),
      ]),
      el("div", [attr("class", "pm-shell-body")], body),
    ]);
  });
  // Keep the managed composer at index 1 when the first send reveals the list.
  if (home) columns.unshift(el("div", [attr("hidden", "")], []));
  if (selectedRoot === "sessions") paintSessionList();
  // Keep the conversation and editors mounted across column updates.
  const focused = document.activeElement;
  const sessionFocus = selectedRoot === "sessions" && focused instanceof HTMLElement &&
    element("view-session").contains(focused) ? focused : null;
  if (selectedRoot === "sessions") page.saveSessionScroll();
  const parked = mounted[selectedRoot].map(element);
  if (parked.length) element("trail-storage").append(...parked);
  // The kept conversation column gains or loses its fold and note. The renderer matches by position, so it would
  // overwrite the menu plggstrap appended to that head; plggstrap appends it again on plgg:columns.
  const shape = `${home}:${!!sessionNote(page.sessionState())}`;
  if (selectedRoot === "sessions" && shape !== sessionHead) {
    sessionHead = shape;
    strip.querySelectorAll(".session-column > .pm-shell-head > :is(.pm-doc-actions, .pm-doc-close)").forEach(node => node.remove());
  }
  renderers[selectedRoot](el("div", [
    id_(selectedRoot === "computer" ? "computer-strip" : selectedRoot + "-strip"),
    attr("class", `pm-strip pm-strip-cards ${shareClass}`),
  ], [...columns, el("div", [attr("class", "pm-strip-reveal"), attr("aria-hidden", "true")], [])]));
  if (screenshotUrl) {
    const image = strip.querySelector<HTMLImageElement>("#computer-image");
    // This URL was created locally from an authenticated response, never from page data.
    if (image && image.src !== screenshotUrl) image.src = screenshotUrl;
  }
  for (const content of parked) strip.querySelector(`[data-slot="${content.id}"]`)?.append(content);
  for (const host of strip.querySelectorAll<HTMLElement>("[data-child]")) fillChild(host);
  if (selectedRoot === "sessions" && strip.contains(element("view-session"))) {
    paintTranscript(false, false);
    page.restoreSessionScroll();
    if (sessionFocus && document.activeElement !== sessionFocus && strip.contains(sessionFocus)) sessionFocus.focus({ preventScroll: true });
  }
  // plggmatic's chrome rebuilds the header breadcrumbs when the columns change.
  document.dispatchEvent(new Event("plgg:columns"));
  markMenu();
  // The conversation's own views join that column's ⋯ menu: one menu per column.
  const actions = strip.querySelector<HTMLElement>(".session-column .pm-doc-actions > div");
  if (actions && !actions.querySelector("[data-hrns-view]")) {
    for (const item of element("session-menu").querySelectorAll<HTMLButtonElement>("[data-view], #session-raw")) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.hrnsView = item.dataset.view ?? "raw";
      button.setAttribute("role", "menuitem");
      button.textContent = item.id === "session-raw" ? "内部の記録を表示・隠す" : item.textContent;
      button.onclick = () => { (actions.closest("details") as HTMLDetailsElement | null)?.removeAttribute("open"); item.click(); };
      actions.append(button);
    }
  }
}

async function openDocument(editor: Editor, path: string, explicit = false): Promise<void> {
  if (!path || page.editors[editor].busy()) return;
  const current = revision;
  const library = libraries[editor];
  const listed = await page.editors[editor].list();
  if (current !== revision) return;
  library.listed = listed;
  // An explicitly entered path can exceed the server's list limit. Its local
  // code never conveys that path to an address opened in a fresh page.
  let code = path;
  if (!listed.includes(path)) {
    code = [...library.local].find(([, value]) => value === path)?.[0] ?? "local-" + ++transient;
    library.local.set(code, path);
  }
  const adapter = page.editors[editor];
  if (explicit && library.active === code && trail[0] === editor && trail[1] === code) {
    if (adapter.retain() && !window.confirm("未保存の変更を破棄して、保存したファイルを開き直しますか。")) return;
    const install = await adapter.read(path);
    if (current !== revision || !install || adapter.busy()) return;
    install();
  }
  await navigate([editor, code], "push");
}

window.hrns = {
  desktop(action) {
    const current = page.sessionState().current;
    if (pending || trail[0] !== "sessions" || trail[1] !== current) return false;
    if (composing && action === "auto") return false;
    if (action === "back" || action === "end") {
      if (!liveSession) return false;
      liveBack = true;
      if (composing) return true;
    } else {
      if (action === "auto" && (trail[2] && !liveSession || workspace.hasAttribute("data-pm-shell-open") ||
          strips.sessions.querySelector("details[open].pm-doc-actions") || !element("session-menu").hidden)) return false;
      liveBack = action === "auto" && document.activeElement === element("prompt");
      liveSession = current;
      if (trail[2] !== "live") {
        void navigate(["sessions", current, "live"], "replace");
        return true;
      }
    }
    reveal(strips.sessions);
    return true;
  },
  takeAppContext,
  // The page's own controls move between trails (Use in Session, Save and run, queue a pipeline).
  // Returning to セッション from a control goes back to the conversation, not to the list alone.
  openRoot(code) {
    if (code === "sessions") { homeAlone = false; void navigate(["sessions", page.sessionState().current], "push"); }
    else menu[code].click();
  },
  openConversationView(kind, data) {
    suppliedView = {kind, session: page.sessionState().current, data};
    openStep(2, kind);
  },
  refreshDiff() {
    if (trail[0] === "sessions" && trail[2] === "diff") void navigate(trail, "replace");
  },
  chooseSession() {
    if (narrow.matches) setDrawer(true);
    else if (compact) element("menu-toggle").click();
    element("sidebar-conversations").querySelector<HTMLElement>("li [aria-current], li button, #new")?.focus();
  },
  openNewSession(name) {
    draftSessions.add(name);
    void navigate(["sessions", name], "push", false, true).then(() => element("prompt").focus());
  },
  openEditor: (editor, path) => { void openDocument(editor, path, true); },
  newEditor(editor) {
    const adapter = page.editors[editor];
    if (adapter.busy()) return;
    keepDraft(editor);
    const code = "draft-" + ++transient;
    libraries[editor].local.set(code, "");
    libraries[editor].active = code;
    adapter.create();
    void navigate([editor, code], "push");
  },
  refreshEditor: editor => { void navigate(trail[0] === editor ? trail : [editor], "replace", true); },
  editorStep(editor, step, transition) {
    if (trail[0] !== editor) return;
    if (editor === "workflow") {
      const next = typeof step === "string" ? [editor, step] : [editor];
      if (transition !== undefined) next.push("t" + (transition + 1));
      void navigate(next, "push");
    } else if (trail[1] && typeof step === "number") {
      void navigate(step < 0 ? [editor, trail[1]] : [editor, trail[1], "s" + (step + 1)], "push");
    }
  },
  editorCheckpoint(report) {
    if (trail[0] !== "pipelines" || !trail[1]) return;
    const index = page.editors.pipelines.index();
    const next = index >= 0 ? ["pipelines", trail[1], "s" + (index + 1)] : ["pipelines", trail[1]];
    const checkpoint = page.editors.pipelines.checkpoints(index).find(row => row.report === report);
    if (checkpoint) next.push(checkpoint.code);
    void navigate(next, "push");
  },
  editorChanged(editor) {
    if (pending || trail[0] !== editor) return;
    const valid = settledTrail(resolve(trail));
    const leaf = resolve(valid).at(-1)?.column;
    if (editor === "pipelines" && valid.length === trail.length &&
        (leaf?.kind === "checkpoint" ? JSON.stringify(leaf.row) : "") === checkpointView) {
      // The checkpoint list is updated independently of the mounted editor.
      const list = document.getElementById("pipeline-checkpoints");
      if (leaf?.kind !== "editor-step" || !list) return;
      const reports = page.editors.pipelines.checkpoints(leaf.index).map(row => row.report);
      if (JSON.stringify(reports) === JSON.stringify([...list.children].map(child => child.textContent))) return;
    }
    trail = valid;
    if (editor === "workflow") {
      workflowTrail = valid;
      const state = resolve(valid)[2]?.column;
      const transition = resolve(valid)[3]?.column;
      page.workflow.select(state?.kind === "state" ? state.name : undefined,
        transition?.kind === "transition" ? transition.index : null);
    } else {
      libraries.pipelines.last = valid;
    }
    writeAddress(valid, "replace");
    paint();
    reveal(strips[editor], "auto");
  },
  editorSaved(editor, path) {
    const library = libraries[editor];
    const previous = library.active;
    if (!previous || previous === path) return;
    library.local.set(previous, path);
    void page.editors[editor].list().then(listed => {
      library.listed = listed;
      if (library.active !== previous || !listed.includes(path)) return;
      library.active = path;
      if (library.last?.[1] === previous) library.last = [editor, path, ...library.last.slice(2)];
      if (trail[0] === editor && trail[1] === previous) {
        trail = [editor, path, ...trail.slice(2)];
        writeAddress(trail, "replace");
        if (!pending) paint();
      }
    });
  },
  openSession: name => { void navigate(["sessions", name], "push"); },
  openQueueForm: form => { void navigate(["queue", form], "push"); },
  openFleetReport: (path, step) => { void navigate(["queue", fleetCode(path, step)], "push"); },
  openJob: (id, result = true) => navigate(result || queueForm(id) ? ["queue", id, "result"] : ["queue", id], "push"),
  async refreshJob() {
    if (pending || trail[0] !== "queue" || !job?.id) return;
    const id = job.id;
    const current = revision;
    const [result, fleet] = await Promise.all([
      page.readJob(id),
      trail.length >= 3 ? page.readFleet() : undefined,
    ]);
    if (current !== revision) return;
    if (result.id !== id) {
      page.paintQueueResult(id, result, renderMarkdown);
      return;
    }
    const before = JSON.stringify([job.repair_plans, reportSteps(), reportError]);
    job = result;
    if (fleet) {
      if (fleet.rows) reports = fleet.rows;
      reportError = fleet.error ?? "";
    }
    page.paintQueueResult(id, job, renderMarkdown);
    if (before !== JSON.stringify([job.repair_plans, reportSteps(), reportError])) {
      trail = settledTrail(resolve(trail));
      writeAddress(trail, "replace");
      paint();
      reveal(strips.queue, "auto");
    }
  },
  openRepair: () => openStep(3, "plan"),
};

let sessionFrame = "";
function sessionNote(state: SessionState): string {
  if (isActiveSession(state)) return "実行中";
  const run = recordedRuns.at(-1);
  if (run?.exit?.interrupted || state.status.session === state.current && state.status.interrupted) return "取消";
  if (run?.exit?.exit_code || run?.exit?.exit_signal || run?.done?.status === "failed" ||
      state.status.session === state.current && state.status.exit_code) return "失敗";
  if (run?.done && (!run.done.status || ["answered", "completed"].includes(run.done.status))) {
    // The conversation's operations, not only those of its last run.
    const counts = recordedRuns.map(each => operationCounts(each, state));
    return completeNote(counts.reduce((sum, [n]) => sum + n, 0), counts.reduce((sum, [, f]) => sum + f, 0));
  }
  if (run?.done?.status === "queued" || run?.queued && !run.exit) return "キューに引き継ぎました";
  if (run?.done || run?.exit || run?.start)
    return "不明 · 結果を確認できていません。実行の記録を確認してください。";
  return "まだ実行していません";
}
document.addEventListener("hrns-sessions-updated", () => {
  const state = page.sessionState();
  if (shownEvents !== state.events || shownLength !== state.events.length) readSessionState();
  const note = sessionNote(state);
  if (!isActiveSession(state) && state.times[state.current] != null)
    sessionNotes.set(state.current, {modified: state.times[state.current], label: note});
  if (pending || trail[0] !== "sessions") { paintSessionList(); return; }
  const selectedCall = calls[Number(trail[2]?.slice(1)) - 1];
  const team = trail.some(code => /^a[0-9]+-[0-9]+$/.test(code)) ? teamAgents(state.events) : [];
  const frame = JSON.stringify([state.names, state.times, note, selectedCall?.end,
    selectedCall && callState(selectedCall, state), team]);
  if (composing) { paintTranscript(); return; }
  if (sessionFrame !== frame) {
    sessionFrame = frame;
    paint();
    reveal(strips.sessions, "auto");
  } else paintTranscript();
});

for (const code of Object.keys(menu)) {
  const selectedRoot = root(code);
  if (!selectedRoot) continue;
  const link = menu[selectedRoot] as HTMLAnchorElement;
  link.href = trailAddress([selectedRoot]).href;
  link.onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (workspace.hasAttribute("data-pm-shell-open")) setDrawer(false);
    const next = selectedRoot === "workflow" ? workflowTrail
      : selectedRoot === "pipelines" || selectedRoot === "browser" ? libraries[selectedRoot].last ?? [selectedRoot]
      : selectedRoot === "sessions" ? ["sessions"]
      : [selectedRoot];
    const queueAlreadyOpen = selectedRoot === "queue" && !strips.queue.hidden;
    void navigate(next, "push", selectedRoot === "computer");
    if (queueAlreadyOpen) page.openQueue();
  };
}

for (const brand of document.querySelectorAll<HTMLAnchorElement>(".pm-shell-brand, .pm-shell-bar-brand")) {
  brand.href = trailAddress(["sessions", page.sessionState().current]).href;
  brand.onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    void goHome();
  };
}

// Home is an empty conversation waiting for a request. From a conversation that already has one,
// going home starts a new conversation; while a run is active it only returns to the conversation.
// Home stands alone when reached from the brand or by opening the page; the セッション menu entry always shows
// the list of conversations beside the conversation.
let homeAlone = true;
menu.sessions.addEventListener("click", () => { homeAlone = false; }, true);
// 新しいセッション in the list: the empty conversation opens beside the list (a new one when the current has a request).
async function openNewConversation(): Promise<void> {
  if (workspace.hasAttribute("data-pm-shell-open")) setDrawer(false);
  homeAlone = false;
  const state = page.sessionState();
  if (state.events.some(event => event.type === "user") && !state.status.active) await page.submit("/new");
  homeAlone = false;
  await navigate(["sessions", page.sessionState().current], "push", true, true);
}

async function goHome(): Promise<void> {
  if (workspace.hasAttribute("data-pm-shell-open")) setDrawer(false);
  homeAlone = true;
  const state = page.sessionState();
  const started = state.events.some(event => event.type === "user");
  if (started && !state.status.active) await page.submit("/new");
  homeAlone = true;
  await navigate(["sessions", page.sessionState().current], "push", true);
}

let landed = false;
function restore(): void {
  const next = readAddress();
  const current = page.sessionState().current;
  const first = !landed;
  landed = true;
  if (!root(next[0])) {
    // Opening the page without an address lands on home, not in the middle of the last conversation.
    void navigate(["sessions", current], "replace", false, true).then(() => {
      // Only when nothing else has been opened meanwhile, and only when there is a conversation to leave.
      const state = page.sessionState();
      if (first && !root(next[0]) && trail[0] === "sessions" && trail.length === 2 && !state.status.active &&
          state.events.some(event => event.type === "user")) void page.submit("/new");
    });
  } else void navigate(next, "replace");
}

window.addEventListener("popstate", restore);
void page.aboutReady().then(restore);


// MCP Apps (SEP-1865): a tool's interactive view, in an iframe of its own opaque origin (sandbox
// without allow-same-origin) under the view's CSP. The view talks JSON-RPC over postMessage; its
// tools/call and resources/read go to the server that provided it, through hrns.
type AppRecord = {server: string; tool: string; ui?: {csp?: Record<string, string[]>; prefersBorder?: boolean};
  input: unknown; result: unknown; calls: boolean; view_ticket: string; error?: string};
const appFrames = new Map<string, HTMLElement>();
/** App attachments awaiting the next ordinary message for this session. */
type AppContext = {id: string; text: string; structuredContent?: unknown};
type PendingAppContext = {item: AppContext; label: string};
const appContext = new Map<string, Map<string, PendingAppContext>>();
function takeAppContext(session: string) {
  const pending = appContext.get(session);
  const entries = [...(pending?.values() ?? [])];
  return {
    items: entries.map(entry => entry.item),
    labels: entries.map(entry => entry.label),
    clear(id?: string) {
      if (!pending || appContext.get(session) !== pending) return;
      for (const entry of entries) {
        const key = entry.item.id;
        if ((id === undefined || id === key) && pending.get(key) === entry) pending.delete(key);
      }
      if (pending.size === 0) appContext.delete(session);
      window.dispatchEvent(new Event("hrns:app-context-changed"));
    },
  };
}

function queueAppContext(session: string, item: AppContext, label: string) {
  let pending = appContext.get(session);
  if (!pending) {
    if (appContext.size >= 16) {
      const oldest = appContext.keys().next().value;
      if (oldest !== undefined) appContext.delete(oldest);
    }
    pending = new Map();
    appContext.set(session, pending);
  }
  if (!pending.has(item.id) && pending.size >= 4) {
    const oldest = pending.keys().next().value;
    if (oldest !== undefined) pending.delete(oldest);
  }
  pending.set(item.id, {item, label});
  window.dispatchEvent(new Event("hrns:app-context-changed"));
}

function appApi(path: string, body?: unknown): Promise<any> {
  let encoded: string | undefined;
  try {
    encoded = body === undefined ? undefined : JSON.stringify(body);
  } catch {
    return Promise.resolve({error: "MCP App request must be JSON-serializable."});
  }
  return hrnsAuth.request(path, encoded === undefined ? {}
    : {method: "POST", headers: {"Content-Type": "application/json"}, body: encoded})
    .then(response => response.json()).catch(() => ({error: "hrns に接続できません。"}));
}

function mcpAppFrame(id: string): HTMLElement {
  const kept = appFrames.get(id);
  if (kept && (!kept.dataset.viewExpires || Number(kept.dataset.viewExpires) > Date.now())) return kept;
  const box = node("section", undefined, "mcp-app pm-embed");
  box.dataset.mcpApp = id;
  const status = node("p", "MCP アプリを読み込んでいます…", "pm-hint pm-embed-note");
  box.append(status);
  appFrames.set(id, box);
  const session = page.sessionState().current;
  const query = new URLSearchParams({id, session});
  void appApi("/api/mcp-app?" + query).then((app: AppRecord) => {
    if (app.error) { status.textContent = "MCP アプリを表示できません: " + app.error; return; }
    status.textContent = `${app.server} · ${app.tool}`;
    const frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "allow-scripts allow-forms");
    frame.title = `${app.server} の ${app.tool} の画面`;
    frame.className = app.ui?.prefersBorder === false ? "pm-embed-frame pm-embed-bare" : "pm-embed-frame";
    // Served by hrns under the view's own CSP, without the page's capability in its address.
    query.set("v", app.view_ticket);
    box.dataset.viewExpires = String(Date.now() + 290_000);
    frame.src = "/mcp-app?" + query;
    frame.referrerPolicy = "no-referrer";
    box.append(frame);
    bridgeApp(id, session, app, frame);
  });
  return box;
}

function bridgeApp(id: string, session: string, app: AppRecord, frame: HTMLIFrameElement): void {
  // Leaving the page tears the view down (ui/resource-teardown), so it can save what it holds.
  window.addEventListener("pagehide", () => post({id: "teardown-" + id, method: "ui/resource-teardown", params: {reason: "page closed"}}));
  const post = (message: object) => frame.contentWindow?.postMessage({jsonrpc: "2.0", ...message}, "*");
  const reply = (requestId: unknown, result?: unknown, error?: string) =>
    post(error === undefined ? {id: requestId, result: result ?? {}} : {id: requestId, error: {code: -32000, message: error}});
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  window.addEventListener("message", async (message: MessageEvent) => {
    if (message.source !== frame.contentWindow || !message.data || message.data.jsonrpc !== "2.0") return;
    const {id: requestId, method, params} = message.data as {id?: unknown; method?: string; params?: any};
    switch (method) {
      case "ui/initialize":
        reply(requestId, {protocolVersion: "2026-01-26", hostInfo: {name: "hrns", version: "0.1.0"},
          hostCapabilities: {openLinks: {}, serverTools: app.calls ? {} : undefined, serverResources: app.calls ? {} : undefined, logging: {}},
          hostContext: {theme: dark ? "dark" : "light", displayMode: "inline", availableDisplayModes: ["inline", "fullscreen"],
            locale: navigator.language, platform: matchMedia("(pointer: coarse)").matches ? "mobile" : "web",
            toolInfo: {tool: {name: app.tool}}}});
        break;
      // Redrawing the conversation moves the frame, which reloads the view: each load is a new view,
      // so each one gets the input and the result.
      case "ui/notifications/initialized":
        post({method: "ui/notifications/tool-input", params: {arguments: app.input ?? {}}});
        post({method: "ui/notifications/tool-result", params: app.result ?? {}});
        break;
      case "ui/request-display-mode": {
        const mode = params?.mode === "fullscreen" ? "fullscreen" : "inline";
        const box = frame.closest(".mcp-app");
        box?.classList.toggle("pm-embed-full", mode === "fullscreen");
        document.body.classList.toggle("pm-embed-open", mode === "fullscreen");
        box?.querySelector(".pm-embed-close")?.remove();
        if (box && mode === "fullscreen") {
          // The person can always leave fullscreen; the view hears that it is inline again.
          const close = node("button", "全画面を閉じる", "pm-btn pm-embed-close");
          close.type = "button";
          close.onclick = () => {
            box.classList.remove("pm-embed-full"); close.remove();
            document.body.classList.remove("pm-embed-open");
            post({method: "ui/notifications/host-context-changed", params: {displayMode: "inline"}});
          };
          box.prepend(close);
        }
        reply(requestId, {mode});
        break;
      }
      case "ui/notifications/size-changed":
        if (typeof params?.height === "number") frame.style.height = Math.min(Math.max(params.height, 60), 2000) + "px";
        break;
      case "ui/open-link":
        if (typeof params?.url === "string" && /^https?:\/\//.test(params.url)) { window.open(params.url, "_blank", "noopener,noreferrer"); reply(requestId); }
        else reply(requestId, undefined, "only http(s) links open");
        break;
      case "ui/update-model-context":
      case "ui/message": {
        const said = typeof params?.content === "string" ? params.content
          : typeof params?.content?.text === "string" ? params.content.text
          : Array.isArray(params?.content) ? params.content.flatMap((c: any) => typeof c?.text === "string" ? [c.text] : []).join("\n") : "";
        if ((!said && method === "ui/message") || page.sessionState().current !== session) {
          reply(requestId, undefined, "nothing to send");
          break;
        }
        const item = {id, text: said.slice(0, 4000), structuredContent: params?.structuredContent};
        const result = await appApi("/api/mcp-app/context", {session, ...item});
        if (!result.error) queueAppContext(session, item, `${app.server} · ${app.tool}`);
        reply(requestId, undefined, result.error);
        break;
      }
      case "tools/call": case "resources/read": {
        if (!app.calls) { reply(requestId, undefined, "this hrns does not let apps call their server"); break; }
        const result = method === "tools/call"
          ? await appApi("/api/mcp-app/call", {id, session, name: params?.name, arguments: params?.arguments ?? {}})
          : await appApi("/api/mcp-app/read", {id, session, uri: params?.uri});
        if (result?.error && !result.content && !result.contents) reply(requestId, undefined, String(result.error));
        else reply(requestId, result);
        break;
      }
      case "ping": reply(requestId); break;
      case "notifications/message": break;
      default:
        if (requestId !== undefined) post({id: requestId, error: {code: -32601, message: "not supported by hrns: " + method}});
    }
  });
}
