# ai-mention-meter

ChatGPT, Perplexity, Gemini, Claude에게 구매 의도 질문을 던져서 내 브랜드가 답변에 나오는지,
내 도메인이 인용되는지 세는 CLI입니다. 표준 라이브러리만 씁니다.

측정 방법과 해석은 가이드에 더 자세히 적어 두었습니다.
[우리 SaaS가 ChatGPT에서 언급되는지 확인하는 방법](https://seo.sdk-kim-builds.com/guides/measure-ai-mention/)

## 왜 만들었나

AI 검색에서 우리 제품이 추천되는지 알고 싶었습니다. 손으로 열 번 물어보는 식으로는 숫자가 안 나왔습니다.
같은 질문도 돌릴 때마다 답이 달라지기 때문입니다. 그래서 질문 목록을 정해 두고 엔진마다 여러 번 돌려
비율로 보는 쪽으로 바꿨습니다. 자사 제품 세 개를 이 방식으로 재 보니 언급률이 55%, 2%, 0%로 갈렸습니다.
어디를 손봐야 하는지가 그 표에서 바로 보였습니다.

이 도구는 두 가지를 구분해서 셉니다.

- **언급**: 답변 본문에 브랜드 이름이 나왔는지
- **인용**: 답변이 근거로 든 링크에 우리 도메인이 있는지

둘은 같이 움직이지 않습니다. 이름은 불러 주는데 우리 사이트는 안 보는 엔진이 있습니다. 그 반대도 있습니다.

## 빠른 시작

```bash
git clone <this-repo> && cd ai-mention-meter
pip install -e ".[dev]"
export OPENROUTER_API_KEY=...        # https://openrouter.ai

# 돈 쓰기 전에 호출 계획부터 봅니다
python -m ai_mention_meter run --targets examples/smoke.json --engine perplexity --dry-run

# 실제 측정. 질문 2개 x 엔진 1개 x 1회 = 답변 2건, 약 $0.01
python -m ai_mention_meter run --targets examples/smoke.json \
    --engine perplexity --repeats 1 --outdir out
```

`out/` 에 세 가지가 떨어집니다. 원본 응답 `raw-*.jsonl`, 집계 `*.json`, 사람이 읽는 `*.md` 입니다.
`raw-*.jsonl` 에는 답변 본문이 그대로 들어가니 커밋하지 마세요. `.gitignore` 에 이미 넣어 두었습니다.

### 질문 파일

```json
{
  "popupq": {
    "domains": ["popupq.io"],
    "brand_names": ["popupq", "Popup Q", "팝업큐"],
    "questions": ["팝업스토어 웨이팅 시스템 추천해줘", "..."]
  }
}
```

`brand_names` 를 주면 안전한 정규식을 만들어 줍니다. 직접 쓰고 싶으면 `brand_patterns` 에 정규식을,
일반 명사와 겹쳐서 빼야 할 문맥이 있으면 `exclude_patterns` 를 넣습니다.
질문은 **브랜드명을 넣지 말고** 짓습니다. 우리를 모르는 사람이 묻는 말이어야 측정이 됩니다.

### 명령

| 명령 | 하는 일 |
|---|---|
| `run` | 측정하고 집계까지 합니다. `--dry-run` 으로 호출 수와 예상 비용을 먼저 봅니다 |
| `score` | 이미 받아 둔 `raw-*.jsonl` 을 다시 채점합니다. 패턴을 고쳤을 때 재호출 없이 씁니다 |
| `lint` | 브랜드 패턴이 거짓 양성을 낼지 미리 봅니다 |

엔진은 `--engine perplexity` 처럼 이름만 주거나 `--engine myengine=vendor/model` 로 직접 지정합니다.
OpenRouter에 있는 모델이면 됩니다.

## 겪어 보고 알게 된 것

이 세 가지 때문에 숫자가 틀렸습니다. 고친 내용을 테스트로 묶어 두었습니다.

### 1. 조사가 붙으면 `\b` 가 브랜드를 놓칩니다

한국어 답변은 영문 브랜드명에 조사를 바로 붙여 씁니다. "remm은 회의록 앱입니다" 같은 식입니다.
파이썬 `re` 는 한글 음절을 단어 문자로 취급하므로 `\bremm\b` 가 이 문장을 잡지 못합니다.
언급률이 0%로 나와서 한참 들여다봤습니다. 단어 경계를 ASCII 전용 전후방 탐색으로 바꿔서 해결했습니다.

```python
r"(?<![A-Za-z0-9])remm(?![A-Za-z0-9])"   # "remm은" 은 잡고 "programme" 은 안 잡습니다
```

### 2. 일반 약어를 브랜드 패턴으로 쓰면 거짓 양성이 쏟아집니다

브랜드명이 `SEO` 라고 하면 "SEO 전략은 콘텐츠 품질이 핵심입니다" 같은 문장이 전부 언급으로 잡힙니다.
우리 얘기가 아닌데 숫자가 올라갑니다. `lint` 가 이런 패턴을 미리 경고합니다. `exclude_patterns` 로
문맥을 빼면 됩니다. 테스트에 거짓 양성이 실제로 난다는 사실 자체를 고정해 두었습니다.

### 3. 중계 링크를 못 풀면 인용률이 거짓으로 내려갑니다

Gemini는 인용 주소를 `vertexaisearch.cloud.google.com` 중계 링크로 돌려줍니다.
처음 측정에서 Gemini 인용이 0/30으로 나왔습니다. 노출이 아예 없는 줄 알았습니다.
중계 링크를 원주소로 풀어 보니 **17/29**였습니다. 자사 제품 전체 인용률도 44%에서 58.8%로 올라갔습니다.

그래서 인용 판정을 세 값으로 둡니다. 인용됨, 인용 안 됨, 그리고 판정 불가입니다.
복원하지 못한 답변은 분모에서 뺍니다. 이걸 0으로 세면 해당 엔진 인용률이 통째로 잘못 나옵니다.

## 비용

실측입니다. 자사 제품 세 개를 질문 10개 x 엔진 4개 x 반복 3회로 돌려 답변 358건을 받았습니다.
OpenRouter 과금 합계가 $21.36이었습니다. 답변 1건 평균 $0.0597입니다.

| 엔진 | 모델 | 답변 1건 평균 | 답변 수 |
|---|---|---|---|
| perplexity | `perplexity/sonar` | $0.0059 | 90 |
| chatgpt | `openai/gpt-6.2-sol` | $0.0604 | 89 |
| gemini | `google/gemini-4-carbon` | $0.0736 | 90 |
| claude | `anthropic/claude-sonnet-5.5` | $0.0991 | 89 |

브랜드 하나를 기본 설정으로 재면 답변 120건에 약 $7입니다. Perplexity만 쓰면 같은 분량이 $0.7 정도입니다.
언급률 순위도 크게 다르지 않았습니다. 처음에는 Perplexity로 자주 돌려 추세를 봅니다.
엔진별 차이를 봐야 할 때만 네 개를 전부 켜는 쪽을 권합니다.

싼 모델로 바꾸면 비용이 준다는 보장은 없었습니다. 저가 모델 비교를 따로 돌려 봤는데
웹 검색을 많이 돌리는 모델은 1건당 $0.18까지 올라갔습니다. 모델 등급보다 검색 호출량이 영향이 큽니다.

## 예시 출력

`examples/popupq-2026-12-01.md` 는 자사 제품 Popup Q의 실제 측정 결과입니다.
집계 수치만 담았고 답변 본문과 개별 인용 주소는 넣지 않았습니다. 같은 파일의 `.json` 이 기계용입니다.

```
- 브랜드 언급 66/120 (55%)
- 도메인 인용 70/119 (58.8%)

| 엔진 | 답변 | 언급 | 언급률 | 인용 | 인용률 |
|---|---|---|---|---|---|
| perplexity | 30 | 22/30 | 73.3% | 24/30 | 80% |
| chatgpt | 30 | 19/30 | 63.3% | 18/30 | 60% |
| claude | 30 | 12/30 | 40% | 11/30 | 36.7% |
| gemini | 30 | 13/30 | 43.3% | 17/29 | 58.6% |
```

질문별 표에서 언급 0건인 줄이 작업 목록입니다. 그 질문에 답할 페이지가 없거나 있어도 엔진이 찾지 못하는 상태입니다.

## 들어 있지 않은 것

- **네이버 AI 브리핑 수집**: 우리 운영 쪽에 붙어 있지만 스크래핑 구조가 자주 바뀌어서 뺐습니다.
- **구독 CLI 경유 호출**: `codex`, `claude` 커맨드로 묻는 경로를 쓰고 있는데
  로그인 상태와 로컬 설정에 많이 기댑니다. 다른 사람 기계에서 그대로 돌 것 같지 않아 뺐습니다.
- **경쟁 브랜드 추출, 순위 집계, 리포트 발행, 스케줄링**: 운영 파이프라인에 묶여 있어 뺐습니다.

## 테스트

```bash
pip install -e ".[dev]"
TZ=UTC python -m pytest -q      # 22 passed
```

채점 회귀 테스트가 위에 적은 세 가지 사고를 전부 재현합니다. 집계 쪽은 판정 불가 행이
분모에서 제대로 빠지는지, 리포트에 비율 대신 "측정 불가"가 찍히는지 봅니다.

## 라이선스

MIT. Copyright (c) 2026 Nullpointer Studio.

---

## English

`ai-mention-meter` asks buying intent questions to ChatGPT, Perplexity, Gemini and Claude through
OpenRouter, then counts two things separately: whether your brand name appears in the answer text
(mention) and whether your domain shows up in the answer's citations (citation). Standard library only.

```bash
pip install -e ".[dev]"
export OPENROUTER_API_KEY=...
python -m ai_mention_meter run --targets examples/smoke.json --engine perplexity --repeats 1
```

Three things we got wrong first, now covered by tests:

1. `\bbrand\b` misses Latin brand names in Korean text, because Korean particles attach directly
   and Python treats Hangul syllables as word characters. Use ASCII only lookarounds instead.
2. Generic acronyms as brand patterns produce false positives. `lint` warns, `exclude_patterns` fixes.
3. Gemini returns citations as `vertexaisearch.cloud.google.com` relay links. Resolve them, and treat
   unresolved ones as unknown rather than not cited. For our own product this moved Gemini citations
   from 0/30 to 17/29.

Measured cost on OpenRouter, 358 answers: $21.36 total, $0.0597 per answer.
Perplexity Sonar averaged $0.0059 per answer, roughly ten times cheaper than the others.

Guide in Korean: https://seo.sdk-kim-builds.com/guides/measure-ai-mention/

MIT licensed.
