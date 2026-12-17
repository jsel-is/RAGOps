// Small DOM helpers. Text is always set as text, never parsed as HTML, because
// questions, answers and document names are untrusted.

const SVG = "http://www.w3.org/2000/svg";

function fill(element, attributes, children) {
  for (const [name, value] of Object.entries(attributes)) {
    if (value === false || value == null) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat().filter((child) => child != null && child !== false));
  return element;
}

export const h = (tag, attributes = {}, ...children) => fill(document.createElement(tag), attributes, children);
export const s = (tag, attributes = {}, ...children) =>
  fill(document.createElementNS(SVG, tag), attributes, children);

export const status = ({ label, status: kind, icon }) =>
  h("span", { class: `status ${kind}` }, h("span", { class: "icon", "aria-hidden": "true" }, icon), label);

const tooltip = () => document.getElementById("tooltip");

function showTooltip(target, title, lines) {
  const tip = tooltip();
  tip.replaceChildren(h("strong", {}, title), ...lines.map((line) => h("div", {}, line)));
  tip.hidden = false;
  const box = target.getBoundingClientRect();
  const left = Math.min(Math.max(8, box.left + box.width / 2 - tip.offsetWidth / 2), innerWidth - tip.offsetWidth - 8);
  const above = box.top - tip.offsetHeight - 8;
  tip.style.left = `${left}px`;
  tip.style.top = `${above > 8 ? above : box.bottom + 8}px`;
}

/** Attributes that give a mark a tooltip on hover and on keyboard focus. */
export function tip(title, ...lines) {
  const show = (event) => showTooltip(event.currentTarget, title, lines);
  const hide = () => (tooltip().hidden = true);
  return {
    tabindex: 0,
    role: "img",
    "aria-label": [title, ...lines].join(", "),
    onpointerenter: show,
    onpointerleave: hide,
    onfocus: show,
    onblur: hide,
  };
}
