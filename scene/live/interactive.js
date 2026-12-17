// Opt-in interactive layer, loaded only with ?interactive=1 (player.html does a dynamic import; flag off = this file is never fetched).
// Placeholder: the clock zoom and the pluggable time source (docs: Future in web-player.md) come later and live here, so the wallpaper path stays untouched.
export function init(api) { document.body.dataset.interactive = 1; return api; }
