const maxLength = 200_000;
const maxBlocks = 5_000;
const maxDepth = 32;

function element<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

const emphasis = new Map<string, "strong" | "em" | "s">([["**", "strong"], ["*", "em"], ["~~", "s"]]);

// Index delimiter runs once so unmatched openers cannot repeatedly scan the rest of the text.
function inline(parent: HTMLElement, source: string): void {
  const tokens = [...source.matchAll(/\\[^\r\n]?| +|\r?\n|`+|\*+|~+|[<>\[\]()]/g)];
  const next = new Map<string, number>();
  const match = tokens.map((): number | undefined => undefined);
  const destinations = new Map<number, { url: string; end: number }>();
  const closer = new Map([["<", ">"], ["[", "]"], ["(", ")"]]);
  for (let i = tokens.length - 1; i >= 0; i--) {
    const [value] = tokens[i];
    match[i] = next.get(closer.get(value) ?? value);
    if (value === "(") {
      const end = next.get(")");
      // Simple link destinations have no nested parentheses or whitespace.
      if (end !== undefined && end < (next.get("(") ?? tokens.length)) {
        const url = source.slice(tokens[i].index + 1, tokens[end].index);
        if (!/[\s()]/.test(url)) destinations.set(i, { url, end });
      }
    }
    // Only delimiters can be looked up. Avoid retaining whitespace runs as keys.
    if (/^[`*~>\]()]/.test(value)) next.set(value, i);
  }

  function appendText(target: HTMLElement, start: number, end: number): void {
    if (start < end) target.append(element("span", source.slice(start, end)));
  }

  function render(target: HTMLElement, from: number, to: number, start: number, end: number, depth: number): void {
    let cursor = start;
    for (let i = from; i < to; i++) {
      const { 0: value, index: at } = tokens[i];
      if (at < cursor) continue;
      const after = at + value.length;
      const closing = match[i];
      const tag = emphasis.get(value);
      let child: HTMLElement | undefined;
      let consumed = after;
      if ((value === "\\" || /^ {2}/.test(value)) && /^\r?\n/.test(source.slice(after, after + 2))) {
        child = element("br");
        consumed += source[after] === "\r" ? 2 : 1;
      } else if (value.startsWith("\\") && /^[!-\/:-@\[-`{-~]$/.test(value[1])) {
        child = element("span", value[1]);
      } else if (closing !== undefined && closing < to) {
        const closeAt = tokens[closing].index;
        consumed = closeAt + tokens[closing][0].length;
        if (value === "<") {
          child = element("span", source.slice(at, consumed));
        } else if (value.startsWith("`")) {
          const code = source.slice(after, closeAt).replace(/\r?\n/g, " ");
          child = element("code", /^ .* $/.test(code) && /[^ ]/.test(code) ? code.slice(1, -1) : code);
        } else if (tag && depth < maxDepth && !/\s/.test(source[after]) && !/\s/.test(source[closeAt - 1])) {
          child = element(tag);
          render(child, i + 1, closing, after, closeAt, depth + 1);
        } else if (value === "[" && tokens[closing + 1]?.index === consumed && tokens[closing + 1][0] === "(") {
          const destination = destinations.get(closing + 1);
          if (destination && destination.end < to) {
            consumed = tokens[destination.end].index + 1;
            if (at > cursor && source[at - 1] === "!") {
              appendText(target, cursor, at - 1);
              target.append(element("span", source.slice(at - 1, consumed)));
              cursor = consumed;
              i = destination.end;
              continue;
            }
            child = element("span");
            const address = element("code", destination.url);
            address.className = "markdown-url";
            child.append(element("span", source.slice(after, closeAt) + " "), address);
          }
        }
      }
      if (!child) continue;
      appendText(target, cursor, at);
      target.append(child);
      cursor = consumed;
      while (i + 1 < to && tokens[i + 1].index < cursor) i++;
    }
    appendText(target, cursor, end);
  }
  render(parent, 0, tokens.length, 0, source.length, 0);
}

const fence = /^ {0,3}(`{3,}|~{3,})(.*)$/;
const heading = /^ {0,3}(#{1,4})(?:[ \t]+|$)(.*)$/;
const htmlLine = /^ {0,3}<(?:\/?[A-Za-z][\w:-]*(?=[\s>]|\/>|$)|[!?])/;
const quote = /^ {0,3}>[ \t]?/;
const listItem = /^([ \t]*)([-+*]|\d{1,9}[.)])(?:[ \t]+|$)(.*)$/;
const alignment = /^:?-+:?$/;

function thematicBreak(line: string): boolean {
  return /^ {0,3}[*_-]/.test(line) && /^(?:\*{3,}|-{3,}|_{3,})$/.test(line.replace(/[ \t]/g, ""));
}

function cells(line: string): string[] | undefined {
  const parts = line.trim().split(/(?<!\\)\|/);
  if (parts.length < 2) return;
  if (parts[0] === "") parts.shift();
  if (parts.at(-1) === "") parts.pop();
  return parts.map(part => part.trim().replace(/\\\|/g, "|"));
}

export function renderMarkdown(source: string): HTMLElement {
  const result = element("div");
  result.className = "pm-prose";
  const plain = (long: boolean) => {
    const text = element("div", source);
    text.className = "pm-pre-wrap markdown-plain";
    result.replaceChildren(text);
    if (long) {
      const note = element("p", "長いため整形せずに表示しています");
      note.className = "pm-hint";
      result.prepend(note);
    }
  };
  if (source.length > maxLength) {
    plain(true);
    return result;
  }

  let count = 0;
  const blockLimit = new Error();
  function block<K extends keyof HTMLElementTagNameMap>(tag: K): HTMLElementTagNameMap[K] {
    if (++count > maxBlocks) throw blockLimit;
    return element(tag);
  }

  function render(parent: HTMLElement, raw: string[], depth: number): void {
    const lines = raw.map(line => line.replace(/\r$/, ""));
    const startsBlock = (line: string) => fence.test(line) || heading.test(line) ||
      thematicBreak(line) || htmlLine.test(line) || (depth < maxDepth && quote.test(line)) || listItem.test(line);
    const tableAt = (i: number) => {
      if (!lines[i + 1]?.includes("-") || !lines[i + 1].includes("|")) return;
      const align = cells(lines[i + 1]);
      if (!align?.length || !align.every(cell => alignment.test(cell))) return;
      const header = cells(lines[i]);
      if (header?.length === align.length) return { header, align };
    };

    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const opening = fence.exec(line);
      const title = heading.exec(line);
      if (!line.trim()) {
        i++;
      } else if (opening) {
        const [marker, info] = [opening[1], opening[2].trim()];
        const start = ++i;
        while (i < raw.length) {
          const closing = fence.exec(lines[i]);
          if (closing && closing[1][0] === marker[0] && closing[1].length >= marker.length && !closing[2].trim()) break;
          i++;
        }
        const code = raw.slice(start, i).join("\n") + (i < raw.length && i > start ? "\n" : "");
        const figure = block("figure");
        if (info) figure.append(element("figcaption", info));
        const pre = element("pre");
        pre.append(element("code", code));
        figure.append(pre);
        parent.append(figure);
        i++;
      } else if (htmlLine.test(line)) {
        const p = block("p");
        p.textContent = line;
        parent.append(p);
        i++;
      } else if (title) {
        const h = block(title[1].length === 1 ? "h3" : "h4");
        inline(h, title[2]);
        parent.append(h);
        i++;
      } else if (thematicBreak(line)) {
        parent.append(block("hr"));
        i++;
      } else if (depth < maxDepth && quote.test(line)) {
        const quoted: string[] = [];
        while (i < lines.length && quote.test(lines[i])) quoted.push(raw[i++].replace(quote, ""));
        const container = block("blockquote");
        render(container, quoted, depth + 1);
        parent.append(container);
      } else if (listItem.test(line)) {
        const stack: { indent: number; list: HTMLOListElement | HTMLUListElement; item: HTMLLIElement }[] = [];
        while (i < lines.length && !thematicBreak(lines[i])) {
          const item = listItem.exec(lines[i]);
          if (!item) break;
          const indent = item[1].replace(/\t/g, "    ").length;
          const tag = /^\d/.test(item[2]) ? "ol" : "ul";
          while (stack.length && stack.at(-1)!.indent > indent) stack.pop();
          if (stack.at(-1)?.indent === indent && stack.at(-1)?.list.localName !== tag) stack.pop();
          let level = stack.at(-1);
          const li = block("li");
          if (level?.indent !== indent) {
            const list = block(tag);
            if (tag === "ol") (list as HTMLOListElement).start = Number.parseInt(item[2], 10);
            (level?.item ?? parent).append(list);
            level = { indent, list, item: li };
            stack.push(level);
          }
          level.item = li;
          level.list.append(li);
          inline(li, item[3]);
          i++;
        }
      } else {
        const table = tableAt(i);
        if (table) {
          const container = element("div");
          container.className = "pm-prose-table";
          const grid = block("table");
          const head = element("thead");
          const body = element("tbody");
          const row = (values: string[], tag: "th" | "td") => {
            const tr = block("tr");
            for (const [index, value] of values.entries()) {
              const cell = element(tag);
              const align = table.align[index];
              if (align?.endsWith(":")) cell.style.textAlign = align.startsWith(":") ? "center" : "right";
              inline(cell, value);
              tr.append(cell);
            }
            return tr;
          };
          head.append(row(table.header, "th"));
          i += 2;
          while (i < lines.length && lines[i].trim() && !startsBlock(lines[i])) {
            const values = cells(lines[i]);
            if (!values?.length) break;
            body.append(row(values, "td"));
            i++;
          }
          grid.append(head, body);
          container.append(grid);
          parent.append(container);
        } else {
          const start = i++;
          while (i < lines.length && lines[i].trim() && !startsBlock(lines[i]) && !tableAt(i)) i++;
          const p = block("p");
          inline(p, lines.slice(start, i).join("\n"));
          parent.append(p);
        }
      }
    }
  }

  try {
    render(result, source.split("\n"), 0);
  } catch (error) {
    plain(error === blockLimit);
  }
  return result;
}
