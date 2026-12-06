# Decisions

## (a) Questions and assumptions

The brief leaves some rules open. These are the assumptions I made, with the reasoning.

| Question | Assumption |
| --- | --- |
| How many seats can one booking have? | Up to **10**. Stops one person from emptying a show by mistake; easy to change (`MAX_SEATS_PER_BOOKING`). |
| Until when can a user book or cancel? | Until the **show start time**. After that both are refused. |
| Can a user cancel only some seats of a booking? | No. Cancellation is for the whole booking. Partial cancellation would need a separate flow. |
| How is the user identified without login? | By **phone number**, normalised so `+91 98765-43210` and `+919876543210` match. Cancelling requires the booking and the matching phone. There is no OTP, so anyone who knows a phone number can see its bookings (accepted, because authentication is out of scope). |
| When are name and phone asked? | At **checkout**, after the seats are held. Seats are held first so the user isn't typing details while someone else takes the seats. |
| What do other users see for seats in someone's checkout? | **"On hold"** (not selectable). They become available again when the hold expires or is released. |
| Can two shows overlap in one theatre? | No. A theatre has one screen, so a show needs a **duration** (not in the brief, added) to detect overlaps. Back-to-back shows are allowed. |
| Can admins create shows in the past? | No. |
| Can admins create theatres or edit/delete shows? | Not in this version. Theatres and layouts come from seed data; the brief only asks for creating shows. |
| Time zones? | Stored in **UTC** (`timestamptz`), shown in the browser's local time. Seed show times are picked as Indian times (10:00, 14:00, 18:30 IST). |
| How "live" must the seat map be? | It refreshes every 5 seconds. A seat can look free for up to 5 s after someone takes it; the server is the final judge, and the UI explains the conflict (see edge cases). |

## (b) Database schema

```
theatres       id, name (unique), location
seats          id, theatre_id → theatres, row_label, seat_number
               UNIQUE (theatre_id, row_label, seat_number)
shows          id, theatre_id → theatres, movie_name, start_time timestamptz, duration_minutes, created_at
               INDEX (theatre_id, start_time), CHECK duration_minutes > 0
bookings       id UUID, show_id → shows, status, customer_name, phone,
               created_at, expires_at, confirmed_at, cancelled_at
               CHECK status IN (HELD, CONFIRMED, CANCELLED, EXPIRED)
               CHECK a CONFIRMED booking has a name and phone
               INDEX (phone), INDEX (status, expires_at), INDEX (show_id)
booking_seats  id, booking_id → bookings, show_id → shows, seat_id → seats, is_active
               UNIQUE (show_id, seat_id) WHERE is_active      ← the key constraint
               INDEX (booking_id)
```

Why this shape:

- **Seats are real rows**, not just "rows × columns" numbers on the theatre. Each theatre can have any layout, a booking can point at real seat ids with foreign keys, and the seat map is one query.
- **A booking is a header with seat lines** (`bookings` + `booking_seats`), so one booking holds several seats and is confirmed or cancelled as one unit.
- **One status column covers the whole lifecycle**: `HELD → CONFIRMED → CANCELLED`, or `HELD → EXPIRED`. A hold is just a booking that isn't confirmed yet, so there is no separate holds table and no copying data on confirm.
- **The partial unique index is what prevents double booking.** `booking_seats` copies `show_id` from its booking on purpose. Postgres can't enforce uniqueness across two tables, but with `show_id` on the row it can enforce "a seat is active at most once per show". Cancelled and expired rows are set to `is_active = false`, which frees the seat but keeps the history.
- **Booking ids are UUIDs**, because the checkout URL contains the id and a counting number would let anyone guess other people's holds.
- Statuses are a `VARCHAR` with a `CHECK` rather than a Postgres enum, which is simpler to change.
- Tables are created by SQLAlchemy `create_all` on startup instead of a migration tool. That is enough for a fresh database every time; a real project would use Alembic (see section d).

## (c) Edge cases and how each is handled

### Concurrency (the core problem)

Two layers protect against double booking:

1. **Row lock per show.** `hold_seats()` starts with `SELECT ... FROM shows WHERE id = ? FOR UPDATE`. Two hold requests for the same show run one after the other, so the "are these seats free?" check is always correct and the loser gets a precise message ("Sorry, A3 was just taken"). Requests for different shows don't block each other.
2. **Partial unique index** `UNIQUE (show_id, seat_id) WHERE is_active`. Even if the lock were removed or a future code path skipped the check, the database refuses the second insert. The code catches the `IntegrityError`, rolls back and returns **409**.

The other state changes (confirm, cancel, release) lock the booking row (`FOR UPDATE`), so a hold expiring at the same moment as a confirm can't corrupt it: one runs first and the other sees the result.

Tested in `tests/test_booking.py`: 20 threads hold the same seat at once and exactly 1 succeeds; 27 threads request overlapping pairs of seats and no seat ends up held twice.

### All edge cases

| # | Edge case | Handling | Status |
| --- | --- | --- | --- |
| 1 | Two users book the same seat at the same moment | Show row lock + unique index, one wins | 409 for the other |
| 2 | Seat taken between viewing the map and pressing Continue | Server rejects with the seat labels; the UI reloads the map and removes the taken seats from the selection, keeping the rest | 409 |
| 3 | Someone takes a seat you have selected but not submitted | The 5-second refresh notices, removes it from your selection and tells you | (UI) |
| 4 | Hold expires (5 min) before Confirm | Confirm refused, seats released; the UI timer shows the expired screen with "Select seats again" | 410 |
| 5 | Expired holds blocking seats | Every request that reads or changes availability first marks expired holds `EXPIRED` and frees their seats, so nothing waits on a background job | n/a |
| 6 | Double-click / retry on Confirm | Confirm is idempotent: an already confirmed booking is returned again. The button is also disabled while submitting | 200 |
| 7 | User leaves checkout ("Change seats" or the browser Back button) | The tab remembers its own hold (sessionStorage), releases it on return (`DELETE /api/holds/{id}`) and re-selects the same seats so they can be edited. Without login the server can't know which held seats are "mine" | 204 |
| 8 | Confirming a hold that was released | Refused | 409 |
| 9 | Booking a show that has started | Refused; the seat page shows "Booking is closed" | 409 |
| 10 | Show starts while the user is in checkout | Confirm refused | 409 |
| 11 | Cancelling twice | Refused | 409 |
| 12 | Cancelling after the show started | Refused; the UI hides the Cancel button | 409 |
| 13 | Cancelling with the wrong phone | Same message as "not found", so it doesn't reveal that the booking exists | 404 |
| 14 | Cancelled seats | Set inactive, immediately bookable again | n/a |
| 15 | No seats selected / same seat twice / more than 10 seats | Validation error; the UI also limits to 10 | 422 |
| 16 | Seat id from another theatre, or not existing | Refused | 400 |
| 17 | Unknown theatre / show / booking id, or malformed UUID | Not found / validation error | 404 / 422 |
| 18 | Invalid phone or empty name | Validation error with a readable message | 422 |
| 19 | Admin creates overlapping shows in one theatre | Refused with the name of the clashing show. Theatre row is locked so two admins can't race | 409 |
| 20 | Admin creates a show in the past or without a time zone | Refused | 422 |
| 21 | Sold-out show | Shown as "Sold out" in the list and with a message on the seat map | n/a |
| 22 | Backend unreachable | UI shows "Can't reach the server" instead of failing silently | n/a |
| 23 | Page refresh during checkout | Checkout state is loaded from the server, and the timer uses the server's "seconds left", so it is right even if the browser clock is off | n/a |

## (d) What is incomplete, known issues, and what I'd do with more time

- **No real-time updates.** The seat map polls every 5 s. WebSockets or Server-Sent Events would update instantly. Correctness doesn't depend on this, only how quickly users notice changes.
- **Hold abuse.** Nothing stops one person from repeatedly holding all seats for 5 minutes. With more time: limit active holds per client and add rate limiting.
- **Phone lookup has no verification** (no OTP), so bookings are visible to anyone who knows the number. Acceptable without authentication, but not for production.
- **Expired holds are released lazily** on the next request for that show, not by a timer. Seats are never wrongly blocked, but the row in the database says `HELD` until someone looks at the show. A periodic cleanup job would keep the data tidier.
- **No migrations tool.** `create_all` only creates missing tables; changing a column later needs Alembic.
- **Admin is basic:** create shows only. No editing or deleting shows (that would need a rule for existing bookings), and no theatre or layout editor.
- **Row labels are single letters**, so layouts are limited to 26 rows.
- **Seed times assume Indian time** for choosing nice show times.
- **The per-show lock serialises holds for one show.** Fine at this scale (each hold takes milliseconds). At much larger scale I would rely on the unique index alone and skip the lock.
- **No frontend tests.** Backend booking logic is tested; the UI was tested by hand and with a scripted browser run.

## (e) How I used AI

<!-- Rewrite this section in your own words before submitting, and keep only what is true for you. -->

I used Claude (Claude Code) to scaffold the project, write first drafts of the backend, frontend and Docker setup, and draft this document. I reviewed every file, ran the test suite and clicked through every flow in the browser, and I can explain each piece.

Things the AI got wrong that were caught and fixed:

1. **Hold-expiry race that could leave seats blocked forever.** The first version released expired holds by deactivating seats with one query (`... WHERE booking is HELD and expired`) and then marking the bookings `EXPIRED` with a second, separate query. A hold that expired between the two statements would be marked `EXPIRED` while its seats stayed active, so nobody could book them again. Fixed by expiring the bookings first with `UPDATE ... RETURNING id` and then freeing exactly those ids (`release_expired_holds` in `services.py`).
2. **Seat map cut off on phones.** The seat grid was centred with flexbox inside a scrollable box. On a narrow screen the left side (row labels and seat 1) was clipped and could not be scrolled to. Found by checking a mobile screenshot; fixed by centring with `margin: auto` on a `max-content` block and using smaller seats on small screens.
3. **Cancel used the wrong phone number.** On "My bookings", Cancel sent whatever was currently typed in the search box, not the number the list was loaded for. Editing the box and then cancelling would fail with a confusing "not found". Fixed by remembering the searched number.
4. **Checkout flashed "Your hold expired".** For one render, the countdown was 0 before the timer started, so the expired screen appeared briefly. Fixed by setting the initial seconds from the server response.
5. **Duplicate messages** when losing a seat race (an error and a warning saying the same thing). Fixed so only one clear message shows.
