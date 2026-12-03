#!/usr/bin/env python3
"""ai-mention-meter CLI.

    python -m ai_mention_meter run     --targets questions.json --outdir out
    python -m ai_mention_meter score   --raw out/raw-xxx.jsonl --targets questions.json
    python -m ai_mention_meter lint    --targets questions.json
"""
import argparse
import concurrent.futures as cf
import datetime
import json
import os
import sys

from . import __version__, engines as engines_mod, redirects
from .aggregate import aggregate
from .report import to_markdown
from .scoring import Brand, score_records


def _log(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


def load_targets(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict) or not raw:
        raise SystemExit("%s: {\"브랜드키\": {...}} 형태여야 합니다" % path)
    return dict((k, Brand.from_dict(k, v)) for k, v in raw.items())


def parse_engines(items):
    if not items:
        return dict(engines_mod.DEFAULT_ENGINES)
    out = {}
    for it in items:
        if "=" in it:
            name, model = it.split("=", 1)
            out[name.strip()] = model.strip()
        else:
            name = it.strip()
            if name not in engines_mod.DEFAULT_ENGINES:
                raise SystemExit(
                    "엔진 %s 를 모릅니다. 이름=모델 로 주거나 %s 중에서 고르세요."
                    % (name, ", ".join(engines_mod.DEFAULT_ENGINES)))
            out[name] = engines_mod.DEFAULT_ENGINES[name]
    return out


def measure(brand, engines, repeats, concurrency, raw_path, max_tokens, dry_run=False):
    jobs = []
    for qi, q in enumerate(brand.questions):
        for en, model in engines.items():
            for rep in range(repeats):
                jobs.append({"site": brand.key, "qi": qi, "q": q,
                             "engine": en, "model": model, "rep": rep})
    if dry_run:
        _log("미리보기: 호출 %d건 (%d질문 x %d엔진 x %d회). 실행하려면 --dry-run 을 떼세요."
             % (len(jobs), len(brand.questions), len(engines), repeats))
        for j in jobs[:5]:
            _log("  %s / %s / rep%d" % (j["engine"], j["q"], j["rep"]))
        return []
    _log("호출 %d건 -> %s" % (len(jobs), raw_path))
    records = []
    with open(raw_path, "w", encoding="utf-8") as sink:
        with cf.ThreadPoolExecutor(concurrency) as ex:
            futs = {}
            for j in jobs:
                futs[ex.submit(engines_mod.ask, j["model"], j["q"],
                               max_tokens=max_tokens,
                               tag="measure:" + j["engine"])] = j
            done = 0
            for fu in cf.as_completed(futs):
                j = futs[fu]
                rec = dict(j)
                rec.update(fu.result())
                records.append(rec)
                sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
                sink.flush()
                done += 1
                if done % 5 == 0 or done == len(jobs):
                    _log("  %d/%d" % (done, len(jobs)))
    records.sort(key=lambda r: (r["qi"], r["engine"], r["rep"]))
    return records


def finish(brand, records, engines, outdir, stamp, resolve=True):
    if resolve:
        need, got = redirects.resolve_records(records)
        if need:
            _log("중계 인용 링크 %d개 중 %d개 복원" % (need, got))
    score_records(records, brand)
    result = aggregate(records, brand, list(engines), brand.questions)
    result["meta"] = {
        "tool": "ai-mention-meter",
        "version": __version__,
        "measured_at": stamp,
        "engines": dict(engines),
        "ledger": engines_mod.LEDGER.snapshot(),
    }
    base = os.path.join(outdir, "%s-%s" % (brand.key, stamp))
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    md = to_markdown(result)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    _log("저장: %s.json / %s.md" % (base, base))
    return result


def cmd_run(a):
    targets = load_targets(a.targets)
    engines = parse_engines(a.engine)
    os.makedirs(a.outdir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for key, brand in targets.items():
        if a.only and key != a.only:
            continue
        if not brand.questions:
            _log("%s: questions 가 비어 건너뜁니다" % key)
            continue
        for w in brand.lint():
            _log("패턴 경고 %s: %s" % (key, w))
        raw_path = os.path.join(a.outdir, "raw-%s-%s.jsonl" % (key, stamp))
        records = measure(brand, engines, a.repeats, a.concurrency, raw_path,
                          a.max_tokens, dry_run=a.dry_run)
        if not records:
            continue
        finish(brand, records, engines, a.outdir, stamp, resolve=not a.no_resolve)
    return 0


def cmd_score(a):
    targets = load_targets(a.targets)
    with open(a.raw, encoding="utf-8") as f:
        records = [json.loads(l) for l in f if l.strip()]
    keys = {r.get("site") for r in records if r.get("site")}
    key = a.only or (sorted(keys)[0] if keys else None)
    if key not in targets:
        raise SystemExit("raw 의 브랜드키 %s 를 targets 에서 못 찾았습니다" % key)
    brand = targets[key]
    records = [r for r in records if r.get("site", key) == key]
    engines = {}
    for r in records:
        engines.setdefault(r.get("engine"), r.get("model"))
    os.makedirs(a.outdir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    finish(brand, records, engines, a.outdir, stamp, resolve=not a.no_resolve)
    return 0


def cmd_lint(a):
    targets = load_targets(a.targets)
    bad = 0
    for key, brand in targets.items():
        ws = brand.lint()
        print("%s: 패턴 %d개, 도메인 %s, 질문 %d개"
              % (key, len(brand.patterns), ", ".join(brand.domains), len(brand.questions)))
        for w in ws:
            print("  경고 %s" % w)
            bad += 1
    print("경고 %d건" % bad)
    return 0


def build_parser():
    ap = argparse.ArgumentParser(
        prog="ai-mention-meter",
        description="AI 답변에서 브랜드 언급과 도메인 인용을 측정합니다.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="측정하고 집계까지 한다")
    run.add_argument("--targets", required=True, help="질문·브랜드 정의 JSON")
    run.add_argument("--outdir", default="out")
    run.add_argument("--only", help="이 브랜드키만")
    run.add_argument("--repeats", type=int, default=3, help="질문당 반복 호출 수")
    run.add_argument("--engine", action="append",
                     help="엔진 이름 또는 이름=모델. 여러 번 줄 수 있다")
    run.add_argument("--concurrency", type=int, default=8)
    run.add_argument("--max-tokens", type=int, default=1500)
    run.add_argument("--no-resolve", action="store_true", help="중계 링크 복원 생략")
    run.add_argument("--dry-run", action="store_true",
                     help="호출 계획만 보여주고 돈을 쓰지 않는다")
    run.set_defaults(func=cmd_run)

    sc = sub.add_parser("score", help="저장된 raw jsonl 을 다시 채점·집계한다")
    sc.add_argument("--raw", required=True)
    sc.add_argument("--targets", required=True)
    sc.add_argument("--only")
    sc.add_argument("--outdir", default="out")
    sc.add_argument("--no-resolve", action="store_true")
    sc.set_defaults(func=cmd_score)

    li = sub.add_parser("lint", help="브랜드 패턴의 거짓 양성 위험을 점검한다")
    li.add_argument("--targets", required=True)
    li.set_defaults(func=cmd_lint)
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
