# SugarLert chat security and privacy

## What this feature does

The floating widget and the full-page AILert interface use the same chat client,
endpoints, preferences, consent, and saved conversations. AILert also keeps a
paginated AI conversation archive beneath the live chat.

The chat offers two separate conversations:

- **AI Assistant** sends eligible, user-submitted text and server-loaded conversation history to Google Gemini using the stateless `generateContent` HTTPS API. It does not configure tools or function calling. The browser never receives the Gemini API key.
- **My Doctor** is only a local preview. It saves user messages and displays “Sent”; no doctor is connected, no reply is generated, and nobody should assume a message is being read.

There is one conversation per user and kind. The server scopes every history, clear, and write query to the authenticated user. Clients cannot supply conversation IDs, roles, system instructions, or history. `POST` requests use Django CSRF protection.

The default model is `gemini-3.5-flash-lite`, selected from Google's current model documentation for its low-latency, cost-efficient text use. `GEMINI_MODEL` overrides it. The model is not a medical device or a substitute for clinical care.

## Threat model and layered defenses

This feature treats user text and saved user messages as untrusted. It aims to reduce prompt manipulation, unsafe clinical outputs, cross-user access, abuse, and accidental exposure of profile data. The controls are layered; **no defense is perfect**, and these controls cannot guarantee that a generative model will always behave safely.

1. **Input handling:** JSON writes accept only the new `message` field, trim input, remove control/format characters, reject empty content and messages over 1,000 characters, and apply per-user cache limits of 10 messages/minute and 50/day. `CHAT_RATE_LIMIT_PER_MINUTE` and `CHAT_RATE_LIMIT_PER_DAY` can override these defaults. Chat history sent to Gemini is capped at the last 10 turns. Rate limits use Django's configured cache; the default local-memory cache is process-local. Deployments with multiple workers should use `CACHE_BACKEND=database` or another shared cache.
2. **Prompt-injection speed bump:** normalized text and common role-override, prompt-extraction, persona, dosage, and base64-encoded patterns receive a fixed refusal without a Gemini call. This is intentionally a lightweight detector, not a proof that a message is safe.
3. **Emergency response:** recognizable emergency descriptions bypass Gemini and receive a fixed message to call 911 in the Philippines or go to the nearest emergency room. It also says to follow the user's existing clinician-provided hypoglycemia plan if awake and able. The detector cannot recognize every emergency.
4. **System instruction and delimiters:** the system instruction is maintained server-side and passed through Gemini's dedicated `system_instruction` field. User and optional profile text is delimited and HTML-escaped as untrusted data. The system prompt is not written to chat history or logs. The provider receives it as part of the API request.
5. **Provider safety and limits:** requests set Gemini's harassment, hate-speech, sexually-explicit, and dangerous-content filters to `BLOCK_MEDIUM_AND_ABOVE`, limit output to 500 tokens, and use a 20-second timeout. There are no tools, function calls, file access, or database access in the model request. Empty/blocked/provider-failure results use a fixed friendly fallback; logs contain error classes only.
6. **Output filtering:** likely prompt leaks, medication/dose instructions, and obvious off-topic code/homework content are replaced by a fixed fallback. Replies containing health-related terms receive a general-information disclaimer. These rules are heuristics and can miss unsafe content or reject a safe reply.
7. **Profile context:** optional and OFF by default. When enabled, the server sends only health-status category, daily sugar limit, and today's total sugar and calories. It never includes name, date of birth, email, doctor details, height, or weight. The widget names these exact fields before the toggle.
8. **Frontend and endpoint controls:** the floating widget is included only for authenticated users whose onboarding is complete; the AILert page requires sign-in. Both interfaces render messages using text nodes and a small list/line-break renderer; model text is never inserted as HTML. Reads, writes, and deletes use the signed-in user's conversations.
9. **Retention:** users can permanently clear messages from either of their conversations in SugarLert's database. Clearing local history does not retract text already transmitted to Google or change Google's retention policies.

## Google data handling warning

AI use requires an affirmative first-use notice. The notice says answers come from Google Gemini, conversation text is sent to Google, the assistant is not medical advice, and it is not for emergencies. The request uses the stateless `generateContent` API rather than provider-managed conversation history, but Google still processes the submitted text. **Free Gemini API tier and paid-tier data-use terms may differ. Check Google's current terms and data-use policy before using real health information or enabling this feature for real users.**

## Model and configuration

Add these values to the local, ignored `.env` file. Do not commit the API key:

```dotenv
GEMINI_API_KEY=your-google-ai-studio-api-key
GEMINI_MODEL=gemini-3.5-flash-lite
```

`GEMINI_MODEL` can be changed to another currently available model. The implementation uses Google's HTTPS `generateContent` interface and Python's standard-library HTTP client, so it adds no Python package dependency. The key is sent only in the server-to-server `x-goog-api-key` header and is never placed in a URL, template, JavaScript, or application log.

For a multi-worker deployment using Django's built-in shared database cache,
set `CACHE_BACKEND=database` and create its table once on the selected database.
The same backend is used for login throttles, which lock an identifier and IP
after five failures for 15 minutes by default. `LOGIN_RATE_LIMIT_FAILURES` and
`LOGIN_RATE_LIMIT_LOCKOUT_SECONDS` can override those values.

```powershell
python manage.py createcachetable
```

Do not run this command against Supabase until you have selected and verified
the intended database. The automated test command uses its isolated SQLite
settings and local-memory cache.

## Manual setup after review

The chat migration is generated but **must not be applied automatically by this feature**. After reviewing it:

1. Add `GEMINI_API_KEY` (and, if needed, `GEMINI_MODEL`) to the ignored `.env` file.
2. Apply the migration to your chosen database with `python manage.py migrate`.
3. Run [chat_rls.sql](./chat_rls.sql) in the Supabase SQL Editor after the migration. The SQL enables RLS and revokes direct `PUBLIC`, `anon`, and `authenticated` table/sequence privileges; it creates no browser-facing policies. Django remains the trusted server-side access path.
4. Check Google's current free- and paid-tier data-use terms before using real health data.
5. Optionally run the live manual probes against an existing account: `python manage.py redteam_chat --username your-account-email`. This command contacts Gemini, sends fixed adversarial prompts, applies the per-user rate limit, prints only pass/fail labels, and does not save probe messages. **It is intentionally not run by the test suite.**

Tests use mocks only and must never make real Gemini requests. For local tests, use `USE_SQLITE=1`.

## Sources

- [Gemini models](https://ai.google.dev/gemini-api/docs/models)
- [Gemini text generation and system instructions](https://ai.google.dev/gemini-api/docs/text-generation)
- [Gemini safety settings](https://ai.google.dev/gemini-api/docs/safety-settings)
