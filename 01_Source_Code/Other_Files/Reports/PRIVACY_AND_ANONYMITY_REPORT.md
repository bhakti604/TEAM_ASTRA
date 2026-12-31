# Privacy and Anonymity Report

30 December 2026. Local version, not deployed.

A citizen now chooses how to report: normally, confidentially or anonymously. Personal details are hidden by the server, before anything reaches an officer's browser.

## The three modes

| | Normal | Confidential | Anonymous |
|---|---|---|---|
| Account needed | Yes | Yes | No |
| Name and number | Linked to the account, not shown to officers | Encrypted, stored apart from the complaint | Never asked for, never stored |
| Who can open the identity | Permitted officers | Permitted officers, with a written reason | Nobody: there is nothing to open |
| Follow the complaint | Account | Account | Private code |
| Photos | Time and position used to check the work | Officers get a cleaned copy; the original is encrypted | Time and position are removed and not kept |
| Kept on the phone | Unsent text, for poor connections | Nothing | Nothing |

### Anonymous reporting

- Start at `/private`, from the landing page or from "Anonymous" on the complaint page. A signed-in person is not linked to the complaint.
- The citizen gets a private code of 30 characters (150 random bits). It is shown once. The server keeps only a SHA-256 check value.
- The code travels in a request header. It is never in the address, a cookie or browser storage. Closing the page forgets it.
- Each complaint has its own code, so two complaints by one person are not linked.
- With the code the citizen can follow the complaint, exchange messages with officers, add photos, confirm the repair or reopen the case. The complaint number alone opens nothing.
- A lost code cannot be replaced. The page says so before the code is accepted. Work on the complaint continues.
- An unsent anonymous draft is deleted after 24 hours.

### Confidential reporting: who can open an identity

All four conditions must be met:

1. The officer has a personal permission, given by an administrator. Administrators cannot hold it or give it to themselves.
2. The officer is responsible for that complaint.
3. The officer picks a purpose and writes a reason.
4. The opening is recorded before anything is shown. The record cannot be changed or deleted through the application, and the citizen sees that it happened.

## Sensitive complaints

The server recognises these subjects in Marathi, Hindi and English and protects the draft at once: women's safety, sexual harassment, domestic violence, child safety, workplace harassment, corruption, bribery, whistleblowing, threats, intimidation, discrimination and private medical matters.

- The citizen can continue confidentially or make the complaint anonymous with one press.
- A person always reviews it. The AI cannot close or reject it. Emergency numbers 112, 181 and 1098 are shown.
- It goes to a specialist department: child safety to D018; harassment, domestic violence and workplace harassment to D017; medical matters to D004; corruption, whistleblowing and discrimination to D020; intimidation to D016.
- It is never grouped automatically with other complaints and never appears in a public notice.

## Personal details in text

The server hides names, phone numbers (also in Devanagari digits), email, house numbers and home addresses, Aadhaar, PAN, voter ID, licence, passport and ration card numbers, bank accounts, IFSC, UPI and dates of birth. Village, road and landmark names stay, because the work cannot be done without them.

This covers officer pages, search, similar cases, summaries, tasks, work orders, messages, maps, the audit log, AI traces and live updates. Complaints that are private or about a sensitive subject are processed by the offline rules only, so their text does not go to an outside AI service. Voice input is off for them for the same reason.

"Leave quickly" clears the page at once, opens a weather search and signs the account out.

## What the system cannot hide

**This is not absolute anonymity.**

- The phone or internet company can see that the website was opened. A hosting company may log network addresses. The application uses the address only to limit repeated attempts and does not store it with a complaint.
- What a person writes, or what a photo shows, can reveal who they are.
- The website stays in the browser history. On a shared phone, use a private window.
- With few users, the time of a complaint can hint at who sent it.
- Hiding names works by rules. A rare name without a title or a phrase such as "my name is" can be missed.
- Sensitive subjects are also found by rules. If one is missed, the citizen can still choose the mode.
- If a citizen speaks a sensitive complaint in normal mode, the speech service hears it before the text can be recognised as sensitive.
- Somebody with the server's files and its key could decrypt confidential identities. On a server, keep `IDENTITY_KEY` away from the database backup. If the key is lost, those identities cannot be recovered.
- Complaints filed before this change keep the protection they had.

## Tests

| Check | Result |
|---|---|
| Backend privacy tests (`backend/tests/test_privacy.py`) | 49 passed |
| Anonymous complaint about women's safety, in the browser | passed |
| Confidential complaint: hidden details, permission, reason, record | passed |
| Leak check: 28 addresses read by 3 officer accounts, 10 pages, live messages, AI reply | passed |
| Sensitive sentence in Marathi on a phone, then made anonymous | passed |

The browser tests are in `e2e/test_judges.py`. They use an invented person and a temporary database. All results are with the offline AI rules.

The tests found two real faults, now fixed: private text was sent to the outside service that looks for known problems, and "Leave quickly" caused a page error.
