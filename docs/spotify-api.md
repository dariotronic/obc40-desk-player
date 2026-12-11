# Spotify Web API: rules for this project

Rules for anyone changing how Desk Player talks to Spotify, people and coding assistants alike. They adapt Spotify's own guidance for Web API apps to this project.

## Endpoints

- The source of truth is the [Spotify OpenAPI schema](https://developer.spotify.com/reference/web-api/open-api-schema.yaml). Check every path, parameter, limit and field name there. Do not guess.
- Do not use endpoints or fields marked `deprecated`. In particular:
  - playlist contents: `GET /playlists/{id}/items`, not `/playlists/{id}/tracks`; read each entry's `item`, not `track`;
  - saving and removing items (tracks, albums, playlists, artists): `PUT` / `DELETE /me/library?uris=…`, and `GET /me/library/contains` to check. The type-specific `PUT`/`DELETE` on `me/tracks`, `me/albums` and `me/following` are deprecated;
  - reading the library still uses `GET me/tracks`, `me/albums`, `me/playlists` and `me/following`: `/me/library` has no listing endpoint.
- Respect the `limit` maximum of each endpoint. Some are lower than you might expect: `search` and `artists/{id}/albums` allow 10, most lists allow 50. A value over the maximum returns 400.
- Follow the `next` links for pagination and keep a cap on the number of pages.

## Authorization

- Authorization Code with PKCE only. No client secret anywhere. Never the Implicit Grant.
- Redirect URI: `http://127.0.0.1:8888/callback`. Never `localhost`, never wildcards.
- Scopes: only those a feature actually uses (`SCOPES` in `desk-player`). Every scope must have a caller. A token keeps the scopes it was issued with, so adding one means the user has to sign in again. Desk Player saves the granted scopes (`scope` in `auth.json`) at every token refresh; when some are missing it hides the features that need them and asks the user to sign in again (`Auth.missing_scopes`).
- Tokens live in `~/.config/desk-player/auth.json` (mode 600, folder 700). Save the new refresh token whenever Spotify returns one. If the refresh token is rejected (`invalid_grant`), sign out and show the login screen.

## Rate limits

- On HTTP 429, wait for the number of seconds in `Retry-After`. If the header is missing, back off exponentially with jitter (1, 2, 4 … up to 60 s). `Spotify.call` does this; while it waits, every call fails at once with no network request.
- Never retry in a tight loop. Polling must stay adaptive: 2 s while playing, 5 s when paused, 15 s after 10 minutes idle, and none while the window is minimised or the app is rate limited.
- Do not fetch the same data twice for one screen: share results (see `recent_items`).
- Anything that runs on its own (player polling, page rebuilds, scrolling) must remember failures. A request that failed must not be sent again on the next poll. In 0.1.0 a playlist name that returned 404 was asked for every 2 s, and Spotify blocked the app for 22 hours. Examples: `_ctx_fail` (a context that fails waits 6 hours), `like_fail` (the ♥ state waits 5 minutes), and Liked Songs paging, which stops on an empty page.
- Paging moves on by the items Spotify returned, not by the items kept after filtering.
- Lookups that are not needed for the screen to work have their own budget: names and covers for the history get at most 10 requests a minute.
- Safety limit: `Spotify.call` sends at most 120 requests a minute. Above that it stops as if it had received a 429 and says so. Normal use stays far below that.
- Requests that follow typing wait until typing stops: search starts 0.7 s after the last letter.

## Errors

- 401: refresh the token once and retry. If it fails again, the user has to sign in again. A token refreshed less than a minute ago is not refreshed again.
- 403, 404, 400: show Spotify's `error.message`, or a clearer Italian text for known cases (`NO_ACTIVE_DEVICE`, `PREMIUM_REQUIRED`, playlists of other users).
- 429: one message per wait, not one per tap.

## Design

Desk Player follows part of Spotify's [Design Guidelines](https://developer.spotify.com/documentation/design):

- covers are shown whole: never cropped, nothing drawn on top of them (card buttons sit below), corners rounded by 4 px (8 px on large covers);
- playback buttons that Spotify disallows at the moment (`actions.disallows` in `GET me/player`) are disabled;
- the like action says "Aggiunto a / Rimosso da Brani che ti piacciono".

By the maintainer's choice, Desk Player keeps the heart icon, a draggable seek bar, the accent colour taken from the cover and full-length lists, and shows no Spotify logo or "Listen on Spotify" links.

## Spotify Developer Terms

- Read the [Developer Terms](https://developer.spotify.com/terms) before adding features.
- Keep Spotify content only as long as needed for immediate use: in memory, with an expiry (lists 30 minutes). Write nothing from Spotify to disk except the login and the user's preferences, such as the last device and the view settings.
- Attribute content to Spotify following the [Design Guidelines](https://developer.spotify.com/documentation/design).
- Never use Spotify data to train machine learning models.
