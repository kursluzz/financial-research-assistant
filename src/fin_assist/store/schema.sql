-- The search index of parsed filings. Everything here is derived from the filing file.
--
-- `IF NOT EXISTS` makes creating the schema on an empty database repeatable, so indexing can
-- run this file every time. It does not migrate: when a definition here changes, existing
-- tables keep their old shape. Apply a change by rebuilding: `make db-reset`, then index again.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS filings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sha256 text NOT NULL UNIQUE,
    source_name text NOT NULL,
    company text,
    cik text,
    form text,
    period_end date,
    fiscal_year int,
    parser text NOT NULL,               -- e.g. "edgartools 6.7.0"
    embedding_model text NOT NULL,      -- e.g. "BAAI/bge-small-en-v1.5"
    diagnostics jsonb NOT NULL DEFAULT '[]',
    indexed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sections (
    filing_id bigint REFERENCES filings ON DELETE CASCADE,
    id text,                            -- e.g. "part_i_item_1a"
    part text NOT NULL,
    item text NOT NULL,
    title text NOT NULL,
    page_start int,
    page_end int,
    PRIMARY KEY (filing_id, id)
);

CREATE TABLE IF NOT EXISTS risk_items (
    filing_id bigint REFERENCES filings ON DELETE CASCADE,
    idx int,
    kind text NOT NULL CHECK (kind IN ('risk', 'category', 'unclassified')),
    text text NOT NULL,
    category text,                      -- for a risk: the category heading above it
    block_id text NOT NULL,
    page_start int,
    page_end int,
    PRIMARY KEY (filing_id, idx)
);

CREATE TABLE IF NOT EXISTS xbrl_facts (
    filing_id bigint REFERENCES filings ON DELETE CASCADE,
    id text,                            -- the fact's id in the filing, e.g. "f-91"
    concept text NOT NULL,
    value numeric,                      -- scale applied; NULL for non-numeric facts
    text_value text NOT NULL,
    unit text,
    decimals text,
    ixbrl_scale int,
    sign text,
    period_start date,
    period_end date,
    instant date,
    dimensions jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (filing_id, id)
);

CREATE TABLE IF NOT EXISTS doc_tables (
    filing_id bigint REFERENCES filings ON DELETE CASCADE,
    id text,                            -- e.g. "t00519"
    section_id text,
    title text,
    units_note text,
    page_start int,
    page_end int,
    data jsonb NOT NULL,                -- the whole table, as `fin-assist parse --tables` writes it
    PRIMARY KEY (filing_id, id),
    FOREIGN KEY (filing_id, section_id) REFERENCES sections
);

CREATE TABLE IF NOT EXISTS chunks (
    filing_id bigint REFERENCES filings ON DELETE CASCADE,
    id text,                            -- e.g. "c0048"
    kind text NOT NULL CHECK (kind IN ('text', 'table')),
    text text NOT NULL,
    embed_input text NOT NULL,          -- exactly what was embedded
    section_id text,                    -- NULL for the cover page and the contents
    section_path text[] NOT NULL,
    page_start int,
    page_end int,
    block_ids text[] NOT NULL,
    risk_index int,                     -- the risk factor the chunk belongs to; checked on write
    table_id text,
    xrefs jsonb NOT NULL DEFAULT '[]',
    -- Full text of the section path and the text, written with the row. Not a generated
    -- column: Postgres does not accept array_to_string() in one.
    tsv tsvector NOT NULL,
    embedding vector(384) NOT NULL,     -- BAAI/bge-small-en-v1.5
    PRIMARY KEY (filing_id, id),
    FOREIGN KEY (filing_id, section_id) REFERENCES sections,
    FOREIGN KEY (filing_id, risk_index) REFERENCES risk_items,
    FOREIGN KEY (filing_id, table_id) REFERENCES doc_tables
);

CREATE INDEX IF NOT EXISTS chunks_tsv ON chunks USING gin (tsv);
