# Trump X/Twitter Post Extractor

Extract posts and reposts from Donald Trump's X (Twitter) profile using API interception.

## Features

- Extracts posts, reposts, and quote tweets
- Gets full text (no truncation) using X's internal API
- Captures original author info for reposts (name, username, URL)
- Outputs to JSON format
- Timezone support (default: UTC+7 Cambodia)

## How It Works

```
┌─────────────────────────────────────────────────────────────────┐
│                        EXTRACTION FLOW                          │
└─────────────────────────────────────────────────────────────────┘

  1. BROWSER LAUNCH          2. AUTHENTICATION         3. PAGE LOAD
  ┌──────────────┐          ┌──────────────┐         ┌──────────────┐
  │  Playwright  │    →     │ Load cookies │    →    │  Navigate to │
  │  Chromium    │          │ from JSON    │         │  profile URL │
  └──────────────┘          └──────────────┘         └──────────────┘
                                                            │
                                                            ▼
  6. OUTPUT                  5. PARSE DATA            4. INTERCEPT API
  ┌──────────────┐          ┌──────────────┐         ┌──────────────┐
  │ Save JSON &  │    ←     │ Extract text │    ←    │ Capture HTTP │
  │ text files   │          │ & metadata   │         │ responses    │
  └──────────────┘          └──────────────┘         └──────────────┘
```

### Technical Details

**1. Browser Automation (Playwright)**
- Launches headless Chromium browser
- Mimics real user with custom user-agent
- Handles JavaScript-rendered content

**2. Cookie Authentication**
- Loads exported browser cookies
- Bypasses login requirement
- Maintains authenticated session

**3. API Interception**
- Listens to all network responses
- Captures X's internal GraphQL API calls:
  - `UserByScreenName` - Profile info
  - `UserTweets` - Timeline posts
  - `TweetDetail` - Individual tweet data

**4. Data Extraction**
- Parses JSON from API responses
- Navigates nested data structures
- Handles different tweet types:
  - Regular posts → `legacy.full_text`
  - Long posts → `note_tweet.note_tweet_results.result.text`
  - Reposts → `retweeted_status_result`
  - Quotes → `quoted_status_result`

**5. Post Processing**
- Removes t.co shortened URLs from text
- Converts UTC timestamps to local timezone
- Extracts original author info for reposts
- Deduplicates tweets by ID

### Why API Interception?

| Method | Reliability | Data Quality | Detection Risk |
|--------|-------------|--------------|----------------|
| HTML Scraping | Low | Truncated text | High |
| **API Interception** | **High** | **Full data** | **Low** |
| Official API | High | Full data | None (but paid) |

X's internal API returns complete, structured data that the web app uses to render the page. By intercepting these responses, we get the same data X uses internally.

## Requirements

- Python 3.8+
- Playwright

## Installation

1. Create virtual environment:
```bash
python -m venv venv
venv\Scripts\activate  # Windows
```

2. Install dependencies:
```bash
pip install -r requirements.txt
playwright install chromium
```

3. Set up cookies (see below)

## Cookie Setup

You need X authentication cookies to access the profile.

### Export Cookies from Browser

1. Install a cookie exporter extension:
   - Chrome: [Cookie-Editor](https://chrome.google.com/webstore/detail/cookie-editor)
   - Firefox: [Cookie Quick Manager](https://addons.mozilla.org/firefox/addon/cookie-quick-manager/)

2. Log in to X (twitter.com) in your browser

3. Open the cookie extension and export cookies as JSON

4. Save as `cookies.json` in the project directory

### Required Cookies

The most important cookies are:
- `auth_token` - Authentication token
- `ct0` - CSRF token
- `twid` - Twitter ID
- `guest_id` - Guest ID

See `cookies_template.json` for the expected format.

## Usage

Run the extractor:
```bash
python main.py
```

### Output

The script generates:
- `trump_api_extraction.json` - Structured JSON data
- `trump_api_text.txt` - Human-readable text format
- `debug_api_responses.json` - Raw API responses (for debugging)

### Output Format

**Regular Post:**
```json
{
  "type": "post",
  "tweet_id": "123456789",
  "date": "5:04 AM · Feb 3, 2026",
  "url": "https://x.com/realDonaldTrump/status/123456789",
  "trump_text": "Post content here..."
}
```

**Repost:**
```json
{
  "type": "repost",
  "tweet_id": "123456789",
  "date": "5:04 AM · Feb 3, 2026",
  "url": "https://x.com/realDonaldTrump/status/123456789",
  "trump_text": "",
  "repost_from": {
    "name": "Original Author",
    "username": "@author",
    "url": "https://x.com/author/status/987654321",
    "text": "Original post content..."
  }
}
```

**Quote Tweet:**
```json
{
  "type": "quote",
  "tweet_id": "123456789",
  "date": "5:04 AM · Feb 3, 2026",
  "url": "https://x.com/realDonaldTrump/status/123456789",
  "trump_text": "Trump's comment on the quote...",
  "quoted_from": {
    "name": "Quoted Author",
    "username": "@quoted",
    "date": "4:00 AM · Feb 3, 2026",
    "url": "https://x.com/quoted/status/987654321",
    "text": "Quoted content..."
  }
}
```

## Configuration

Edit `main.py` to change:

- `max_tweets` - Number of posts to extract (default: 10)
- `headless` - Run browser in background (default: True)
- `username` - Target account (default: "realDonaldTrump")

### Change Timezone

Edit the `format_date` function in `main.py`:
```python
# Change hours=7 to your timezone offset from UTC
cambodia_tz = timezone(timedelta(hours=7))
```

## Troubleshooting

### "0 tweets extracted"

1. Check if cookies are valid (not expired)
2. Re-export cookies from browser
3. Run with `headless=False` to see what's happening

### "Cookie error"

- Make sure `cookies.json` exists
- Check JSON format is valid
- Re-export cookies from browser

### Rate Limiting

If X blocks requests:
- Wait a few minutes before retrying
- Reduce scroll count in the script
- Use a VPN

## Files

- `main.py` - Main extractor script
- `cookies.json` - Your X authentication cookies (not included)
- `cookies_template.json` - Template for cookies format
- `requirements.txt` - Python dependencies

## Notes

- Cookies expire periodically - re-export when needed
- X may change their API structure - script may need updates
- For personal/research use only
