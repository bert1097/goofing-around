I need to check quotes in a research dataset. Each row of the attached CSV has a claim about who called an NFL team's defense, a URL and a quote that's supposed to be on that page.

For each row, open the URL and check:
1. Does the page load? (If it's paywalled or gone, say so.)
2. Is the quote on the page word for word? If not, is there close wording? Copy the actual sentence from the page.
3. Does the page support the claim, including the season and any week of change?

Don't search for other pages, and don't fix the claim. Just report what this page says.

Answer with one CSV code block, with these columns:
id,page_loads,quote_found,actual_text,supports_claim,notes

- page_loads: yes, paywalled, error or redirected
- quote_found: exact, close or no
- actual_text: the matching sentence copied from the page (empty if none)
- supports_claim: yes, partly or no
