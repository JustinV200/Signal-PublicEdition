/* dom.js: tiny DOM helpers shared by every chamber view file.
   All text goes in through textContent here, so transcript text (written by
   models and by the owner) can never become markup. */
(function (C) {
  "use strict";

  /** Find an element by id. Throws if the shell is missing it. */
  function byId(id) {
    const node = document.getElementById(id);
    if (!node) throw new Error("chamber.html is missing #" + id);
    return node;
  }

  /** Create <tag class="className"> holding `text` as plain text (both optional). */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  /** Replace everything inside `node` with the given children (nulls skipped). */
  function fill(node, children) {
    node.replaceChildren(...children.filter(Boolean));
    return node;
  }

  /** Show or hide a node with the `hidden` attribute. */
  function show(node, isVisible) {
    node.hidden = !isVisible;
  }

  /** Restart a CSS animation class on a node (remove, reflow, add). */
  function replay(node, className) {
    node.classList.remove(className);
    void node.offsetWidth; // forces a reflow so the animation starts over
    node.classList.add(className);
  }

  C.dom = { byId, el, fill, show, replay };
})(window.Chamber = window.Chamber || {});
