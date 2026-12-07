"""Rewrite the open-source table in README.md from my merged pull requests.

Only merged PRs to other people's repos with at least MIN_STARS stars are listed.
To replace a PR's title with your own wording, add it to pr-notes.json as
"owner/repo#number": "description".
"""
import json
import os
import pathlib
import re
import urllib.request

USER = "devv-shayan"
MIN_STARS = 1000
SKIP_OWNERS = {USER.lower(), "agenzalabs"}

ROOT = pathlib.Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
NOTES = ROOT / "pr-notes.json"
START, END = "<!-- oss:start -->", "<!-- oss:end -->"

QUERY = """
query($q: String!, $after: String) {
  search(query: $q, type: ISSUE, first: 50, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on PullRequest {
        number title url mergedAt
        repository { nameWithOwner name url stargazerCount owner { login } }
      }
    }
  }
}
"""


def search(query, after=None):
    payload = json.dumps({"query": QUERY, "variables": {"q": query, "after": after}}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": "bearer " + os.environ["GITHUB_TOKEN"],
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit("GitHub API error: " + json.dumps(body["errors"]))
    return body["data"]["search"]


def merged_prs():
    prs, after = [], None
    while True:
        page = search(f"is:pr is:merged author:{USER} -user:{USER}", after)
        prs.extend(node for node in page["nodes"] if node)
        if not page["pageInfo"]["hasNextPage"]:
            return prs
        after = page["pageInfo"]["endCursor"]


def stars(count):
    if count >= 10_000:
        return f"{round(count / 1000)}k"
    if count >= 1000:
        return f"{count / 1000:.1f}".rstrip("0").rstrip(".") + "k"
    return str(count)


def describe(pr, notes):
    key = f"{pr['repository']['nameWithOwner']}#{pr['number']}"
    if key in notes:
        return notes[key]
    # "fix(backends): honor x" -> "Honor x"
    title = re.sub(r"^[\w-]+(\([^)]*\))?!?:\s*", "", pr["title"]).strip()
    return title[:1].upper() + title[1:]


def table(prs, notes):
    rows = ["| Project | What I changed | PR |", "| --- | --- | --- |"]
    for pr in prs:
        repo = pr["repository"]
        text = describe(pr, notes).replace("|", "\\|")
        rows.append(
            f"| [{repo['name']}]({repo['url']}) ({stars(repo['stargazerCount'])} stars) "
            f"| {text} | [#{pr['number']}]({pr['url']}) |"
        )
    return "\n".join(rows)


def main():
    notes = json.loads(NOTES.read_text()) if NOTES.exists() else {}
    prs = [
        pr for pr in merged_prs()
        if pr["repository"]["owner"]["login"].lower() not in SKIP_OWNERS
        and pr["repository"]["stargazerCount"] >= MIN_STARS
    ]
    prs.sort(key=lambda pr: pr["mergedAt"], reverse=True)

    readme = README.read_text()
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pattern.search(readme):
        raise SystemExit(f"README.md is missing the {START} ... {END} markers")
    updated = pattern.sub(lambda _: f"{START}\n{table(prs, notes)}\n{END}", readme)

    if updated != readme:
        README.write_text(updated)
        print(f"Updated README with {len(prs)} merged PRs")
    else:
        print("README already up to date")


if __name__ == "__main__":
    main()
