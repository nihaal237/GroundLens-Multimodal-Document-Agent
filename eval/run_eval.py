"""
Evaluation against DocVQA (or any small hand-labeled question/answer set).
Uses ANLS (Average Normalized Levenshtein Similarity), the standard DocVQA metric.
"""
import json
import argparse
from Levenshtein import distance as levenshtein_distance

from retrieval.vector_store import DocumentStore
from agent.graph import ingest_document, ask


def anls_score(prediction: str, ground_truths: list[str]) -> float:
    prediction = prediction.strip().lower()
    best = 0.0
    for gt in ground_truths:
        gt = gt.strip().lower()
        max_len = max(len(prediction), len(gt))
        if max_len == 0:
            sim = 1.0
        else:
            sim = 1 - (levenshtein_distance(prediction, gt) / max_len)
        sim = sim if sim >= 0.5 else 0.0
        best = max(best, sim)
    return best


def run_eval(eval_set_path: str, pdf_dir: str) -> dict:
    with open(eval_set_path) as f:
        eval_set = json.load(f)

    stores: dict[str, DocumentStore] = {}
    results = []

    for item in eval_set:
        pdf_path = f"{pdf_dir}/{item['pdf_file']}"
        if pdf_path not in stores:
            store = DocumentStore(collection_name=item["pdf_file"], persist_dir="./chroma_db_eval")
            store.reset()
            ingest_document(pdf_path, store)
            stores[pdf_path] = store

        result = ask(pdf_path, item["question"], stores[pdf_path])
        score = anls_score(result["answer"] or "", item["answers"])

        results.append({
            "pdf_file": item["pdf_file"],
            "question": item["question"],
            "predicted": result["answer"],
            "ground_truth": item["answers"],
            "anls": round(score, 3),
            "confidence": result["confidence"],
            "page_num": result["target_page"],
        })

    avg_anls = sum(r["anls"] for r in results) / len(results) if results else 0.0
    return {"average_anls": round(avg_anls, 3), "num_questions": len(results), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="eval/eval_set.json")
    parser.add_argument("--pdf-dir", default="test_data")
    args = parser.parse_args()

    report = run_eval(args.data, args.pdf_dir)

    print(f"\n{'='*50}")
    print(f"Average ANLS: {report['average_anls']}  ({report['num_questions']} questions)")
    print(f"{'='*50}\n")
    for r in report["results"]:
        flag = "✓" if r["anls"] >= 0.5 else "✗"
        print(f"{flag} [{r['anls']}] {r['question']}")
        print(f"    predicted: {r['predicted']!r}  |  expected: {r['ground_truth']}")

    with open("eval/eval_report.json", "w") as f:
        json.dump(report, f, indent=2)
    print("\nFull report written to eval/eval_report.json")
