# Collecting from X in the browser

X needs a signed-in browser, so use Claude in Chrome on the allowed device (home box: `ba81958c`, never the work PC). Read only: never like, reply, follow or post.

## Sources, in order
1. The seed posts the user gave. Record views, likes, reposts, bookmarks, date and the site URL.
2. Their replies sorted by likes: open `https://x.com/<user>/status/<id>?sort_replies=likes` (or the reply sort menu, "Likes"). Scroll 3 to 5 screens. Keep the top 10 to 20 replies with like counts. Replies that are site links ("drop your site" threads) are a source of sites too.
3. Searches, one phrase per query with a date floor, for example `"personal website" since:2026-08-01 min_faves:500`, `"my website" since:...`, `"portfolio" min_faves:1000 since:...`. Sort by Top. An OR query can drop the `since:` filter, so keep one phrase per query.
4. One designer-curated list the crowd trusts (the 2026 study used Brian Lovin's).

## Extraction snippet (paste inline; X's content security policy blocks `eval` of stored code)

```js
(() => {
  const out = [];
  for (const a of document.querySelectorAll('article[data-testid="tweet"]')) {
    const link = [...a.querySelectorAll('a[href*="/status/"]')].map(x => x.getAttribute('href')).find(h => /\/status\/\d+$/.test(h)) || '';
    const like = a.querySelector('[data-testid="like"],[data-testid="unlike"]');
    const text = (a.querySelector('[data-testid="tweetText"]') || {}).innerText || '';
    const cards = [...a.querySelectorAll('a[href^="https://t.co/"]')].map(x => x.innerText.replace(/\s+/g, ' ').trim()).filter(t => /From |\./.test(t));
    out.push([link, (like && like.getAttribute('aria-label')) || '', text.slice(0, 200), cards.join(' | ')]);
  }
  const seen = JSON.parse(localStorage.__vs || '{}');
  for (const r of out) seen[r[0]] = r;
  localStorage.__vs = JSON.stringify(seen);
  return Object.keys(seen).length;
})()
```

- Navigation wipes `window` variables; `localStorage` survives, so accumulate there across pages and scroll steps.
- Read it back in chunks under about 1,000 characters per call, and strip `?`, `&` and `=` from text first: the tool output drops long or query-like strings.
- A frozen renderer after a CDP timeout: re-read the stored value rather than re-scraping.
- The like label reads like "1,847 Likes. Like"; parse the number, keep the raw label in `x-sources.json`.

## What to write
- `x-sources.json`: `{posts: [{url, author, date, views, likes, reposts, bookmarks, site}], replies: [{post, url, likes, gist}]}`. Every number the report prints comes from here. `gist` is your paraphrase; quote at most one short line in the whole report.
- `sites*.json`: `[[slug, url], ...]`, one list per source, so the report can say where each site came from.
