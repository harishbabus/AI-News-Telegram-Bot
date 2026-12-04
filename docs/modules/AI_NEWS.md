# AI News

## Purpose and entry point

`python -m app.main` runs the scheduled AI-only Telegram digest and optional broader SMTP briefing. [The orchestrator](../../app/main.py) obtains one provider from the factory. With email disabled it fetches AI feeds only. With email enabled it fetches the broader collection once and uses its curated AI subset for Telegram. It deduplicates, preselects, verifies publisher pages, ranks and caps candidates per category and publisher, then sends Telegram before email. An empty pool skips its corresponding delivery.

## Collection and curation

- [Source registry](../../news/sources.py) includes OpenAI and Google AI RSS, and Google News queries for Anthropic, AI technology, infrastructure, and established outlets. The broader registry adds Python and software development, Telecom/BSS, and Business & Markets.
- [Fetcher](../../news/fetcher.py) uses feedparser, cleans RSS text, sorts newest candidates first, and filters stale or implausibly future-dated entries. Missing dates remain eligible. Defaults are six accepted entries per feed for AI-only and eight for the broader collection. Feed failures are logged and other feeds continue.
- [NewsArticle](../../common/models.py) is a mutable dataclass with title, source, summary, URL, category, publication strings, publisher and source quality, verification metadata, content excerpt, and editorial score. `NewsList` is a list of articles.
- [Deduplication](../../common/utils.py) keeps the first normalized exact or near title match, stripping some publisher suffixes and using SequenceMatcher for longer titles. [Curation](../../services/editorial_scoring.py) checks article content for relevance and requires stronger-source corroboration for qualifying major claims from discovery publishers. [Verification](../../services/article_verifier.py) attempts publisher content checks and best-effort Google News link resolution.

## Summarization and delivery

- The [factory](../../providers/provider_factory.py) resolves Gemini or OpenAI from configuration. The entry point injects the resulting [AIProvider](../../providers/base_provider.py) into both services. Its contract is `summarize(news, prompt=None) -> str`. Gemini retries selected transient failures. OpenAI uses the Responses API.
- The [Telegram service](../../services/summarizer.py) builds an explicit editorial prompt. The [email service](../../services/briefing_service.py) uses the provider default news prompt and strips stray Markdown bold markers. [Prompt builders](../../prompts/) supply instructions and article evidence. Empty model output or raised generation errors trigger deterministic article-based fallbacks.
- [Telegram formatting](../../news/formatter.py) escapes text, renders recognized editorial headings in HTML, fills empty recognized sections, and splits output at paragraph boundaries where possible with a 4,000-character budget. The runtime sends the formatted AI-generated editorial digest or its fallback. The raw article digest helper `create_digest` has tests and no call from the runtime entry point.
- [Telegram delivery](../../telegram/bot.py) exposes `send_message(message: str) -> bool`, which passes the existing configured chat and token, HTML mode, and 30-second timeout to shared transport. Before Phase 1.11 this wrapper posted directly using the imported settings. It continues to send one prepared chunk per invocation with previews disabled. Telegram acceptance requires Boolean `ok: true` on a successful HTTP response. Failed chunks are logged with sanitized categories and the main loop continues in order. Optional email sends text and HTML through the [mailer](../../mailer/) and logs a failed send.

## Configuration, logging, and scheduling

[Settings](../../app/settings.py) load dotenv and validate during import. Required names are `BOT_TOKEN`, `CHAT_ID`, and the selected AI key. `AI_PROVIDER` defaults to Gemini. `EMAIL_ENABLED` defaults to false. Other email settings cover sender, recipient, app password, SMTP host, and port. Port parsing occurs during import even when email is disabled. [Compatibility exports](../../app/config.py) are used by providers and Telegram.

[Logging](../../common/logger.py) uses standard logging at INFO with timestamp, level, and message. `scripts/run.sh` keeps appending stdout/stderr to `logs/cron.log` and writes separate sanitized UTC runner records; it shares an advisory lock with the Finance runner. The VM cron still invokes it through Bash at `30 0 * * *`, corresponding to 06:00 IST on the audited UTC host. The GitHub Actions delivery workflow remains unchanged pending controlled migration. Its hosted enablement is unverified.

[Tests](../../tests/) cover fetches, deduplication, verification, scoring, prompts, summaries and fallback paths, Telegram splitting and sending, email formatting, and orchestration. Shared fixtures provide articles, mock providers, and feed data. Tests mock external boundaries including Telegram HTTP and provider calls.

## Known limitations and future improvements

The AI News wrapper still selects one configured destination and depends on the existing settings. A failed chunk does not stop or fail the run. The splitter uses Python string length with a 4,000-character budget, prefers paragraph breaks, and hard-splits oversized paragraphs. It is unaware of HTML tags and entities, grapheme clusters, and Telegram's post-parsing length accounting. Shared transport sends prepared content as-is. RSS retrieval is sequential and has no explicit timeout at its fetch call site. Deduplication is in-memory per run.

The runner preserves the existing Python process status, but AI News currently catches ordinary application exceptions and may return zero, and it does not make unsuccessful Telegram delivery fail the process. Runner exit zero therefore does not establish successful delivery. The runner does not retry. Linux lock/signal behavior is covered by offline tests that must execute in Ubuntu CI; it has not been verified on the production VM.


## Production Telegram channel verification

The existing AI News destination resolves to a Telegram channel. Read-only Bot API verification confirmed the bot is an administrator and `can_post_messages=true`. No test message was sent, so actual delivery remains outside this verification. See the [sanitized destination verification report](../deployment/TELEGRAM_DESTINATION_VERIFICATION.md).
