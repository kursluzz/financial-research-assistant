# Parser evaluation: EdgarTools and sec-parser

December 2026. Filings: Apple 10-K for the fiscal year ended 2026-09-26 (accession
0000320193-26-000026) and Microsoft 10-K for the fiscal year ended 2026-06-30 (accession
0001193125-26-323660), both inline XBRL HTML. The decision is in
[ADR 0006](../adr/0006-edgartools-behind-an-adapter.md). The second filing was used to judge the
libraries on a different layout; the implementation itself targets Apple's 10-K (see the ADR's
scope).

## Libraries

| | EdgarTools | sec-parser |
| --- | --- | --- |
| Version tested | 6.7.0 | 0.58.1 (PyPI) and the main branch |
| Maintenance | many releases a month | no longer maintained |
| 10-K support | yes | main branch only |
| Licence | MIT | MIT |

## Results

| | EdgarTools | sec-parser (main branch) |
| --- | --- | --- |
| Parts and Items, Apple | 23 of 23 | 23 of 23 |
| Parts and Items, Microsoft | 23 and signatures | several start at running page headers |
| Headings below Items | no (flat) | partial, from styles |
| Risk-factor headings | no; recoverable from block styles | no |
| Tables (Apple / Microsoft) | 68 / 88, every `<table>` | 53 / 82, not audited |
| Inline XBRL facts | yes, linked to table cells | no |
| Page numbers | no | no |
| References such as "see Note 8" | no | no |
| Text coverage, 5-word shingles of visible text | 99.1% / 98.5% | 94.9% / 97.7% |

XBRL values from EdgarTools matched an independent conversion of the tagged values in 2,637 of
2,637 comparisons, negative signs included.

## Observations

On Apple, which shaped the implementation:

- Item 1A holds 28 risk factors in 5 categories, not ranked. Risk headings are bold italic
  paragraphs followed by their explanation; categories are short emphasised phrases followed by
  a risk heading. Detection scores structure and style together rather than one style.
- EdgarTools keeps the page footers ("Apple Inc. | 2026 Form 10-K | 5"), so printed page numbers
  come from the last block of each page; a footer counts only if its numbers run in sequence.
- XBRL facts and table numbers differ: the MD&A operating-expense table is not tagged; the tagged
  R&D figure is in the income statement. Untagged tables get their scale from the text around
  them ("dollars in millions").
- Facts that share a concept need filters: R&D is `us-gaap:ResearchAndDevelopmentExpense` without
  dimensions for the fiscal-year period; segment facts of the same concept have other values.

On Microsoft, which a future filer would have to handle and the current rules do not:

- running page headers ("PART I", "Item 1A") on every page;
- Item headings split across spans ("ITEM 1A. RIS" + "K FACTORS");
- risk headings that are bold only, or run into the first sentence of a paragraph, and
  categories in plain capitals;
- page footers that hold only the number, which EdgarTools drops.
