from langchain_core.documents import Document

from app.rag.guidelines import static_documents

FEATURE_LABELS = {
    "duration_ms": "session duration",
    "total_dwell_ms": "total hover dwell time",
    "max_scroll_depth": "maximum scroll depth",
    "click_count": "total clicks",
    "meaningful_clicks": "clicks on interactive elements",
    "rage_clicks": "rage clicks",
    "form_abandons": "form abandonments",
    "tab_switches": "tab switches",
    "rapid_tab_switches": "rapid tab switches",
    "text_select_count": "text selections",
    "form_focus_ms": "time focused in form fields",
    "key_count": "keystroke count",
    "avg_mouse_velocity": "average mouse speed",
    "engagement_score": "engagement score",
    "friction_index": "friction index",
}
TOP_FEATURES = 10


def _pct(fraction: float) -> str:
    return f"{fraction * 100:.1f}%"


def _feature_label(name: str) -> str:
    if name.startswith("attention_"):
        return f"attention share in the {name.removeprefix('attention_')} section"
    return FEATURE_LABELS.get(name, name)


def _doc(kind: str, title: str, text: str) -> Document:
    return Document(page_content=text, metadata={"kind": kind, "title": title})


def build_documents(snapshot: dict) -> list[Document]:
    overview = snapshot["overview"]
    documents: list[Document] = []
    documents.extend(_overview_documents(overview))
    documents.extend(_persona_documents(snapshot["segments"], snapshot["model_metrics"]))
    documents.extend(_model_documents(snapshot["model_metrics"]))
    documents.extend(static_documents())
    return documents


def _overview_documents(overview: dict) -> list[Document]:
    kpis = overview["kpis"]
    sources = overview.get("data_sources", {})
    total = kpis["total_sessions"]
    alert_share = kpis["friction_alerts"] / total if total else 0.0
    source_text = ", ".join(f"{count} {name} events" for name, count in sorted(sources.items()))

    documents = [
        _doc(
            "kpi",
            "Overall KPIs",
            f"Overall KPIs. Total sessions: {total}. Conversion rate: {_pct(kpis['conversion_rate'])}. "
            f"Average engagement score: {kpis['avg_engagement_score']} out of 100. "
            f"Friction alerts: {kpis['friction_alerts']} sessions ({_pct(alert_share)} of all sessions). "
            f"Average session length: {kpis['avg_session_seconds']} seconds. "
            f"Underlying data: {source_text or 'no events'}.",
        )
    ]

    sections = overview["section_attention"]
    for row in sections:
        documents.append(
            _doc(
                "section",
                f"Section: {row['section']}",
                f"Section {row['section']} attention and drop-off. Average attention share: "
                f"{row['avg_attention_pct']}% of session time. Reach rate: {_pct(row['reach_rate'])} of "
                f"sessions spent at least 1 second in {row['section']}. Drop-off rate: "
                f"{_pct(row['drop_off_rate'])} of sessions that reached {row['section']} ended there "
                f"without converting. Conversion rate among sessions that reached {row['section']}: "
                f"{_pct(row['conversion_rate_when_reached'])}.",
            )
        )

    by_drop_off = sorted(sections, key=lambda r: r["drop_off_rate"], reverse=True)
    documents.append(
        _doc(
            "section_ranking",
            "Section drop-off ranking",
            "Page sections ranked by drop-off risk, highest first: "
            + "; ".join(
                f"{r['section']} {_pct(r['drop_off_rate'])} drop-off (reached by {_pct(r['reach_rate'])} of sessions)"
                for r in by_drop_off
            )
            + f". The highest drop-off risk is in the {by_drop_off[0]['section']} section."
            if by_drop_off
            else "No section data is available.",
        )
    )

    by_attention = sorted(sections, key=lambda r: r["avg_attention_pct"], reverse=True)
    documents.append(
        _doc(
            "section_ranking",
            "Section attention ranking",
            "Page sections ranked by average attention share, highest first: "
            + "; ".join(f"{r['section']} {r['avg_attention_pct']}%" for r in by_attention)
            + f". The section holding the most attention is {by_attention[0]['section']}."
            if by_attention
            else "No section data is available.",
        )
    )

    funnel = overview["funnel"]
    documents.append(
        _doc(
            "funnel",
            "Conversion funnel",
            "Conversion funnel by stage: "
            + "; ".join(
                f"{s['stage']} reached by {s['sessions']} sessions ({_pct(s['rate'])} of all sessions, "
                f"{_pct(s['drop_off_from_previous'])} drop-off from the previous stage)"
                for s in funnel
            )
            + ".",
        )
    )
    return documents


def _persona_documents(segments: dict, model_metrics: dict) -> list[Document]:
    rows = segments["segments"]
    documents = [
        _doc(
            "persona",
            f"Persona: {r['persona']}",
            f"Persona {r['persona']}. {r['sessions']} sessions ({_pct(r['share'])} of all sessions). "
            f"Average engagement score: {r['avg_engagement_score']} out of 100. Average friction index: "
            f"{r['avg_friction_index']}. Average session length: {r['avg_duration_s']} seconds. Average "
            f"maximum scroll depth: {r['avg_scroll_depth']}%. Conversion rate: {_pct(r['conversion_rate'])}.",
        )
        for r in rows
    ]
    ranked = sorted(rows, key=lambda r: r["conversion_rate"], reverse=True)
    documents.append(
        _doc(
            "persona_comparison",
            "Persona comparison",
            "Persona comparison, ordered by conversion rate: "
            + "; ".join(
                f"{r['persona']} converts at {_pct(r['conversion_rate'])} with engagement "
                f"{r['avg_engagement_score']}, friction index {r['avg_friction_index']}, session length "
                f"{r['avg_duration_s']} seconds and scroll depth {r['avg_scroll_depth']}%"
                for r in ranked
            )
            + "."
            if ranked
            else "No persona data is available.",
        )
    )
    silhouette = segments.get("silhouette_score")
    if silhouette is not None:
        documents.append(
            _doc(
                "persona_quality",
                "Clustering quality",
                f"Clustering quality. The K-Means segmentation into 4 personas has a silhouette score "
                f"of {silhouette} on a scale from -1 to 1, where higher means better separated clusters.",
            )
        )
    return documents


def _model_documents(model_metrics: dict) -> list[Document]:
    if not model_metrics.get("trained"):
        return []
    model = model_metrics["conversion_model"]
    tn, fp = model["confusion_matrix"][0]
    fn, tp = model["confusion_matrix"][1]
    documents = [
        _doc(
            "model",
            "Conversion model performance",
            f"Conversion model performance and accuracy: how well the model predicts conversion. The "
            f"Random Forest classifier, evaluated on a held-out test set of {model['n_test']} sessions (trained on {model['n_train']}), has ROC-AUC {model['roc_auc']}, "
            f"precision {model['precision']}, recall {model['recall']} and F1 score {model['f1']}. "
            f"Confusion matrix: {tn} true negatives, {fp} false positives, {fn} false negatives, "
            f"{tp} true positives. The share of converting sessions in the data is {_pct(model['positive_rate'])}.",
        )
    ]

    importances = model["feature_importances"]
    top = importances[:TOP_FEATURES]
    documents.append(
        _doc(
            "importance",
            "Top conversion drivers",
            "Top drivers of conversion by Random Forest feature importance, highest first: "
            + "; ".join(
                f"{i}. {_feature_label(item['feature'])} ({item['feature']}) {item['importance']}"
                for i, item in enumerate(top, start=1)
            )
            + ".",
        )
    )

    section_features = [item for item in importances if item["feature"].startswith("attention_")]
    if section_features:
        documents.append(
            _doc(
                "importance",
                "Section importance for conversion",
                "Page sections ranked by how strongly their attention share predicts conversion "
                "(Random Forest feature importance), highest first: "
                + "; ".join(
                    f"{item['feature'].removeprefix('attention_')} {item['importance']}"
                    for item in section_features
                )
                + ".",
            )
        )
    return documents

