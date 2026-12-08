from langchain_core.documents import Document

_GUIDELINES = (
    (
        "Reducing pricing page drop-off",
        "When many sessions end on the pricing section, shorten the plan comparison to the few "
        "differences that matter, state the total cost up front, and place answers to common "
        "objections (cancellation, billing, limits) beside the plans instead of only in the FAQ.",
    ),
    (
        "Reducing checkout abandonment",
        "Checkout abandonment usually falls when the form asks for fewer fields, offers guest "
        "checkout, shows the full price before the last step, validates inline instead of after "
        "submit, and keeps trust signals (payment methods, refund terms) next to the button.",
    ),
    (
        "Fixing rage clicks",
        "Rage clicks mean an element looks interactive but does not respond, responds slowly, or "
        "points to a broken target. Check click targets, add loading and disabled states, and "
        "make non-interactive elements stop looking like buttons.",
    ),
    (
        "Handling frequent tab switching",
        "Rapid tab switching suggests visitors are comparing alternatives or looking for missing "
        "information. Put comparison data and key specifics on the page, and make the next step "
        "easy to resume with a visible, persistent call to action.",
    ),
    (
        "Improving low scroll depth",
        "If most visitors never scroll past the hero, state the value proposition and primary "
        "action above the fold, tighten the headline, and give a visual cue that more content "
        "follows.",
    ),
    (
        "Converting quick bounces",
        "Quick bounces often come from a mismatch between the promise that brought the visitor "
        "and the first screen, slow loading, or an unclear headline. Align the hero message with "
        "the traffic source and reduce the first screen to one clear action.",
    ),
    (
        "Converting deep readers",
        "Visitors who read at length but do not convert usually need a nearer call to action. "
        "Add a contextual action after each major section, use a sticky action bar, and place "
        "social proof close to the decision points.",
    ),
    (
        "Reducing form abandonment",
        "Form abandonment drops when fields are limited to what is needed, labels and error "
        "messages are specific, autofill works, and long forms are split into short steps with "
        "visible progress.",
    ),
    (
        "Using FAQ attention as a signal",
        "High attention on the FAQ section points to unanswered objections earlier on the page. "
        "Move the most-read answers into the sections where the doubt arises, such as pricing or "
        "checkout.",
    ),
    (
        "Placing social proof",
        "Testimonials work best near the moment of doubt. If the testimonials section gets little "
        "attention but pricing drop-off is high, test moving customer quotes next to the plans.",
    ),
)

_DEFINITIONS = (
    (
        "Metric definition: attention share",
        "Attention share for a section is the time visitors spent hovering in that section divided "
        "by the total session time. Reach rate is the share of sessions with at least 1 second of "
        "dwell in the section.",
    ),
    (
        "Metric definition: drop-off rate",
        "Drop-off rate for a section is the share of sessions that reached the section and ended "
        "there without converting. Higher values mean more visitors leave at that point.",
    ),
    (
        "Metric definition: engagement score",
        "Engagement score runs from 0 to 100 and combines dwell time (40 percent, saturating at "
        "2 minutes), scroll depth (30 percent) and meaningful clicks on interactive elements "
        "(30 percent, saturating at 8).",
    ),
    (
        "Metric definition: friction index",
        "Friction index is 2 times rage clicks, plus 1.5 times form abandonments, plus rapid tab "
        "switches. Sessions with a friction index of 4 or more are counted as friction alerts.",
    ),
    (
        "Metric definition: personas",
        "Personas come from K-Means clustering of session behavior into four groups: High-Intent "
        "Buyer, Deep Reader, Friction / Confused and Quick Bounce. The silhouette score measures "
        "how well separated the clusters are, from -1 to 1, where higher is better.",
    ),
)


def static_documents() -> list[Document]:
    documents = [
        Document(page_content=f"{title}. {text}", metadata={"kind": "guideline", "title": title})
        for title, text in _GUIDELINES
    ]
    documents.extend(
        Document(page_content=f"{title}. {text}", metadata={"kind": "definition", "title": title})
        for title, text in _DEFINITIONS
    )
    return documents
