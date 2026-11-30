# navwatch project site

Static site for [navwatch](https://github.com/ayatfakhry/navwatch). No build step.

- `index.html`: the page
- `assets/style.css`, `assets/app.js`: style and interactive parts (table filters, charts, maps)
- `assets/data.js`: the numbers, generated from `events_2024.csv`, `events_2025_uncorrected.csv`, `history_by_generation.csv` and `user_impact_cairo.csv`, plus the Natural Earth 1:110m land outline
- `assets/map_*.webp`, `assets/bar_*.webp`: panels and colour scales from `results/user_impact_map.png`

To publish on GitHub Pages, put these files in a `docs/` folder (or a `gh-pages` branch) and enable Pages for that folder in the repository settings.
