# 0006. EdgarTools for parsing, behind an adapter

Status: Accepted

## Context

The 10-K is inline XBRL HTML without `h1`-`h6` tags: headings are styled spans, page numbers are
in page footers, and the financial statements carry XBRL facts. Answers need the Part and Item of
every passage, the risk-factor headings, tables with their numbers, page numbers and the targets of
references such as "see Note 8".

Two libraries were compared on Apple's and Microsoft's FY2026 10-Ks
([summary](../research/parser-evaluation.md)). sec-parser is no longer maintained and its last
release has no 10-K parser. EdgarTools found every Item and every table on both filings, and its
XBRL values matched an independent conversion in all 2,637 comparisons. Neither library gives page
numbers, headings below the Items, risk-factor headings or reference targets.

## Decision

- Parse with EdgarTools (`edgar.documents`), pinned exactly (`edgartools==6.7.0`).
- Only `fin_assist/ingest/edgar_adapter.py` imports `edgar`. It turns the parsed document into our
  own raw model (blocks in document order with their style, tables as cells with colspans and
  fact ids, XBRL facts as `Decimal`s, section texts). Everything after the adapter works on that
  model.
- Our code adds what the library does not have: printed page numbers, running headers, sub-headings
  and risk factors, table normalisation, cross-references and chunking.
- The parser works on a copy of the HTML with page-end markers. The source file is only read.
- Parsing is offline: the company and filing objects that need SEC access are not used.

## Scope

The implementation targets Apple's 10-K. Its rules (page footers, risk-factor and category
headings, table units) and its acceptance tests are built and checked on that filing. Other
filers are outside the current scope: their layouts may need further classification and
normalisation rules, and supporting them now would add work and code without serving the
current goal.

EdgarTools is chosen as a foundation that other filers can build on: Item detection, table grids
and XBRL facts already work across filers, and the adapter with our own model keeps the rest of
the application independent of the library. Adding a filer would therefore not mean replacing
the parser or writing an SEC HTML parser of our own, but it may still need filer-specific rules
and its own acceptance tests. The choice is an investment in extensibility, not support for
every filer in this version.

## Consequences

- Item detection, table grids and inline XBRL transformations, the parts that vary most between
  filers, come from a library tested on many filings.
- The dependency is heavy for one parsing step: about 25 more packages and some 230 MB installed,
  pandas and pyarrow among them.
- EdgarTools releases often and has largely one maintainer. The exact pin and the acceptance tests
  on known facts (28 risk factors, R&D of $45,765 million, Item 1A on page 5) guard upgrades; the
  adapter keeps a replacement to one module.
- Library behaviour leaks through in places and is handled by our code: a paragraph comes as
  several text runs (split around "®"), and section offsets are not usable, so sections are
  located by their text. On other filers EdgarTools drops page footers that hold only a number,
  which our page-number rule would then have to read from the HTML.

## Alternatives

- **sec-parser**: unmaintained, and its 10-K parser exists only on the main branch. It cannot share
  an environment with EdgarTools (incompatible `lxml` ranges).
- **Our own parser on lxml or BeautifulSoup**: the smallest dependency footprint and every step
  explained, but Item detection, table grids and iXBRL transformations would have to be written
  and tested on several filers. The layer on top of the parser would be the same.
