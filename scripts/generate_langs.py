import html
import json
import math
import os
import sys
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "Negar-Erfani")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUTPUT_PATH = os.environ.get("OUTPUT_PATH", "assets/top-langs.svg")
MAX_LANGS = 5

DEFAULT_COLORS = {
    "C++": "#f34b7d",
    "C#": "#178600",
    "Python": "#3572A5",
    "C": "#555555",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SQL": "#e38c00",
    "Shell": "#89e051",
    "Jupyter Notebook": "#DA5B0B",
}

USER_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      nodes {
        nameWithOwner
        isFork
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    repositoriesContributedTo(
      first: 100
      contributionTypes: [COMMIT, PULL_REQUEST]
      includeUserRepositories: true
    ) {
      nodes {
        nameWithOwner
        isFork
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""

VIEWER_QUERY = """
query {
  viewer {
    login
    repositories(
      first: 100
      affiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]
      isFork: false
    ) {
      nodes {
        nameWithOwner
        isFork
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def graphql_request(query, variables=None):
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "top-langs-card-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data and not data.get("data"):
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data.get("data", {})


def collect_languages():
    repos = {}

    user_data = graphql_request(USER_QUERY, {"login": USERNAME})
    user = (user_data or {}).get("user") or {}
    for field in ("repositories", "repositoriesContributedTo"):
        for node in (user.get(field) or {}).get("nodes") or []:
            if node and not node.get("isFork"):
                repos[node["nameWithOwner"]] = node

    # If authenticated with a PAT belonging to the target user, also include private/org repos.
    try:
        viewer_data = graphql_request(VIEWER_QUERY)
        viewer = (viewer_data or {}).get("viewer") or {}
        if (viewer.get("login") or "").lower() == USERNAME.lower():
            for node in (viewer.get("repositories") or {}).get("nodes") or []:
                if node and not node.get("isFork"):
                    repos[node["nameWithOwner"]] = node
    except Exception as exc:
        print(f"Skipping viewer query (expected when using default GITHUB_TOKEN): {exc}", file=sys.stderr)

    lang_sizes = {}
    lang_colors = {}
    for repo in repos.values():
        edges = (repo.get("languages") or {}).get("edges") or []
        for edge in edges:
            size = edge.get("size", 0)
            node = edge.get("node") or {}
            name = node.get("name")
            if not name or size <= 0:
                continue
            lang_sizes[name] = lang_sizes.get(name, 0) + size
            if node.get("color"):
                lang_colors[name] = node["color"]

    sorted_langs = sorted(lang_sizes.items(), key=lambda kv: kv[1], reverse=True)[:MAX_LANGS]
    total = sum(size for _, size in sorted_langs) or 1

    result = []
    for name, size in sorted_langs:
        pct = (size / total) * 100.0
        color = lang_colors.get(name) or DEFAULT_COLORS.get(name, "#a18cd1")
        result.append({"name": name, "size": size, "pct": pct, "color": color})
    return result


def render_svg(langs):
    width = 350
    height = 215
    cx, cy, r = 258, 125, 52
    stroke_width = 14
    circumference = 2 * math.pi * r

    legend_items = []
    if langs:
        row_gap = 28
        total_h = (len(langs) - 1) * row_gap + 12
        start_y = 125 - total_h / 2.0
        for idx, lang in enumerate(langs):
            y = start_y + idx * row_gap
            safe_name = html.escape(lang["name"])
            label = f"{safe_name} {lang['pct']:.2f}%"
            legend_items.append(
                f'    <g transform="translate(25, {y:.1f})">\n'
                f'      <circle cx="5" cy="6" r="5" fill="{lang["color"]}" />\n'
                f'      <text x="16" y="10" class="lang-name">{label}</text>\n'
                f'    </g>'
            )
    else:
        legend_items.append(
            '    <text x="25" y="125" class="lang-name">No language data</text>'
        )

    donut_items = []
    if len(langs) == 1:
        donut_items.append(
            f'    <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
            f'stroke="{langs[0]["color"]}" stroke-width="{stroke_width}" />'
        )
    elif len(langs) > 1:
        offset = 0.0
        for lang in langs:
            dash = (lang["pct"] / 100.0) * circumference
            donut_items.append(
                f'    <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
                f'stroke="{lang["color"]}" stroke-width="{stroke_width}" '
                f'stroke-dasharray="{dash:.3f} {circumference:.3f}" '
                f'stroke-dashoffset="{-offset:.3f}" '
                f'transform="rotate(-90 {cx} {cy})" />'
            )
            offset += dash

    legend_svg = "\n".join(legend_items)
    donut_svg = "\n".join(donut_items)

    return f'''<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="titleId">
  <title id="titleId">Most Used Languages</title>
  <style>
    .header {{
      font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: #70a5fd;
    }}
    .lang-name {{
      font: 400 11px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: #38bdae;
    }}
  </style>
  <rect x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}" fill="#1a1b27" stroke="#a18cd1" stroke-opacity="1" />
  <text x="25" y="35" class="header">Most Used Languages</text>
  <g data-testid="lang-legend">
{legend_svg}
  </g>
  <g data-testid="lang-donut">
{donut_svg}
  </g>
</svg>
'''


def main():
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN environment variable is required")
    langs = collect_languages()
    svg = render_svg(langs)
    os.makedirs(os.path.dirname(OUTPUT_PATH) or ".", exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {OUTPUT_PATH} with {len(langs)} language(s): " + ", ".join(f"{l['name']} ({l['pct']:.2f}%)" for l in langs))


if __name__ == "__main__":
    main()
