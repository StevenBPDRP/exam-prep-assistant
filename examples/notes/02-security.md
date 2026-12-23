# Security and trust boundaries

## Default mode

The local service listens only on the loopback interface. Study notes and question banks remain on the machine.

## LAN mode

`--lan` binds the service to `0.0.0.0` so a phone on the same network can open the mobile layout. There is no login screen or user isolation. Use this mode only on a trusted private network and never expose the port to the public internet.

## Imported content

Question text is rendered as plain text with local math rendering. Notebook HTML is sanitized in the browser, and the server sends a restrictive Content Security Policy.
