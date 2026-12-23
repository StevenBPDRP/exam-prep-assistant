# Mobile-first layout

`web/mobile.css` applies only when `<html data-layout="mobile">`.
`scaffold.py --layout mobile` sets that attribute and records the layout in
`config.json`.

## Design goals

The mobile mode is designed for one-handed, portrait use rather than shrinking
the desktop three-column layout.

| Dimension | Desktop | Mobile |
|---|---|---|
| Layout | three-column workspace | single column, question first |
| Filters | persistent left rail | collapsible 52 px status strip |
| Navigation | top tabs | fixed bottom tab bar |
| Question text | 18 px | 17 px (16 px at ≤360 px) |
| Touch targets | 36 px | ≥44 px |
| Answer sheet | centered dialog | fullscreen sheet |
| Inputs | 13 px | 16 px to prevent iOS focus zoom |

## Implementation notes

- Bottom navigation uses `env(safe-area-inset-bottom)` and reserves page padding.
- `viewport-fit=cover` allows edge-to-edge layout on notched screens.
- Activity cards stretch to the full rail width on mobile.
- Answer-sheet cells are at least 44 px tall and switch to four columns below
  360 px.
- All colors come from `theme.css`, so light/dark presets work without a separate
  mobile palette.

## Acceptance checklist

Check widths 360, 390, and 430 px in a browser device emulator:

1. Bottom navigation does not cover the final option or Next button.
2. Long explanations scroll; KaTeX display math does not overflow horizontally.
3. Answer-sheet cells remain tappable and are not squeezed.
4. Drawers can be opened and closed without being hidden behind bottom navigation.
5. Landscape remains readable with no desktop double-column breakage.
6. Inputs do not trigger iOS zoom.
7. Text contrast remains readable in dark mode.
8. The filter strip matches the question card width when expanded.

## LAN access mode

To open the app on a real phone:

```bash
python3 scripts/scaffold.py --dest "/path/app" --name "Example Exam" \
  --layout mobile --lan
```

The service listens on `0.0.0.0`; the launcher prints the local-network URL. Keep
the computer awake, put both devices on the same trusted Wi-Fi, and allow the
port in the local firewall if prompted.

> LAN mode has no login, authentication, or user isolation. Treat everyone on that
> network as able to read the question bank and notes and change study state.
> Never expose the port to the public internet.

## Mini-program boundary

This project produces a responsive web app, not a WXML/WXSS mini-program. A
WeChat mini-program `web-view` requires HTTPS and a registered, configured domain;
`127.0.0.1` and private LAN IP addresses cannot be used as an online mini-program
origin. Do not claim to generate or publish a mini-program package.
