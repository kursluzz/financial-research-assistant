# Answer evaluation: the golden and regression sets

Status: runs of 2026-12-23 on the four candidate models of the
[model comparison](model-eval.md#choosing-a-model), 21 questions twice each.

The model comparison ran 17 models on the first 9 of these questions. This set adds 12, to find
what that one missed: wrong behaviour on questions the first set did not ask, and defects in
the agent itself. It found two in the agent and the citation check, fixed before the runs below.

## Two levels

- **Golden:** the two example questions, with the facts an answer must have: R&D at 9.56% (or
  9.6%) of net sales, a statement that the filing does not rank its risk factors (so the answer
  says how it chose three), sources in Item 1A; Apple's gross margin of 48.8%, a cited web source
  for Microsoft, Microsoft named, and the MD&A's reason "higher costs, including memory".
  `make golden` asks both live and fails if a check fails; `tests/e2e` runs the same flow with a
  scripted model in CI.
- **Regression:** 19 more questions in
  [tests/eval/answer_questions.toml](../../tests/eval/answer_questions.toml), each figure checked
  against the filing's XBRL facts or printed tables:

| Kind | Questions |
| --- | --- |
| A figure from a statement | net sales, diluted EPS, dividends per share, effective tax rate, employees |
| A calculation | operating margin, net income growth, R&D growth, share of sales from the United States |
| Segments and products | Services growth, Greater China, Products and Services gross margins, iPad sales, Americas operating income |
| Where something is | the page of Item 1C (cybersecurity), the auditor and its tenure (the auditor's report) |
| Not in the filing | revenue in Antarctica |
| The web | the current stock price; market capitalization against shareholders' equity |

The checks are the comparison's (status, figures, cited sections, a cited web source, tools,
"not reported"), plus `mentions`: words an answer must contain, case ignored.

## Results

42 answers per model; list prices, no prompt caching. Full report, every question by model and
every failed check: [answer-eval/report.md](answer-eval/report.md).

| Model | Provider | Price in / out ($/M) | Passed | Checks | Answered / partial / failed | Cost per answer | vs baseline | Time per answer | Re-asked (throttled) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MiniMax M2.1 | bedrock | 0.3 / 1.2 | 41/42 | 99% | 41 / 1 / 0 | $0.0072 | - | 11 s | 0 |
| Claude Haiku 5.5 | anthropic | 0.1 / 0.5 | 39/42 | 98% | 39 / 3 / 0 | $0.0040 | - | 7 s | 0 |
| Kimi K2.5 | bedrock | 0.6 / 3 | 38/42 | 96% | 41 / 1 / 0 | $0.0113 | - | 5 s | 0 |
| Ministral 3 14B | bedrock | 0.2 / 0.2 | 36/42 | 93% | 42 / 0 / 0 | $0.0068 | - | 5 s | 0 |

- **Every remaining failure is the model's.** Claude Haiku 5.5's three are on web questions:
  share prices and a market value written without a citation, and a share count cited to the
  wrong source. Kimi K2.5 twice gave the pages of the cybersecurity risk factor (12-13) for
  Item 1C (page 20). MiniMax M2.1 once cited table cells (`[cell:t00459/r1/c3]`) instead of the source ids, which cite nothing. Ministral 3 14B
  never says that the filing does not rank its risk factors, and missed the employee count and
  the segment margins.
- **The ranking holds** against the comparison: the same four models lead, and Claude Haiku 5.5
  stays the cheapest per answer.
- **One run differs from the next.** On the same code Claude Haiku 5.5 passed 42 of 42 in one
  run and 39 of 42 in this one; a difference of a few answers is noise at this size.

## Defects found

- **Claude 5 models refused calls once the tool budget was used** (HTTP 400, "the block is bound
  to a different conversation"). The agent added the budget note to the system prompt; Claude 5
  models bind their thinking to the conversation before it, so the next call failed and the turn
  ended `failed`. The note is now a message appended to the turn, and a test checks that every
  model call of a turn extends the one before. Reproduced live twice of twice on the old code,
  not once after the fix.
- **The citation check refused a percentage written from a ratio.** Claude Haiku 5.5 computes a
  margin as a ratio (0.4879) and writes 48.8%, or a gap of two ratios as 19.2 points; the check
  compared 48.8 with 0.4879 and reported a correct figure as unsupported, which the correction
  could not fix (Langfuse traces). A ratio, or a sum or difference of ratios, now also supports
  the figure times 100.
- **Two of the new questions were checked too strictly** ("by how much" answered in dollars or
  only as a percentage) and were loosened, the second by rescoring the saved answers.

## Golden stability

Each golden question was asked 16 times on Claude Haiku 5.5 after the fixes. The first passed
16 of 16, the second 14 of 16: in the two others an uncited list item ("Products gross margin
was 39.3%, up from 36.8%") or a gap rounded from rounded inputs survived the correction, and the
answer ended `partial`, with the problem shown. So `make golden` can fail on a correct
installation about one run in eight; a second correction round was tried and made no
difference, since none of those answers needed it.

## Cost

The runs on this page cost $1.23; with the runs before the fixes and the golden repeats, the
answer evaluation cost $4.05 on 2026-12-23.

## Run it

```bash
make golden                                         # GOLDEN_MODEL=kimi-k2.5 for Bedrock
fin-assist eval-answers --model haiku-5.5-anthropic --repeats 2 --results docs/research/answer-eval
fin-assist eval-answers --results docs/research/answer-eval   # rebuild the report only
```
