"""Small pieces shared by the original page (update.py) and the new version (beta_page.py):
the 原版／新版 switch, and the 「已看過」 record kept in the reader's own browser."""

SWITCH_CSS = """
.verswitch{display:inline-flex;flex:none;border:1px solid var(--vs-line);border-radius:999px;overflow:hidden;font-size:12.5px;font-weight:700;background:var(--vs-bg)}
.verswitch a,.verswitch b{display:inline-flex;align-items:center;min-height:36px;padding:0 13px;text-decoration:none;color:var(--text);font-weight:700}
.verswitch b{background:var(--vs-on);color:#fff}
"""


def version_switch(current, href):
    """current: 'old' or 'new'; href: the same district (or its news) in the other version."""
    if current == "old":
        inner = f'<b aria-current="page">原版</b><a href="{href}">新版</a>'
    else:
        inner = f'<a href="{href}">原版</a><b aria-current="page">新版</b>'
    return f'<div class="verswitch" role="group" aria-label="切換原版或新版">{inner}</div>'


# Both versions are on one origin, so a story opened in one is also marked as read in the other.
# Storage can be blocked (private mode); then nothing is remembered and the page still works.
READ_JS = """
const NewsRead = (function () {
  const KEY = "newsRead", KEEP_MS = 45 * 86400000;
  let mem = {};
  try { mem = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) {}
  if (typeof mem !== "object" || Array.isArray(mem)) mem = {};
  Object.keys(mem).forEach(k => { if (!(Date.now() - mem[k] < KEEP_MS)) delete mem[k]; });
  function save() { try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch (e) {} }
  return {
    has: k => Object.prototype.hasOwnProperty.call(mem, k),
    add: keys => { keys.forEach(k => { mem[k] = Date.now(); }); save(); },
    clear: () => { mem = {}; save(); },
    size: () => Object.keys(mem).length,
    // Opening a story only dims it; it moves into the fold on the next visit, so the list never jumps.
    watch: sel => {
      const on = e => {
        const a = e.target.closest(sel);
        if (!a || (e.type === "auxclick" && e.button !== 1)) return;
        NewsRead.add([a.dataset.k]);
        document.querySelectorAll(sel).forEach(x => { if (x.dataset.k === a.dataset.k) x.classList.add("is-read"); });
      };
      document.addEventListener("click", on);
      document.addEventListener("auxclick", on);
    }
  };
})();
"""
