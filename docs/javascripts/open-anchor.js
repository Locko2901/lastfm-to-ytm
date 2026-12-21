// A link to a setting (from the dashboard's "More in the docs") can point into a collapsed block
// ("??? note"): open the blocks around the target, and bring its row into the middle of the window,
// clear of the header.
function openAnchorTarget() {
  const id = decodeURIComponent(window.location.hash.slice(1));
  const target = id && document.getElementById(id);
  if (!target) return;
  for (let block = target.closest("details"); block; block = block.parentElement && block.parentElement.closest("details")) {
    block.open = true;
  }
  (target.closest("tr") || target).scrollIntoView({ block: "center" });
}

window.addEventListener("hashchange", openAnchorTarget);
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", openAnchorTarget);
else openAnchorTarget();
