# Themes, colors, and icons

## Default style

When the user does not specify a style, use `--preset blue-white` with primary
color `#1657c8`: white cards, light gray-blue surfaces, thin borders, flat blue
buttons, and no gradients.

The app intentionally uses flat color blocks. Theme values are CSS variables in
`web/theme.css`; `web/style.css` consumes them.

## Presets

| Preset | Primary | Mode |
|---|---|---|
| `blue-white` | `#1657c8` | light |
| `scholar-green` | `#1f6b4f` | light |
| `amber-warm` | `#b45309` | light |
| `violet` | `#6d28d9` | light |
| `slate` | `#35506b` | light |
| `ink-night` | `#4c8dff` | dark |

## Mapping user descriptions

- Quiet / academic / eye-friendly → `scholar-green`
- Warm / energetic / sprint → `amber-warm`
- Technical / dark → `ink-night`
- Formal / business → `slate`
- Explicit hex color → `--brand "#rrggbb"`
- Per-variable override → `--colors-json '{"blue":"#...","canvas":"#..."}'`

`apply_theme.py` derives flat tonal variants from the primary color. Overrides are
validated and reject CSS-breaking characters.

## Icons

Order of preference:

1. User-provided logo → `scaffold.py --logo /path/logo.png`
2. No logo → ask once; if the user does not supply one, continue with `--mark random`
3. Explicit mark → `bars`, `book`, `check`, `grid`, `stack`, or `target`

Supported conversions use `sips` (macOS), ImageMagick, or FFmpeg when available;
otherwise the script falls back to its pure-Python geometric icon. Outputs:

- `icon.png` (1024 px) and `icon-64.png` … `icon-512.png`
- `icon.icns` for macOS
- `icon.ico` for Windows
- `favicon.svg`

For logo inputs, the script now writes all PNG sizes before creating `.icns` and
`.ico` files.
