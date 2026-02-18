#!/usr/bin/env python3
"""
Content Generation Tool
=======================
Reads Google Alert emails, scores stories, suggests topics,
and generates content drafts via a configurable LLM provider.
"""

import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
import yaml

load_dotenv()

from gmail_reader import fetch_alert_stories
from scorer import score_stories
from llm_provider import generate

ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"


def load_config() -> dict:
    config_path = ROOT / "config.yaml"
    if not config_path.exists():
        print("Error: config.yaml not found. Copy config.yaml.example and edit it.")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def slugify(text: str) -> str:
    """Convert a headline into a filename-safe slug."""
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text).strip("-")
    return text[:60]


def save_suggestions(suggestions: list[dict], date_str: str) -> Path:
    """Save the scored suggestions to a markdown file."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    filepath = OUTPUT_DIR / f"suggestions-{date_str}.md"

    lines = [f"# Topic Suggestions — {date_str}\n"]
    for i, s in enumerate(suggestions, 1):
        story_date = s["date"].strftime("%Y-%m-%d %H:%M UTC") if hasattr(s["date"], "strftime") else str(s["date"])
        lines.append(
            f"{i}. **{s['headline']}** — {s['source']} — {story_date}\n"
            f"   {s['snippet']}\n"
            f"   URL: {s['url']}\n"
        )

    filepath.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSuggestions saved to {filepath}")
    return filepath


def display_suggestions(suggestions: list[dict]):
    """Print the suggestions to the terminal."""
    print("\n" + "=" * 70)
    print("  TOP TOPIC SUGGESTIONS")
    print("=" * 70)
    for i, s in enumerate(suggestions, 1):
        story_date = s["date"].strftime("%Y-%m-%d %H:%M") if hasattr(s["date"], "strftime") else str(s["date"])
        score = s.get("score", 0)
        print(f"\n  {i}. {s['headline']}")
        print(f"     Source: {s['source']}  |  Date: {story_date}  |  Score: {score}")
        if s["snippet"]:
            # Truncate long snippets for terminal display
            snippet = s["snippet"][:150] + "..." if len(s["snippet"]) > 150 else s["snippet"]
            print(f"     {snippet}")
        print(f"     {s['url']}")
    print("\n" + "=" * 70)


def get_user_selections(max_num: int) -> list[int]:
    """Prompt the user to select topic numbers."""
    while True:
        raw = input("\nEnter the numbers you want to draft (e.g. 1,3,5): ").strip()
        if not raw:
            print("No selection made. Exiting.")
            sys.exit(0)
        try:
            nums = [int(x.strip()) for x in raw.split(",")]
            if all(1 <= n <= max_num for n in nums):
                return nums
            print(f"Please enter numbers between 1 and {max_num}.")
        except ValueError:
            print("Invalid input. Enter comma-separated numbers like: 1,3,5")


def get_format_choice(headline: str) -> str:
    """Ask the user which content format they want for a specific topic."""
    print(f"\nFormat for: \"{headline}\"")
    print("  1. Blog post")
    print("  2. LinkedIn post")
    print("  3. Twitter thread")
    while True:
        choice = input("Choose format (1/2/3): ").strip()
        if choice == "1":
            return "blog post"
        elif choice == "2":
            return "LinkedIn post"
        elif choice == "3":
            return "Twitter thread"
        print("Please enter 1, 2, or 3.")


def build_prompt(story: dict, content_format: str, persona: str) -> str:
    """Build the generation prompt for a given story and format."""
    base = (
        f"{persona}\n\n"
        f"Based on the following news story, write a {content_format}.\n\n"
        f"Headline: {story['headline']}\n"
        f"Source: {story['source']}\n"
        f"Snippet: {story['snippet']}\n"
        f"URL: {story['url']}\n\n"
    )

    if content_format == "blog post":
        base += (
            "Write a well-structured blog post (800-1200 words) with:\n"
            "- An engaging title\n"
            "- A hook introduction\n"
            "- Clear sections with subheadings\n"
            "- Key takeaways or implications\n"
            "- A conclusion with a call to action or thought-provoking question\n"
            "Write in markdown format."
        )
    elif content_format == "LinkedIn post":
        base += (
            "Write a compelling LinkedIn post (150-300 words) with:\n"
            "- A strong opening hook (first line matters most)\n"
            "- Short paragraphs for readability\n"
            "- A personal insight or take on the news\n"
            "- A question or call to action at the end\n"
            "- 3-5 relevant hashtags\n"
            "Do NOT use markdown formatting — write as plain text suitable for LinkedIn."
        )
    elif content_format == "Twitter thread":
        base += (
            "Write a Twitter/X thread (5-10 tweets) about this news:\n"
            "- Start with a hook tweet that grabs attention\n"
            "- Number each tweet (1/, 2/, etc.)\n"
            "- Each tweet must be under 280 characters\n"
            "- Include your analysis, not just a summary\n"
            "- End with a takeaway or question\n"
            "Do NOT use markdown formatting."
        )

    return base


def save_draft(story: dict, content: str, content_format: str, date_str: str) -> Path:
    """Save a generated draft as a markdown file."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    slug = slugify(story["headline"])
    filepath = OUTPUT_DIR / f"{date_str}-{slug}.md"

    metadata = (
        f"---\n"
        f"source_headline: \"{story['headline']}\"\n"
        f"source_url: {story['url']}\n"
        f"source: {story['source']}\n"
        f"format: {content_format}\n"
        f"generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}\n"
        f"---\n\n"
    )

    filepath.write_text(metadata + content, encoding="utf-8")
    return filepath


def main():
    config = load_config()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # ── Step 1: Fetch stories from Gmail ──
    print("Connecting to Gmail and reading Google Alert emails...")
    stories = fetch_alert_stories(
        credentials_file=config.get("gmail_credentials_file", "credentials.json"),
        token_file=config.get("gmail_token_file", "token.json"),
        label_name=config.get("gmail_label", "Google Alerts"),
    )

    if not stories:
        print("No stories found. Make sure you have unread Google Alert emails.")
        sys.exit(0)

    print(f"Extracted {len(stories)} stories from alerts.")

    # ── Step 2: Score and rank ──
    suggestions = score_stories(
        stories=stories,
        keywords=config.get("keywords", []),
        recency_cutoff_hours=config.get("recency_cutoff_hours", 48),
        max_suggestions=config.get("max_suggestions", 8),
    )

    if not suggestions:
        print("No stories passed the recency filter. Try increasing recency_cutoff_hours in config.yaml.")
        sys.exit(0)

    # ── Step 3: Save and display suggestions ──
    save_suggestions(suggestions, date_str)
    display_suggestions(suggestions)

    # ── Step 4: Get user selections ──
    selections = get_user_selections(len(suggestions))

    # ── Step 5: Get format choices for each selection ──
    drafts_to_generate = []
    for num in selections:
        story = suggestions[num - 1]
        fmt = get_format_choice(story["headline"])
        drafts_to_generate.append((story, fmt))

    # ── Step 6: Generate drafts ──
    provider = config.get("llm_provider", "gemini")
    ollama_model = config.get("ollama_model", "llama3")
    persona = config.get("writing_persona", "You are a helpful tech writer.")

    print(f"\nGenerating drafts using '{provider}'...")

    for story, fmt in drafts_to_generate:
        print(f"\n  Drafting: \"{story['headline']}\" ({fmt})...")
        prompt = build_prompt(story, fmt, persona)

        try:
            content = generate(prompt, provider, ollama_model)
            filepath = save_draft(story, content, fmt, date_str)
            print(f"  Saved: {filepath}")
        except Exception as e:
            print(f"  Error generating draft: {e}")

    print(f"\nDone! All drafts saved in {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
