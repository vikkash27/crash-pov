# Optional branch website check

Use this command only for a business open to the public. Start with a storefront name and full US address independently identified from a public storefront or business record. Do not supply Google Places fields, people, homes, private records, case data or credentials as search inputs. The operator checks provenance before opting in. A string filter cannot establish that a location is commercial.

This standalone tool writes nothing to the case, contacts list or report. It never contacts a business or resident. No live lookup runs from the app.

## Run manually

Try the synthetic example in the project environment. This reads no key and makes no request.

```sh
python3 web_sources.py --name 'Demo Cafe' --address '14 Example St, Exampleton, MA 02110'
```

For a live check, configure only the chosen provider’s server key. Use `TAVILY_API_KEY`, `PARALLEL_API_KEY` or `LINKUP_API_KEY` in the environment or the untracked `.env.local` beside the script. Environment values take precedence. Never put secrets on the command line.

Set `STORE` and `ADDRESS` to the independently checked public business details. Pick **one** command. Use `--provider parallel` for the same check via Parallel. Both flags are required. The provider receives the business name and address, and live use can incur fees.

```sh
python3 web_sources.py --name "$STORE" --address "$ADDRESS" --provider tavily --live --independent
```

```sh
python3 web_sources.py --name "$STORE" --address "$ADDRESS" --provider linkup --live --independent
```

| Provider | Request limit per invocation | Evidence used |
| --- | --- | --- |
| [Tavily Search](https://docs.tavily.com/documentation/api-reference/endpoint/search) and [Extract](https://docs.tavily.com/documentation/api-reference/endpoint/extract) | One basic search, then at most one basic extraction batch of up to three pages | Extracted text from matching URLs. A failed extraction yields no evidence for that URL. |
| [Parallel Search](https://docs.parallel.ai/search/search-quickstart) | One search, five results, at most three eligible pages | Each returned excerpt is examined independently. Never join fragments to form an address. |
| [Linkup Search](https://docs.linkup.so/pages/documentation/endpoints/search/reference) | One standard search, up to five results, at most three eligible pages | The source snippets returned by `searchResults`. Open the original page to check the snippet. |

There are no retries, automatic provider switches or generated answers. The adapters screen for an exact brand domain, a matching page title, a public HTTPS URL and a contiguous address including street number, street, any supplied suite, city, two-letter state and ZIP. They allow common street suffix abbreviations. Strict checks may miss franchises, aliases, unusual names, redirects and URLs containing query strings.

## Interpret the result

`needs_review` means a candidate survived the checks. Open each URL, confirm that the company operates the site and that the quoted address and phone belong to its current branch. Domain and title matches alone cannot prove ownership. The excerpt contains only the matched address and any adjacent phone. Missing, ambiguous, personal-looking or conflicting phone numbers are withheld. Do not call anyone.

`abstain` means no qualifying evidence was available. A provider or input error exits with an error message and no automatic retry.

The Python entry point is `web_sources.search(name, address, provider='tavily', independent=True)`. Passing `independent=True` authorises a live request. Omitting it raises a validation error. The result is a list of dictionaries with `url`, `title`, `excerpt`, `phone`, `address_match=True` and `review_required=True`. The phone is an empty string when withheld. The caller must treat the returned text as untrusted and escape it before display.

Run `python3 -m unittest -v test_web_sources` for offline tests with mocked credentials and provider responses. We tested the providers on [Apple Fifth Avenue](https://www.apple.com/retail/fifthavenue/). Linkup and Parallel each supplied a matching address and phone, checked against the official page. Parallel initially withheld the branch because the indexed excerpt joined the state and ZIP, used a Markdown phone link and included a tracking parameter. The final test handled all three without accepting a conflicting phone or concatenating separate excerpts. Tavily returned the right page, but its extraction omitted the address so the adapter withheld it. One test does not predict broader coverage.

Run `python3 storefronts.py --provider linkup` to start from an [independent public storefront](OPEN_BUSINESS.md). Enter a point, select one record, check its linked source and confirm before a paid search. Omit the provider flag for an unpaid listing review.
