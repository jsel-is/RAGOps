import { h } from "./dom.js";

const SECTIONS = new Set(["Summary", "Evidence", "Likely causes", "Recommended next checks", "Uncertainty"]);

/** Show `text in backticks` as code. */
const withCode = (text) => text.split(/`([^`\n]+)`/).map((part, index) => (index % 2 ? h("code", {}, part) : part));

export function renderAnswer(text) {
  return text.split("\n\n").flatMap((block) => {
    const [first, ...rest] = block.split("\n");
    if (!SECTIONS.has(first)) return [h("p", {}, block)];
    const bullets = rest.filter((line) => line.startsWith("- "));
    return [
      h("h4", {}, first),
      bullets.length === rest.length && rest.length
        ? h("ul", {}, bullets.map((line) => h("li", {}, withCode(line.slice(2)))))
        : h("p", {}, withCode(rest.join("\n"))),
    ];
  });
}
