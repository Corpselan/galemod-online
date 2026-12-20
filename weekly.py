"""Once a week: reads the scores from the leaderboard discussion and writes leaderboard.json, which the mod's main menu
shows. Run by .github/workflows/weekly.yml; needs the gh command and GH_TOKEN.

weekly.py [--new-week]   --new-week: what was won from now on counts for the next week
"""
import datetime
import json
import os
import re
import subprocess
import sys

DISCUSSION = 2
TOP = 100
MAX_WINS = 100_000
POINTS_PER_WIN = 10
# the same as in the mod (gale.online.OnlineService)
SCORE = re.compile(r"<!-- gale-rank wins=([0-9]{1,7}) batch=[0-9a-f-]{0,36} name=([^>\s]{0,32}) -->")
QUERY = """query($owner: String!, $repo: String!, $number: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) { discussion(number: $number) {
    comments(first: 100, after: $endCursor) { pageInfo { hasNextPage endCursor } nodes { body isMinimized author { login } } } } } }"""


def clean_name(s):
    return re.sub(r"-+", "-", "".join(c for c in s if c.isalnum() or c in "_-"))[:16]


def scores(comments):
    """login -> (name, wins), the best comment of each player"""
    best = {}
    for c in comments:
        m = SCORE.search(c.get("body") or "")
        if not m or c.get("isMinimized") or not c.get("author"):
            continue
        login, wins = c["author"]["login"], min(MAX_WINS, int(m.group(1)))
        if wins > 0 and (login not in best or wins > best[login][1]):
            best[login] = (clean_name(m.group(2)) or login, wins)
    return best


def board(best, before, now):
    players = [{"login": login, "name": name, "points": wins * POINTS_PER_WIN, "week": max(0, wins - before.get(login, 0)) * POINTS_PER_WIN}
               for login, (name, wins) in best.items()]
    players.sort(key=lambda p: (-p["points"], p["login"].lower()))
    return {"updated": now, "players": players[:TOP]}


def read():
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    out = subprocess.run(["gh", "api", "graphql", "--paginate", "--slurp", "-f", "query=" + QUERY, "-f", "owner=" + owner, "-f", "repo=" + repo,
                          "-F", "number=%d" % DISCUSSION], check=True, stdout=subprocess.PIPE).stdout
    return [c for page in json.loads(out) for c in page["data"]["repository"]["discussion"]["comments"]["nodes"]]


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def main():
    best = scores(read())
    save("leaderboard.json", board(best, load("week.json"), datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
    if "--new-week" in sys.argv:
        save("week.json", {login: wins for login, (_, wins) in sorted(best.items())})
    print("%d players" % len(best))


if __name__ == "__main__":
    main()
