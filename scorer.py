"""
Scoring engine for Google Alert stories.
Scores by recency and keyword match, then returns the top N suggestions.
"""

from datetime import datetime, timedelta, timezone


def score_stories(
    stories: list[dict],
    keywords: list[str],
    recency_cutoff_hours: int,
    max_suggestions: int,
) -> list[dict]:
    """
    Score and rank stories. Returns the top max_suggestions stories.

    Scoring:
      - Recency: stories within the cutoff window get a score from 0.0 to 1.0
        (newer = higher). Stories outside the cutoff are dropped.
      - Keyword match: each keyword found in headline or snippet adds 1 point.
      - Final score = recency_score + keyword_score
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=recency_cutoff_hours)

    scored = []
    for story in stories:
        story_date = story.get("date", now)
        if story_date.tzinfo is None:
            story_date = story_date.replace(tzinfo=timezone.utc)

        # Drop stories outside the recency window
        if story_date < cutoff:
            continue

        # Recency score: linear from 1.0 (just now) to 0.0 (at cutoff edge)
        age_hours = (now - story_date).total_seconds() / 3600
        recency_score = max(0.0, 1.0 - (age_hours / recency_cutoff_hours))

        # Keyword match score
        searchable = (story.get("headline", "") + " " + story.get("snippet", "")).lower()
        keyword_score = sum(1 for kw in keywords if kw.lower() in searchable)

        total_score = recency_score + keyword_score

        scored.append({**story, "score": round(total_score, 3)})

    # Sort by score descending, then by date descending as tiebreaker
    scored.sort(key=lambda s: (s["score"], s["date"]), reverse=True)

    return scored[:max_suggestions]
