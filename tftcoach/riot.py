"""Client minimal de l'API officielle Riot pour TFT."""

import collections
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# Sans User-Agent, Cloudflare (devant l'API Riot) bloque Python avec « error code: 1010 ».
USER_AGENT = "TFTCoach (application de bureau)"


class RiotError(Exception):
    pass


class RiotClient:
    """Respecte les limites d'une clé de développement
    (20 requêtes / s et 100 requêtes / 2 min)."""

    def __init__(self, key: str, log=print):
        if not key:
            raise RiotError("Clé API manquante : ajoute-la dans l'onglet Paramètres.")
        self.key = key.strip()
        self.log = log
        self.calls: collections.deque = collections.deque()

    def _throttle(self):
        now = time.monotonic()
        while self.calls and now - self.calls[0] > 121:
            self.calls.popleft()
        if len(self.calls) >= 95:
            wait = 121 - (now - self.calls[0])
            self.log(f"Limite de l'API atteinte, pause de {wait:.0f} s…")
            time.sleep(max(wait, 0))
        time.sleep(0.06)
        self.calls.append(time.monotonic())

    def get(self, url: str):
        for attempt in range(5):
            self._throttle()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.key,
                                                       "User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait = int(e.headers.get("Retry-After", "10"))
                    self.log(f"Trop de requêtes, pause de {wait} s…")
                    time.sleep(wait)
                    continue
                if e.code in (500, 502, 503, 504):
                    time.sleep(2 * (attempt + 1))
                    continue
                if e.code in (401, 403):
                    body = e.read(200).decode("utf-8", "replace")
                    if "error code" in body:  # page Cloudflare, pas une réponse de Riot
                        raise RiotError(f"Requête bloquée avant d'atteindre Riot ({body.strip()}).")
                    raise RiotError("Clé API refusée. Les clés de développement expirent "
                                    "toutes les 24 h : régénère-la sur developer.riotgames.com.")
                if e.code == 404:
                    raise RiotError("Introuvable (404) : vérifie le Riot ID et le serveur.")
                raise RiotError(f"Erreur HTTP {e.code}")
            except urllib.error.URLError:
                time.sleep(2 * (attempt + 1))
        raise RiotError("Pas de réponse de l'API Riot. Vérifie ta connexion.")

    # ----------------------------------------------------------- endpoints
    APEX_TIERS = (("challenger", "Challenger"), ("grandmaster", "Grand Maître"),
                  ("master", "Maître"))
    DIVISION_TIERS = (("DIAMOND", "Diamant"), ("EMERALD", "Émeraude"), ("PLATINUM", "Platine"))

    def top_players(self, platform: str, limit: int) -> tuple[list[str], str]:
        """Les `limit` meilleurs joueurs du classement, en descendant les rangs autant que
        nécessaire (en début de set, il n'y a presque personne en Challenger).
        Retourne aussi le rang le plus bas atteint."""
        base = f"https://{platform}.api.riotgames.com/tft/league/v1"
        puuids: list[str] = []
        lowest = ""
        for tier, label in self.APEX_TIERS:
            data = self.get(f"{base}/{tier}?queue=RANKED_TFT")
            entries = sorted(data.get("entries", []),
                             key=lambda e: e.get("leaguePoints", 0), reverse=True)
            new = [e["puuid"] for e in entries if e.get("puuid")]
            if new:
                puuids += new
                lowest = label
            if len(puuids) >= limit:
                return puuids[:limit], lowest
        for tier, label in self.DIVISION_TIERS:
            for division in ("I", "II", "III", "IV"):
                for page in range(1, 6):
                    entries = self.get(f"{base}/entries/{tier}/{division}"
                                       f"?queue=RANKED_TFT&page={page}")
                    if not entries:
                        break
                    entries.sort(key=lambda e: e.get("leaguePoints", 0), reverse=True)
                    puuids += [e["puuid"] for e in entries if e.get("puuid")]
                    lowest = f"{label} {division}"
                    if len(puuids) >= limit:
                        return puuids[:limit], lowest
        return puuids[:limit], lowest

    def match_ids(self, region: str, puuid: str, count: int) -> list[str]:
        q = urllib.parse.urlencode({"count": count})
        return self.get(f"https://{region}.api.riotgames.com/tft/match/v1/matches/"
                        f"by-puuid/{puuid}/ids?{q}")

    def match(self, region: str, mid: str, cache_dir: Path) -> dict:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / f"{mid}.json"
        if cached.exists():
            return json.loads(cached.read_text(encoding="utf-8"))
        data = self.get(f"https://{region}.api.riotgames.com/tft/match/v1/matches/{mid}")
        cached.write_text(json.dumps(data), encoding="utf-8")
        return data

    def account(self, region: str, riot_id: str) -> dict:
        name, _, tag = riot_id.partition("#")
        if not name.strip() or not tag.strip():
            raise RiotError("Entre ton Riot ID complet, par exemple Pseudo#EUW.")
        return self.get(f"https://{region}.api.riotgames.com/riot/account/v1/accounts/"
                        f"by-riot-id/{urllib.parse.quote(name.strip())}/"
                        f"{urllib.parse.quote(tag.strip())}")
