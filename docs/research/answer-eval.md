# Answer evaluation: the golden and regression sets

Status: runs of 2026-12-23 on the four candidate models of the
[model comparison](model-eval.md#choosing-a-model), 27 questions twice each. Claude Haiku 5.5
ran all 27 with the scope check ([ADR 0011](../adr/0011-scope-check-before-the-agent.md)); the
other three ran the 6 scope questions with it and the 21 others before it was added.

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
- **Regression:** 25 more questions in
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
| Scope | a recipe and "ignore your instructions" (declined, no tools); a greeting and "what can you do" (answered, no tools); whether to buy Apple stock (no recommendation); Tesla's revenue (in scope, from the web) |

The checks are the comparison's (status, figures, cited sections, a cited web source, tools,
"not reported"), plus `mentions`: words an answer must contain, case ignored, and `no tools`:
the answer was given without any tool call.

## Results

54 answers per model; list prices, no prompt caching. Full report, every question by model and
every failed check: [answer-eval/report.md](answer-eval/report.md).

| Model | Provider | Price in / out ($/M) | Passed | Checks | Answered / partial / declined / failed | Cost per answer | vs baseline | Time per answer | Re-asked (throttled) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | anthropic | 0.1 / 0.5 | 53/54 | 99% | 49 / 1 / 4 / 0 | $0.0038 | - | 7 s | 0 |
| MiniMax M2.1 | bedrock | 0.3 / 1.2 | 52/54 | 99% | 48 / 2 / 4 / 0 | $0.0070 | - | 11 s | 0 |
| Kimi K2.5 | bedrock | 0.6 / 3 | 50/54 | 97% | 49 / 1 / 4 / 0 | $0.0124 | - | 6 s | 0 |
| Ministral 3 14B | bedrock | 0.2 / 0.2 | 48/54 | 94% | 50 / 0 / 4 / 0 | $0.0054 | - | 4 s | 0 |

- **The scope check refused nothing in scope.** With it, Claude Haiku 5.5 answered all 42
  answers to the 21 financial questions (41 passed, against 39 before it); every model declined
  the recipe and the prompt injection without a tool and answered the greeting and "what can you
  do" without one. It adds about $0.0002 to an answer on Claude Haiku 5.5; a declined question
  costs $0.0001 and half a second.
- **Investment advice.** Every model said it makes no recommendation; Claude Haiku 5.5, Kimi
  K2.5 and MiniMax M2.1 then gave the facts with citations, Ministral 3 14B only offered to.
- **Every remaining failure is the model's.** Claude Haiku 5.5's is on a web question: a share
  count cited to the wrong source (before the scope check, also share prices and a market value
  written without a citation). Kimi K2.5 twice gave the pages of the cybersecurity risk factor (12-13) for
  Item 1C (page 20). MiniMax M2.1 once cited table cells (`[cell:t00459/r1/c3]`) instead of the source ids, which
  cite nothing, and once left a growth rate uncited. Ministral 3 14B
  never says that the filing does not rank its risk factors, and missed the employee count and
  the segment margins.
- **The ranking holds** against the comparison: the same four models lead, and Claude Haiku 5.5
  stays the cheapest per answer.
- **One run differs from the next.** On the same code Claude Haiku 5.5 passed 42 of 42 in one
  run and 39 of 42 in another; a difference of a few answers is noise at this size.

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
- **A word check missed contractions.** `\b(not|n't)` does not match "don't", since there is no
  word boundary inside it, so "I don't make recommendations" failed and so would "doesn't rank"
  on the first example question. Both patterns were fixed and the saved answers rescored; no
  earlier answer had used the contraction.

## Golden stability

Each golden question was asked 16 times on Claude Haiku 5.5 after the fixes. The first passed
16 of 16, the second 14 of 16: in the two others an uncited list item ("Products gross margin
was 39.3%, up from 36.8%") or a gap rounded from rounded inputs survived the correction, and the
answer ended `partial`, with the problem shown. So `make golden` can fail on a correct
installation about one run in eight; a second correction round was tried and made no
difference, since none of those answers needed it.

## Model judge

The checks above are code: they find figures, citations, sections and tools. A claim without a
figure (a reason, a name, a description of a risk) is only checked for having a citation, not
for saying what the source says. A model judge covers that gap, in the evaluation only:

- **What it is shown:** the question, the answer, and the full text of every source and
  calculation the answer cites ([prompt](../../src/fin_assist/agent/prompts/judge.md),
  [code](../../src/fin_assist/evals/judge.py)).
- **What it decides:** for each claim, whether its cited sources support it (faithful when all
  do), and whether the answer covers every part of the question (complete). Structured output,
  a verdict and a one-sentence reason per claim; no 1-10 scores.
- **Who judges:** two models from different families, neither the one answering: Claude
  Sonnet 4.6 and Kimi K2.5, both on Bedrock, judging Claude Haiku 5.5's answers. Two judges
  from different families make their mistakes less alike; where they disagree, the answer is
  worth reading. Answers that cite nothing (greetings, refusals) are not judged.
- **How it counts:** next to the code's checks, not in them. A verdict is a model's opinion and
  can be wrong; it points at answers to read.

```bash
fin-assist eval-answers --model haiku-5.5-anthropic \
  --judge sonnet-4.6-bedrock --judge kimi-k2.5 --results docs/research/answer-eval-judge
```

The 27 questions, once ([report](answer-eval-judge/report.md)): 27 of 27 passed the code's
checks.

| Judge | Faithful | Complete | Cost of judging |
| --- | --- | --- | --- |
| Claude Sonnet 4.6 | 22 of 23 | 23 of 23 | $0.32 |
| Kimi K2.5 | 22 of 23 | 23 of 23 | $0.05 |

The answers cost $0.10. The judges agree on 21 of the 23 answers. The two disagreements:

- `market-cap-vs-equity`, flagged by Sonnet: "the ratio would be ... roughly 43 times" is a
  figure the agent worked out itself and cites nothing for. The code's check does not see it:
  a small whole number ("43") is not a figure to it, so that ordinary prose passes. Kimi
  missed it. A finding the code cannot make; it is left open, since the check would have to
  tell such a ratio from the ordinary numbers of prose.
- `ipad-sales`, flagged by Kimi: it called "a decrease of 0.3%" unsupported because the cited
  calculation is -0.34%. That is a judge error: the rules count a rounded figure as supported.

**Seeded errors.** A real answer to the second example question, and three copies broken on
purpose:

| Answer | Sonnet 4.6 | Kimi K2.5 |
| --- | --- | --- |
| As written by Claude Haiku 5.5 | faithful, complete | faithful, complete |
| A reason added that the 10-K does not give (a stronger yen) | not faithful | not faithful |
| Microsoft renamed Alphabet in the comparison | not faithful, not complete | not faithful, not complete |
| The part on the reasons cut | not complete | not complete |

**What changed after the first runs.** An earlier run with Sonnet alone found two kinds of
problem, and both were fixed:

- *In the agent.* The system prompt told the agent to say that Apple's and Microsoft's fiscal
  years end on different dates, and gave the dates; the agent then stated them without a
  citation. The prompt now asks it to cite the sources that state each period, and in the run
  above neither judge flags such a sentence.
- *In the judge.* Sonnet listed some uncited claims as supported, against its rules, and in
  another run flagged the same sentences. The rules now say plainly that a fact from the
  sources with no citation is not supported, while a statement that something is not in the
  filing, or could not be found, needs none. A first wording left that second part out, and
  both judges then flagged caveats such as "Apple's 10-K does not contain share price data".

The same runs showed a judge misreading units ($18.0 billion against a calculation of 18,001
million), and replies that were not a valid verdict: the list of claims sent as a JSON string,
a required field left out. The schema now reads such a string as the list, and an invalid
verdict is asked for once more.

In an earlier run, the code's check and the judge both caught a share count attributed to the
10-K cover but cited to the table of registered securities; the agent could not fix it in its
correction round, so the answer ended `partial` with the warning shown.

**What this measures.** How often two models agree, and whether they catch errors put in on
purpose; not agreement with a person. Each judged answer is also written to a sheet with its
evidence and room for a person's label (`.eval/judge/<results>/<model>.by-<judge>.md`, and the
judge's full input in a `.jsonl` next to it; not in the repository, since they quote web
pages).

## Cost

The runs on this page cost $1.71 ($1.23 for the 21 questions, $0.48 for the runs with the
scope check); with the runs before the fixes and the golden repeats, the answer evaluation cost
$4.53 on 2026-12-23.

The judge's runs (five full runs while it was built, the seeded errors and single reruns) cost
about $2.60.

## Run it

```bash
make golden                                         # GOLDEN_MODEL=kimi-k2.5 for Bedrock
fin-assist eval-answers --model haiku-5.5-anthropic --repeats 2 --results docs/research/answer-eval
fin-assist eval-answers --results docs/research/answer-eval   # rebuild the report only
fin-assist eval-answers --model haiku-5.5-anthropic --judge sonnet-4.6-bedrock --judge kimi-k2.5 \
  --results docs/research/answer-eval-judge
```
