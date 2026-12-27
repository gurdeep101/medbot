# Access from family phones (step 7)

The app moves from the laptop to a small server that is always on. The family reaches it over a private network. **Nobody writes login code.** Tables: `007_access.sql`. Code: `access.py`.

## The design

```
phone -> Tailscale (private network, HTTPS) -> Tailscale Serve on the server -> medbot on 127.0.0.1
```

- The app still listens only on 127.0.0.1. The server has no open port on the internet.
- Tailscale Serve adds the header `Tailscale-User-Login` with the person's sign-in, and removes any that a visitor sends. The app reads it and decides what the person may open.
- **Never use Tailscale Funnel.** It makes the app public, and has no sign-in header.

| Choice | Why not |
|---|---|
| Own login page | Passwords, resets and attacks on a public page with medical records, kept up by one person |
| The laptop as the server | It sleeps, travels and gets lost: the emergency this is for |
| A small computer at home | Works and costs nothing each month, but fails with power or internet at home. Possible later: only the machine changes. |

What it needs: a free Tailscale account for the family (check that all users fit in the free plan), made with a private e-mail address and not a company one, and a small Linux server in an Indian region with 1 GB of memory. **OPEN: Gurdeep chooses the provider and approves the monthly cost.**

## Settings

`MEDBOT_FAMILY_HOST` is the server's name in the private network, such as `medbot.something.ts.net`. Not set: the app works as on the laptop, and none of this applies. Set:

- Only that host name is accepted.
- A form post must come from `https://` and that name. The app sees `http` behind Serve, so use the setting and not the request.
- Every request needs a known sign-in. **Without the header the answer is 403, also from the server itself.**
- `Cache-Control: no-store` on everything except the emergency screen and `/offline.js`.

## Roles

| Role | May open |
|---|---|
| `manage` | everything |
| `view` | the first page; for listed people: their page, facts, current list, history, emergency screen, `/medicines?person=ID`, their papers |
| `emergency` | the first page; for listed people: the emergency screen |

- **Anything not in this table answers 403**, also a page that is added later. Do it in one place, before the routes.
- `view` and `emergency` can change nothing. Their pages show no forms, and their first page names only their people.
- A sign-in is compared without case.
- `GET /access`, `POST /access` (`login`, `role`, `person_id` several times), `POST /access/remove` (`login`): managers only. One manager always stays.
- The first manager is added on the server: `medbot access add EMAIL --role manage`.
- Every visit is logged with time, sign-in, path and answer, also a refused one. A path has only numbers. Never log a form.

## Without a connection

An emergency can happen without signal. `/offline.js` is a service worker that keeps **only the last emergency screen of each person** on the phone. It asks the server first and uses the copy only if that fails. A 403 deletes the copy. The screen shows the time it was made (`data-made`).

So a phone that is lost can show that screen. Every family phone needs a screen lock. This is the only JavaScript in the app.

## Move to the server

1. `medbot backup` on the laptop.
2. Stop the app. Copy the data folder to the server over Tailscale SSH. Compare the SHA-256 of every file.
3. Start the app on the server and check the emergency screens.
4. Put a file named `MOVED` in the laptop's data folder. **The app refuses to start there.** Two copies that both change cannot be joined again.

## Server rules

- Ubuntu LTS with automatic security updates. An own user for the app. `systemd` starts it after a restart.
- The API key is in a file that only this user can read. Set a monthly spending limit for the key.
- After Tailscale SSH works, close every incoming port at the provider, SSH too.
- **Turn off key expiry in Tailscale for the server and the family phones.** Otherwise a phone is signed out after some months and nobody notices until the emergency.
- Two-step sign-in on every family e-mail account that is used here.
- A daily copy of the database on the server with SQLite's own backup call, seven kept. **Every week the laptop fetches a copy and runs `medbot backup`.** `hdiutil` exists only on the Mac.
- A free uptime check from inside the network, or a weekly look, so that a stopped server is noticed.

## Hands-on check, before anyone relies on it

1. A family phone opens the emergency screen over mobile data.
2. The same in flight mode. The old copy is shown with its time.
3. A phone that is not in the private network cannot reach the address at all.
4. An `emergency` user cannot open another page by typing its address.
5. Take a photo of a made-up paper on an iPhone and upload it as a manager.
6. Switch the server off and on. The app comes back without help.
7. Restore the weekly backup on the laptop in a new folder.
8. **Ask each adult whose records are here if they agree to who can see them.**

Someone who did not build it should review `access.py` and the server before real records are moved.

**Tests:** `test_17_access.py`. The service worker, the network and the server are not covered by tests.

CLAUDE.md rule 8 changes when this step starts, not before.
