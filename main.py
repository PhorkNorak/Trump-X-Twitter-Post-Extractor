#!/usr/bin/env python3
"""
Trump Tweet Extractor - Using API Interception
Captures X's internal API responses to get complete tweet data
Much more reliable than HTML parsing!
"""

import asyncio
import json
import re
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright


class APITweetExtractor:
    def __init__(self, username="realDonaldTrump", headless=True):
        self.username = username
        self.profile_url = f"https://x.com/{username}"
        self.headless = headless
        self.captured_tweets = []
        self.api_responses = []
        
    async def setup_browser(self, playwright):
        """Initialize browser"""
        browser = await playwright.chromium.launch(
            headless=self.headless,
            args=['--disable-blink-features=AutomationControlled']
        )
        
        context = await browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        )
        
        page = await context.new_page()
        return browser, context, page
    
    async def load_cookies(self, context):
        """Load cookies"""
        try:
            with open('cookies.json', 'r') as f:
                raw_cookies = json.load(f)
            
            cookies = []
            for cookie in raw_cookies:
                same_site = cookie.get('sameSite', '')
                if same_site in ['no_restriction', None, '', 'null']:
                    same_site = 'None'
                elif same_site.lower() == 'lax':
                    same_site = 'Lax'
                elif same_site.lower() == 'strict':
                    same_site = 'Strict'
                
                cookies.append({
                    'name': cookie['name'],
                    'value': cookie['value'],
                    'domain': cookie['domain'],
                    'path': cookie['path'],
                    'secure': cookie.get('secure', True),
                    'httpOnly': cookie.get('httpOnly', False),
                    'sameSite': same_site,
                    'expires': int(cookie.get('expirationDate', 0)) if 'expirationDate' in cookie else None
                })
            
            await context.add_cookies([c for c in cookies if c.get('expires')])
            print(f"✓ Loaded {len(cookies)} cookies\n")
            return True
        except Exception as e:
            print(f"⚠ Cookie error: {e}\n")
            return False
    
    def clean_text(self, text):
        """Remove t.co links from text"""
        # Remove https://t.co/... links
        text = re.sub(r'\s*https://t\.co/\w+', '', text)
        return text.strip()

    def format_date(self, date_str):
        """Convert 'Tue Feb 03 02:29:10 +0000 2026' to Cambodia timezone (UTC+7)"""
        try:
            from datetime import datetime, timezone, timedelta
            # Parse the Twitter date format (UTC)
            dt = datetime.strptime(date_str, '%a %b %d %H:%M:%S %z %Y')
            # Convert to Cambodia timezone (UTC+7)
            cambodia_tz = timezone(timedelta(hours=7))
            dt_local = dt.astimezone(cambodia_tz)
            # Format to readable format
            hour = dt_local.hour % 12 or 12
            am_pm = 'AM' if dt_local.hour < 12 else 'PM'
            return f"{hour}:{dt_local.minute:02d} {am_pm} · {dt_local.strftime('%b')} {dt_local.day}, {dt_local.year}"
        except:
            return date_str

    def get_full_text(self, tweet_result):
        """Get full text from tweet, checking note_tweet for long posts"""
        # First try note_tweet for full text (long posts)
        note_tweet = tweet_result.get('note_tweet', {})
        note_results = note_tweet.get('note_tweet_results', {}).get('result', {})
        if note_results.get('text'):
            return self.clean_text(note_results.get('text'))

        # Fall back to legacy full_text
        legacy = tweet_result.get('legacy', {})
        return self.clean_text(legacy.get('full_text', ''))

    def parse_tweet_from_api(self, tweet_obj):
        """Parse tweet data from API response"""
        try:
            if not tweet_obj:
                return None

            # Navigate through the nested structure
            legacy = tweet_obj.get('legacy', {})

            # Get main tweet text (check note_tweet for full text)
            full_text = self.get_full_text(tweet_obj)

            # Check for quoted tweet
            quoted_text = ''
            quoted_user = ''
            quoted_name = ''
            quoted_date = ''
            quoted_id = ''

            if 'quoted_status_result' in tweet_obj:
                quoted_result = tweet_obj['quoted_status_result'].get('result', {})
                # Handle TweetWithVisibilityResults wrapper
                if quoted_result.get('__typename') == 'TweetWithVisibilityResults':
                    quoted_result = quoted_result.get('tweet', quoted_result)
                quoted_legacy = quoted_result.get('legacy', {})
                quoted_text = self.get_full_text(quoted_result)  # Get full text
                quoted_date = quoted_legacy.get('created_at', '')
                quoted_id = quoted_legacy.get('id_str', '')

                # Get quoted user info - the structure is: core.user_results.result.core
                quoted_user_result = quoted_result.get('core', {}).get('user_results', {}).get('result', {})
                quoted_user_core = quoted_user_result.get('core', {})
                quoted_user = quoted_user_core.get('screen_name', '')
                quoted_name = quoted_user_core.get('name', '')

            # Check for retweeted status (repost)
            retweeted_text = ''
            retweeted_user = ''
            retweeted_name = ''
            retweeted_date = ''
            retweeted_id = ''
            is_retweet = False

            # Check for retweeted_status_result - can be at tweet level or inside legacy
            rt_status_result = tweet_obj.get('retweeted_status_result') or legacy.get('retweeted_status_result')

            if rt_status_result:
                is_retweet = True
                rt_result = rt_status_result.get('result', {})
                # Handle TweetWithVisibilityResults wrapper
                if rt_result.get('__typename') == 'TweetWithVisibilityResults':
                    rt_result = rt_result.get('tweet', rt_result)
                rt_legacy = rt_result.get('legacy', {})
                retweeted_text = self.get_full_text(rt_result)  # Get full text
                retweeted_date = rt_legacy.get('created_at', '')
                retweeted_id = rt_legacy.get('id_str', '')

                # Get retweeted user - structure is: core.user_results.result.core
                rt_user_result = rt_result.get('core', {}).get('user_results', {}).get('result', {})
                rt_user_core = rt_user_result.get('core', {})
                retweeted_user = rt_user_core.get('screen_name', '')
                retweeted_name = rt_user_core.get('name', '')

            # Fallback: detect reposts from "RT @username:" text pattern
            elif full_text.startswith('RT @'):
                is_retweet = True
                # Parse username from "RT @username: text..."
                rt_match = re.match(r'RT @(\w+): (.+)', full_text, re.DOTALL)
                if rt_match:
                    retweeted_user = rt_match.group(1)
                    retweeted_text = self.clean_text(rt_match.group(2))
                    # Try to get name from user_mentions in entities
                    user_mentions = legacy.get('entities', {}).get('user_mentions', [])
                    for mention in user_mentions:
                        if mention.get('screen_name', '').lower() == retweeted_user.lower():
                            retweeted_name = mention.get('name', '')
                            break
                else:
                    retweeted_text = self.clean_text(full_text[3:])  # Remove "RT "
            
            # Get metrics
            views = legacy.get('ext_views', {}).get('count', '0')
            if isinstance(views, str):
                views = int(views) if views.isdigit() else 0
            
            tweet_id = legacy.get('id_str', '')

            tweet_data = {
                'type': 'repost' if is_retweet else ('quote' if quoted_text else 'post'),
                'tweet_id': tweet_id,
                'date': self.format_date(legacy.get('created_at', '')),
                'url': f"https://x.com/{self.username}/status/{tweet_id}",
                'trump_text': full_text if not is_retweet else '',
            }

            # For reposts (retweets)
            if is_retweet:
                # Use original post date as the main date for reposts
                if retweeted_date:
                    tweet_data['date'] = self.format_date(retweeted_date)
                tweet_data['repost_from'] = {
                    'name': retweeted_name,
                    'username': f"@{retweeted_user}" if retweeted_user else '',
                    'url': f"https://x.com/{retweeted_user}/status/{retweeted_id}" if retweeted_user and retweeted_id else '',
                    'text': retweeted_text
                }
                # If Trump added a comment to the repost
                if full_text and not full_text.startswith('RT @'):
                    tweet_data['trump_text'] = full_text

            # For quote tweets
            if quoted_text:
                tweet_data['quoted_from'] = {
                    'name': quoted_name,
                    'username': f"@{quoted_user}" if quoted_user else '',
                    'date': self.format_date(quoted_date) if quoted_date else '',
                    'url': f"https://x.com/{quoted_user}/status/{quoted_id}" if quoted_user and quoted_id else '',
                    'text': quoted_text
                }

            return tweet_data
            
        except Exception as e:
            print(f"Error parsing tweet: {e}")
            return None
    
    async def capture_api_responses(self, page):
        """Set up listener to capture API responses"""
        
        async def handle_response(response):
            """Handle network responses"""
            url = response.url

            # Capture GraphQL responses that contain tweet data
            if 'graphql' in url:
                endpoint = url.split('/')[-1].split('?')[0] if '/' in url else url
                print(f"  → API call: {endpoint} (status: {response.status})")

            if 'UserTweets' in url or 'TweetDetail' in url or 'UserByScreenName' in url:
                try:
                    if response.status == 200:
                        json_data = await response.json()
                        self.api_responses.append({
                            'url': url,
                            'data': json_data
                        })
                        endpoint_name = 'UserTweets' if 'UserTweets' in url else ('TweetDetail' if 'TweetDetail' in url else 'UserByScreenName')
                        print(f"✓ Captured {endpoint_name}: {len(self.api_responses)} total")
                except Exception as e:
                    print(f"⚠ Error capturing response: {e}")
        
        page.on('response', handle_response)

    def save_debug_responses(self):
        """Save raw API responses for debugging"""
        with open('debug_api_responses.json', 'w', encoding='utf-8') as f:
            json.dump(self.api_responses, f, indent=2, ensure_ascii=False)
        print(f"Debug: Saved {len(self.api_responses)} API responses to debug_api_responses.json")

    def find_tweets_recursive(self, obj, tweets_found):
        """Recursively search for tweet objects in API response"""
        if isinstance(obj, dict):
            # Check if this is a tweet object
            typename = obj.get('__typename', '')

            # Handle different tweet wrapper types
            if typename in ['Tweet', 'TweetWithVisibilityResults']:
                # For TweetWithVisibilityResults, get the actual tweet
                if typename == 'TweetWithVisibilityResults':
                    tweet_obj = obj.get('tweet', obj)
                else:
                    tweet_obj = obj

                tweet_data = self.parse_tweet_from_api(tweet_obj)
                if tweet_data and tweet_data.get('tweet_id'):
                    # Avoid duplicates
                    if not any(t.get('tweet_id') == tweet_data['tweet_id'] for t in tweets_found):
                        tweets_found.append(tweet_data)
                        return

            # Check for tweet_results which contains the tweet
            if 'tweet_results' in obj:
                result = obj['tweet_results'].get('result', {})
                self.find_tweets_recursive(result, tweets_found)
                return

            # Recurse into all values
            for key, value in obj.items():
                self.find_tweets_recursive(value, tweets_found)

        elif isinstance(obj, list):
            for item in obj:
                self.find_tweets_recursive(item, tweets_found)

    async def extract_tweets_from_api_data(self):
        """Extract tweet data from captured API responses"""
        tweets = []

        # Save debug output first
        self.save_debug_responses()

        for response in self.api_responses:
            try:
                data = response['data']

                # Use recursive search to find all tweets
                self.find_tweets_recursive(data, tweets)

                # Also try the legacy paths for backwards compatibility
                if 'data' in data:
                    # Path 1: data.user.result.timeline_v2.timeline.instructions
                    if 'user' in data['data']:
                        user_result = data['data']['user'].get('result', {})
                        timeline = user_result.get('timeline_v2', {}).get('timeline', {})
                        instructions = timeline.get('instructions', [])

                        for instruction in instructions:
                            entries = instruction.get('entries', [])
                            if not entries:
                                # Try moduleItems for different instruction types
                                entries = instruction.get('moduleItems', [])

                            for entry in entries:
                                content = entry.get('content', {})
                                item_content = content.get('itemContent', {})

                                # Try to get tweet from various locations
                                tweet_result = None
                                if 'tweet_results' in item_content:
                                    tweet_result = item_content['tweet_results'].get('result', {})
                                elif 'tweet_results' in content:
                                    tweet_result = content['tweet_results'].get('result', {})

                                if tweet_result:
                                    # Handle TweetWithVisibilityResults wrapper
                                    if tweet_result.get('__typename') == 'TweetWithVisibilityResults':
                                        tweet_result = tweet_result.get('tweet', tweet_result)

                                    tweet_data = self.parse_tweet_from_api(tweet_result)
                                    if tweet_data and tweet_data.get('tweet_id'):
                                        if not any(t.get('tweet_id') == tweet_data['tweet_id'] for t in tweets):
                                            tweets.append(tweet_data)

            except Exception as e:
                print(f"Error extracting from API data: {e}")
                import traceback
                traceback.print_exc()
                continue

        return tweets
    
    async def scrape_with_api_interception(self, max_tweets=5):
        """Scrape tweets by intercepting API calls"""
        async with async_playwright() as playwright:
            browser, context, page = await self.setup_browser(playwright)
            
            try:
                await self.load_cookies(context)
                
                # Set up API response capture
                await self.capture_api_responses(page)
                
                print(f"🔍 Loading {self.profile_url}...")
                print("📡 Intercepting API responses...\n")

                await page.goto(self.profile_url, wait_until='domcontentloaded', timeout=60000)
                # Wait for initial tweets to load
                print("⏳ Waiting for tweets to load...")
                await asyncio.sleep(5)

                # Try to wait for tweet elements to appear
                try:
                    await page.wait_for_selector('[data-testid="tweet"]', timeout=15000)
                    print("✓ Tweets detected on page")
                except:
                    print("⚠ Tweet elements not found, continuing anyway...")

                await asyncio.sleep(2)
                
                # Scroll to load more tweets
                print("📜 Scrolling to load tweets...\n")
                for i in range(5):
                    await page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
                    await asyncio.sleep(2)
                    print(f"Scroll {i+1}/5 - Captured {len(self.api_responses)} API responses")
                
                print(f"\n✓ Captured {len(self.api_responses)} total API responses")
                print("🔍 Extracting tweet data from API responses...\n")
                
                # Extract tweets from API data
                tweets = await self.extract_tweets_from_api_data()
                
                # Sort by tweet_id (higher = newer) and limit
                tweets = sorted(tweets, key=lambda x: int(x.get('tweet_id', '0') or '0'), reverse=True)
                self.captured_tweets = tweets[:max_tweets]
                
                print(f"✓ Extracted {len(self.captured_tweets)} tweets\n")
                
            finally:
                await browser.close()
        
        return self.captured_tweets
    
    def display_and_save_results(self):
        """Display and save results"""
        print("="*80)
        print("EXTRACTED POSTS")
        print("="*80 + "\n")

        for i, tweet in enumerate(self.captured_tweets, 1):
            print(f"{'='*80}")
            print(f"#{i} - {tweet['type'].upper()}")
            print(f"{'='*80}")
            print(f"Date: {tweet['date']}")
            print(f"URL: {tweet['url']}")

            if tweet['type'] == 'repost':
                repost = tweet.get('repost_from', {})
                print(f"\n--- REPOSTED FROM ---")
                print(f"Name: {repost.get('name', '')}")
                print(f"Username: {repost.get('username', '')}")
                print(f"Original Date: {repost.get('date', '')}")
                print(f"Original URL: {repost.get('url', '')}")
                print(f"Text: {repost.get('text', '')}")
                if tweet.get('trump_text'):
                    print(f"\n--- TRUMP'S COMMENT ---")
                    print(tweet['trump_text'])

            elif tweet['type'] == 'quote':
                print(f"\n--- TRUMP'S TEXT ---")
                print(tweet['trump_text'])
                quoted = tweet.get('quoted_from', {})
                print(f"\n--- QUOTED FROM ---")
                print(f"Name: {quoted.get('name', '')}")
                print(f"Username: {quoted.get('username', '')}")
                print(f"Original Date: {quoted.get('date', '')}")
                print(f"Original URL: {quoted.get('url', '')}")
                print(f"Text: {quoted.get('text', '')}")

            else:  # regular post
                print(f"\n--- TRUMP'S TEXT ---")
                print(tweet['trump_text'])

            print("\n")
        
        # Save JSON
        with open('trump_api_extraction.json', 'w', encoding='utf-8') as f:
            json.dump(self.captured_tweets, f, indent=2, ensure_ascii=False)
        
        # Save text
        with open('trump_api_text.txt', 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("TRUMP POSTS - EXTRACTED\n")
            f.write(f"Extracted: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("="*80 + "\n\n")

            for i, tweet in enumerate(self.captured_tweets, 1):
                f.write(f"\n{'='*80}\n")
                f.write(f"#{i} - {tweet['type'].upper()}\n")
                f.write(f"{'='*80}\n")
                f.write(f"Date: {tweet['date']}\n")
                f.write(f"URL: {tweet['url']}\n")

                if tweet['type'] == 'repost':
                    repost = tweet.get('repost_from', {})
                    f.write(f"\n--- REPOSTED FROM ---\n")
                    f.write(f"Name: {repost.get('name', '')}\n")
                    f.write(f"Username: {repost.get('username', '')}\n")
                    f.write(f"Original Date: {repost.get('date', '')}\n")
                    f.write(f"Original URL: {repost.get('url', '')}\n")
                    f.write(f"Text: {repost.get('text', '')}\n")
                    if tweet.get('trump_text'):
                        f.write(f"\n--- TRUMP'S COMMENT ---\n")
                        f.write(f"{tweet['trump_text']}\n")

                elif tweet['type'] == 'quote':
                    f.write(f"\n--- TRUMP'S TEXT ---\n")
                    f.write(f"{tweet['trump_text']}\n")
                    quoted = tweet.get('quoted_from', {})
                    f.write(f"\n--- QUOTED FROM ---\n")
                    f.write(f"Name: {quoted.get('name', '')}\n")
                    f.write(f"Username: {quoted.get('username', '')}\n")
                    f.write(f"Original Date: {quoted.get('date', '')}\n")
                    f.write(f"Original URL: {quoted.get('url', '')}\n")
                    f.write(f"Text: {quoted.get('text', '')}\n")

                else:  # regular post
                    f.write(f"\n--- TRUMP'S TEXT ---\n")
                    f.write(f"{tweet['trump_text']}\n")

                f.write("\n")
        
        print("\n" + "="*80)
        print("✅ SAVED RESULTS")
        print("="*80)
        print("✓ trump_api_extraction.json - Complete data")
        print("✓ trump_api_text.txt - Readable format")


async def main():
    print("""
╔══════════════════════════════════════════════════════════════════════╗
║   TRUMP TWEET EXTRACTOR - API INTERCEPTION METHOD                   ║
║   Captures X's internal API responses for 100% accurate data        ║
╚══════════════════════════════════════════════════════════════════════╝
    """)
    
    extractor = APITweetExtractor(headless=True)
    
    print("⏳ Intercepting API calls...\n")
    
    tweets = await extractor.scrape_with_api_interception(max_tweets=10)
    
    if tweets:
        extractor.display_and_save_results()
        
        print(f"\n{'='*80}")
        print("EXTRACTION COMPLETE")
        print(f"{'='*80}")
        print(f"Total posts: {len(tweets)}")

        repost_count = sum(1 for t in tweets if t.get('type') == 'repost')
        quote_count = sum(1 for t in tweets if t.get('type') == 'quote')
        post_count = sum(1 for t in tweets if t.get('type') == 'post')

        print(f"  - Original posts: {post_count}")
        print(f"  - Reposts: {repost_count}")
        print(f"  - Quote tweets: {quote_count}")
    else:
        print("\n❌ No tweets extracted - check if API responses were captured")


if __name__ == "__main__":
    if not Path("cookies.json").exists():
        print("❌ cookies.json not found!")
        print("Run: cp cookies_fixed.json cookies.json")
        exit(1)
    
    asyncio.run(main())