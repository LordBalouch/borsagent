// Runs before the page paints, so a saved or system theme never flashes the other one.
(function () {
  var saved = null;
  try { saved = localStorage.getItem("tema"); } catch (e) { /* private mode */ }
  // ?tema=lys or ?tema=mork in the address wins, so a link can show one theme.
  var asked = (location.search.match(/[?&]tema=(lys|mork|system)/) || [])[1];
  var pick = asked || saved;
  var choice = pick === "mork" || pick === "system" ? pick : "lys";
  var dark = choice === "mork" || (choice === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
  document.documentElement.setAttribute("data-tema-valg", choice);
})();
