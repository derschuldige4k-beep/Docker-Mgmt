// Gespeichertes Design sofort setzen, damit die Seite nicht kurz im falschen Look aufblitzt.
(function () {
  try {
    var t = localStorage.getItem("dfm-theme");
    if (["aero", "skeuo", "metro", "glass"].indexOf(t) !== -1) document.documentElement.dataset.theme = t;
  } catch (e) { /* z. B. privater Modus */ }
})();
