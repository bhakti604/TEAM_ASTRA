# Manual testing checklist

Things a program cannot judge, or that need a device or a key. Use invented data.

## Before the demonstration (15 minutes)

- [ ] Start with `scripts\dev.ps1` and open http://localhost:3000 in Chrome
- [ ] Sign in once as administrator with the password from your own file
- [ ] Sign in once as sanitation officer in a second window
- [ ] File one garbage complaint and see it appear on both desks
- [ ] Open a complaint with several departments and complete the tasks in order
- [ ] Say 'A man follows me near the college in Nanded' anonymously and note the private code

## Voice and sound

- [ ] Speak one complaint in Marathi, Hindi and English in Chrome and correct the text
- [ ] Press 'Listen' on the tracking page and check the Marathi voice
- [ ] Refuse the microphone and read the message

## Real phone

- [ ] Open the site on an Android phone and add it to the home screen
- [ ] Take a photo with the camera and send it
- [ ] Switch on flight mode while writing, switch it off, send
- [ ] Install the APK, use the back button, turn the phone

## With keys (your decision, may cost money)

- [ ] Gemini: set the key, repeat the evaluation, compare with the offline numbers
- [ ] Gemini: two different photos of the same overflowing bin
- [ ] SMTP and Twilio: one message to your own address and number
- [ ] Webhook: one work order to a test address
- [ ] Langfuse: open one trace and check that no personal detail is in it

## People

- [ ] Let someone who does not know the app file a complaint in Marathi without help
- [ ] Let a Marathi speaker read all messages
- [ ] Use a screen reader (TalkBack or NVDA) for one complaint

## Cases that wait for a person, a device or a key

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| INT-01 | Gemini (language model): Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented but unconfigured", "note": "health: {\"status\": \"ok\", \"app\": \"PRATISAAD\", \"mode\": \"offline_rules\", \"ai\": \"offline-rules (GOOGLE_API_KEY not set)\", \"ai_last_message\": {\"engine\": \"rules\", \"model\": \"offline-rules-v2\", \"failure\": nul… | BLOCKED (P2) |
| INT-02 | Embeddings: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented; offline word vectors in use", "note": "Gemini embeddings need the same key"} | BLOCKED (P2) |
| INT-03 | Image understanding: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented but unconfigured", "note": "Photo comparison (same, cut, edited, place, time) works without it; content is not read"} | BLOCKED (P2) |
| INT-04 | Speech to text: Status in this installation | Known and stated honestly | {"class": "Requires physical device verification", "server route without a file": 422, "note": "Browser recognition (Chrome) needs a microphone; the server transcription needs Gemini or Groq"} | REQUIRES MANUAL VERIFICATION (P2) |
| INT-05 | Read aloud: Status in this installation | Known and stated honestly | {"configured": false, "class": "Requires physical device verification", "note": "Uses the voices of the browser; a Marathi voice depends on the device"} | REQUIRES MANUAL VERIFICATION (P2) |
| INT-06 | Langfuse traces: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented but unconfigured", "note": "Keys are empty"} | BLOCKED (P2) |
| INT-07 | E-mail (SMTP): Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented and simulated", "note": "Messages are stored as simulated, never shown as delivered"} | BLOCKED (P2) |
| INT-08 | SMS (Twilio): Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented and simulated", "note": "As e-mail; phone codes are shown only in local test mode"} | BLOCKED (P2) |
| INT-09 | Department webhooks: Status in this installation | Known and stated honestly | {"configured": false, "class": "Implemented and simulated", "note": "Delivery, repeats and signature are covered by the automated tests with a local receiver"} | BLOCKED (P2) |
| INT-10 | GPS of the device: Status in this installation | Known and stated honestly | {"configured": false, "class": "Requires physical device verification", "note": "Position inside photos is tested with generated pictures"} | REQUIRES MANUAL VERIFICATION (P2) |
| AND-09 | Voice, camera and photo choice: On a real phone | Works | An emulator without sound or camera proves nothing | REQUIRES MANUAL VERIFICATION (P2) |
| AND-10 | Physical phone: On a real phone | Works | No phone was connected; nothing was tested on a real device | REQUIRES MANUAL VERIFICATION (P2) |
