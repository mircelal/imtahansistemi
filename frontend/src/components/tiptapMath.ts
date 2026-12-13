import { Node, mergeAttributes } from "@tiptap/core";
import katex from "katex";

export type MathAttrs = {
  tex: string;
  display: boolean;
};

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    mathFormula: {
      insertMath: (attrs: MathAttrs) => ReturnType;
    };
  }
}

export const MathFormula = Node.create({
  name: "mathFormula",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      tex: { default: "" },
      display: { default: false }
    };
  },

  parseHTML() {
    return [
      {
        tag: "span[data-tex]",
        getAttrs: (el) => {
          if (!(el instanceof HTMLElement)) return false;
          return { tex: el.getAttribute("data-tex") || "", display: false };
        }
      },
      {
        tag: "span[data-tex-display]",
        getAttrs: (el) => {
          if (!(el instanceof HTMLElement)) return false;
          return { tex: el.getAttribute("data-tex-display") || "", display: true };
        }
      }
    ];
  },

  renderHTML({ node }) {
    const tex = String(node.attrs.tex || "");
    const display = Boolean(node.attrs.display);
    if (display) {
      return ["span", mergeAttributes({ "data-tex-display": tex, class: "math-formula math-display" })];
    }
    return ["span", mergeAttributes({ "data-tex": tex, class: "math-formula math-inline" })];
  },

  addNodeView() {
    return ({ node }) => {
      const dom = document.createElement("span");
      dom.className = node.attrs.display ? "math-formula math-display" : "math-formula math-inline";
      const tex = String(node.attrs.tex || "");
      try {
        katex.render(tex, dom, {
          throwOnError: false,
          displayMode: Boolean(node.attrs.display)
        });
      } catch {
        dom.textContent = tex;
      }
      return { dom };
    };
  },

  addCommands() {
    return {
      insertMath:
        (attrs: MathAttrs) =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: { tex: attrs.tex, display: attrs.display }
          })
    };
  }
});
