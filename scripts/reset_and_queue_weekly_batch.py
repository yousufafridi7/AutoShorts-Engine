"""Reset live storage-v1 DB (purge old pre-upgrade videos), dedupe ideas, and queue a fresh 84-video weekly batch.

14 videos x 6 channels = 84 total, queued in round-robin order so every 12-video
GitHub Actions batch renders 2 balanced videos per channel.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import (
    VALID_NICHES,
    create_video_job,
    get_connection,
    init_db,
    reserve_next_verified_fact,
)
from app.fact_fetcher import import_discovered_facts

REPO = "yousufafridi7/AutoShorts-Engine"
TAG = "storage-v1"
KEEP_VIDEO_IDS = (39, 41, 43)
KEEP_ASSET_NAMES = {f"video_{vid}.mp4" for vid in KEEP_VIDEO_IDS}

DUPLICATE_REJECT_IDS = (
    # space duplicates
    118, 120, 123,
    # football duplicates
    127, 135,
    # geopolitics_jh truncated/duplicates
    138, 139, 140, 173, 174,
)

KEEP_SNARK_TITLES = {
    "How a college kid sued Pepsi for a fighter jet",
    "The tree trimming mission that almost started World War 3",
}

CURATED_SEEDS: list[dict[str, str]] = [
    # --- football (+2) ---
    {
        "niche": "football",
        "title": "The 1982 World Cup Match That Forced FIFA to Sync Final Group Games",
        "summary": "During the Disgrace of Gijon in 1982, West Germany beat Austria 1-0 in a match where both teams stopped attacking after the early goal, advancing together and knocking out Algeria. FIFA changed World Cup rules immediately so final group games kick off simultaneously.",
        "source_name": "Wikipedia - Disgrace of Gijon",
        "source_url": "https://en.wikipedia.org/wiki/Disgrace_of_Gij%C3%B3n",
    },
    {
        "niche": "football",
        "title": "The Brazilian Striker Who Faked a 26-Year Pro Football Career",
        "summary": "Carlos Henrique Raposo, known as Carlos Kaiser, signed with major Brazilian clubs across two decades without ever playing an official league match, faking hamstring injuries, befriending journalists, and even pretending to take fake agent phone calls on a toy phone.",
        "source_name": "Wikipedia - Carlos Kaiser",
        "source_url": "https://en.wikipedia.org/wiki/Carlos_Kaiser_(footballer)",
    },
    # --- geopolitics_jh (+10) ---
    {
        "niche": "geopolitics_jh",
        "title": "Bir Tawil: The 2,060 Sq Km Territory Nobody on Earth Wants to Own",
        "summary": "Because of two conflicting colonial-era border lines between Egypt and Sudan drawn in 1899 and 1902, both countries claim the fertile coastal Halaib Triangle and reject the barren desert pocket of Bir Tawil, making it the only habitable land claimed by no nation.",
        "source_name": "Wikipedia - Bir Tawil",
        "source_url": "https://en.wikipedia.org/wiki/Bir_Tawil",
    },
    {
        "niche": "geopolitics_jh",
        "title": "Why 20% of the World's Oil Flows Through a 21-Mile Chokepoint",
        "summary": "The Strait of Hormuz between Iran and Oman narrows to just 21 miles wide at its tightest point, with shipping lanes only two miles wide in each direction. Roughly one-fifth of global petroleum liquids transit this single maritime corridor every day.",
        "source_name": "U.S. EIA - Strait of Hormuz",
        "source_url": "https://en.wikipedia.org/wiki/Strait_of_Hormuz",
    },
    {
        "niche": "geopolitics_jh",
        "title": "Kaliningrad: Russia's Armed Exclave Surrounded by NATO",
        "summary": "Cut off from mainland Russia by Poland and Lithuania, Kaliningrad gives Moscow its only ice-free Baltic Sea port and hosts nuclear-capable Iskander missiles plus the Baltic Fleet headquarters right inside NATO's perimeter.",
        "source_name": "Wikipedia - Kaliningrad Oblast",
        "source_url": "https://en.wikipedia.org/wiki/Kaliningrad_Oblast",
    },
    {
        "niche": "geopolitics_jh",
        "title": "The Town Where One International Border Cuts Through Living Rooms",
        "summary": "The Belgian-Dutch town of Baarle-Hertog and Baarle-Nassau contains 26 separate territorial enclaves created by medieval land treaties. White crosses painted on streets literally split cafes, shops, and front doors between Belgium and the Netherlands.",
        "source_name": "Wikipedia - Baarle-Hertog",
        "source_url": "https://en.wikipedia.org/wiki/Baarle-Hertog",
    },
    {
        "niche": "geopolitics_jh",
        "title": "How a 66-Mile Jungle Broke the Longest Highway on Earth",
        "summary": "The Pan-American Highway stretches nearly 19,000 miles from Alaska to Argentina except for one 66-mile break: the Darien Gap between Panama and Colombia. Swamps, dense rainforest, and environmental protection rules kept the continents disconnected.",
        "source_name": "Wikipedia - Darien Gap",
        "source_url": "https://en.wikipedia.org/wiki/Dari%C3%A9n_Gap",
    },
    {
        "niche": "geopolitics_jh",
        "title": "Why 12% of Global Trade Depends on One 120-Mile Egyptian Trench",
        "summary": "The Suez Canal cuts the Asia-to-Europe voyage by up to 10 days around Africa. When the container ship Ever Given wedged sideways in March 2021, six days of blockage froze an estimated $9.6 billion in global cargo every single day.",
        "source_name": "Wikipedia - Suez Canal",
        "source_url": "https://en.wikipedia.org/wiki/Suez_Canal",
    },
    {
        "niche": "geopolitics_jh",
        "title": "Greenland's GIUK Gap: The Cold War Chokepoint Heating Up Again",
        "summary": "The maritime gap between Greenland, Iceland, and the UK controls submarine access between the Arctic and the North Atlantic. As melting sea ice opens new northern routes, Pituffik Space Base and NATO patrol lines are strategically vital again.",
        "source_name": "Wikipedia - GIUK Gap",
        "source_url": "https://en.wikipedia.org/wiki/GIUK_gap",
    },
    {
        "niche": "geopolitics_jh",
        "title": "Svalbard: The Visa-Free Arctic Island With a 100-Year Geopolitical Catch",
        "summary": "Under the 1920 Svalbard Treaty, Norway holds sovereignty over the Arctic archipelago, yet citizens of over 40 signatory nations can live and work visa-free—including Russia, which maintains coal settlements right inside a NATO country.",
        "source_name": "Wikipedia - Svalbard Treaty",
        "source_url": "https://en.wikipedia.org/wiki/Svalbard_Treaty",
    },
    {
        "niche": "geopolitics_jh",
        "title": "How Drought Turned the Panama Canal Into a Global Shipping Bottleneck",
        "summary": "Every ship crossing the Panama Canal uses roughly 50 million gallons of fresh water from Gatun Lake to power its lock system. Severe El Nino droughts forced sharp daily transit cuts, turning one rainfall deficit into global supply delays.",
        "source_name": "Wikipedia - Panama Canal",
        "source_url": "https://en.wikipedia.org/wiki/Panama_Canal",
    },
    {
        "niche": "geopolitics_jh",
        "title": "Why the 38th Parallel Created the Most Militarized Border on Earth",
        "summary": "Following the 1953 Korean Armistice Agreement, a 2.5-mile-wide, 160-mile-long Demilitarized Zone split the peninsula with no formal peace treaty ever signed. Untouched by civilians for decades, the minefield accidentally became a rare wildlife sanctuary.",
        "source_name": "Wikipedia - Korean Demilitarized Zone",
        "source_url": "https://en.wikipedia.org/wiki/Korean_Demilitarized_Zone",
    },
    # --- sarcastic_cartoon (+14) ---
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1932 War Australia Actually Lost to 20,000 Emus",
        "summary": "In 1932, Australia deployed Royal Australian Artillery soldiers armed with two Lewis machine guns and 10,000 rounds to stop emus raiding Western Australian wheat farms. The birds scattered into guerrilla formations and the military officially retreated.",
        "source_name": "Wikipedia - Emu War",
        "source_url": "https://en.wikipedia.org/wiki/Emu_War",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1904 Olympic Marathon That Was Pure Unfiltered Chaos",
        "summary": "Run in brutal 90-degree St. Louis heat with only one water station, the 1904 Olympic marathon saw one runner ride 11 miles in a car, another get chased off-course by stray dogs, and the winner survive doses of brandy and rat poison.",
        "source_name": "Wikipedia - 1904 Summer Olympics Marathon",
        "source_url": "https://en.wikipedia.org/wiki/Athletics_at_the_1904_Summer_Olympics_%E2%80%93_Men%27s_marathon",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "How Liechtenstein Sent 80 Soldiers to War and Came Back With 81",
        "summary": "During the 1866 Austro-Prussian War, tiny Liechtenstein dispatched 80 soldiers to guard a quiet mountain pass in Italy. Zero shots were fired, nobody got hurt, and they returned home with an extra Austrian liaison who became their friend.",
        "source_name": "Wikipedia - Liechtenstein 1866",
        "source_url": "https://en.wikipedia.org/wiki/History_of_Liechtenstein",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The $125 Million NASA Mars Orbiter Destroyed by a Units Typo",
        "summary": "In 1999, NASA's Mars Climate Orbiter burned up in the Martian atmosphere because one engineering team produced thruster data in pound-force seconds while navigation software expected metric newton-seconds.",
        "source_name": "Wikipedia - Mars Climate Orbiter",
        "source_url": "https://en.wikipedia.org/wiki/Mars_Climate_Orbiter",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "When Oregon Tried to Blow Up a Dead Whale With Half a Ton of Dynamite",
        "summary": "In November 1970, the Oregon Highway Division packed half a ton of dynamite under a rotting 8-ton sperm whale in Florence to vaporize it. Instead, massive chunks of blubber rained down on spectators and crushed a parked Oldsmobile.",
        "source_name": "Wikipedia - Exploding whale",
        "source_url": "https://en.wikipedia.org/wiki/Exploding_whale",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "How One Guy Tricked Google and Facebook Into Paying $121 Million",
        "summary": "Between 2013 and 2015, Lithuanian scammer Evaldas Rimasauskas simply emailed fake invoices pretending to be hardware supplier Quanta Computer. Google and Facebook wired over $121 million before anyone realized it was a scam.",
        "source_name": "Wikipedia - Evaldas Rimasauskas",
        "source_url": "https://en.wikipedia.org/wiki/Evaldas_Rimasauskas",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1992 Vacuum Cleaner Promo That Cost Hoover £50 Million",
        "summary": "Hoover UK promised two free round-trip airline tickets worth £600 to anyone buying £100 worth of appliances. Over 200,000 customers flooded in just for the flights, drowning Hoover in nearly £50 million in losses and fired executives.",
        "source_name": "Wikipedia - Hoover free flights promotion",
        "source_url": "https://en.wikipedia.org/wiki/Hoover_free_flights_promotion",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1859 Pig War: How One Trespassing Pig Almost Started US-UK War",
        "summary": "When an American farmer on San Juan Island shot a British-owned pig eating his potatoes in 1859, both the United States and Britain mobilized warships and hundreds of troops. The only casualty in the entire standoff was the pig.",
        "source_name": "Wikipedia - Pig War",
        "source_url": "https://en.wikipedia.org/wiki/Pig_War_(1859)",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "When the Soviet Union Traded 17 Submarines and Warships to Pepsi",
        "summary": "Because Soviet rubles were worthless abroad in 1989, the USSR paid for Pepsi syrup shipments by bartering 17 aging submarines, a cruiser, a frigate, and a destroyer for scrap value—briefly sparking jokes about Pepsi's navy.",
        "source_name": "Wikipedia - PepsiCo USSR",
        "source_url": "https://en.wikipedia.org/wiki/PepsiCo",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1986 Cleveland Balloonfest That Shut Down an Airport and Coast Guard",
        "summary": "United Way Cleveland released nearly 1.5 million helium balloons for a charity world record in 1986. An incoming storm pushed them back down over Lake Erie, closing Burke Lakefront Airport runways and hindering Coast Guard rescue searches.",
        "source_name": "Wikipedia - Balloonfest '86",
        "source_url": "https://en.wikipedia.org/wiki/Balloonfest_%2786",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1957 BBC News Broadcast That Convinced Britain Spaghetti Grows on Trees",
        "summary": "On April 1, 1957, the respected BBC show Panorama aired a deadpan segment showing Swiss families harvesting pasta from spaghetti trees. Hundreds of British viewers called in asking where they could buy their own spaghetti plant.",
        "source_name": "Wikipedia - Spaghetti-tree hoax",
        "source_url": "https://en.wikipedia.org/wiki/Spaghetti-tree_hoax",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "How a Dead Jockey Won a Horse Race at Belmont Park in 1923",
        "summary": "Jockey Frank Hayes suffered a fatal heart attack mid-race aboard 20-to-1 longshot Sweet Kiss at Belmont Park in 1923. His body stayed in the saddle until the horse crossed the finish line first, giving him his only career victory.",
        "source_name": "Wikipedia - Frank Hayes",
        "source_url": "https://en.wikipedia.org/wiki/Frank_Hayes_(jockey)",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "How an Inside Job Rigged McDonald's Monopoly for $24 Million",
        "summary": "Security chief Jerome Jacobson quietly pocketed high-value winning game pieces for over a decade, funneling prizes to friends and associates until an anonymous tip helped the FBI dismantle the $24 million fraud.",
        "source_name": "Wikipedia - McDonald's Monopoly",
        "source_url": "https://en.wikipedia.org/wiki/McDonald%27s_Monopoly",
    },
    {
        "niche": "sarcastic_cartoon",
        "title": "The 1896 War Between Britain and Zanzibar That Lasted Only 38 Minutes",
        "summary": "After Sultan Khalid bin Barghash refused a British ultimatum to step down in August 1896, Royal Navy warships opened fire on the palace at 9:02 AM. By 9:40 AM the flag was down and the shortest recorded war in history ended.",
        "source_name": "Wikipedia - Anglo-Zanzibar War",
        "source_url": "https://en.wikipedia.org/wiki/Anglo-Zanzibar_War",
    },
    # --- internet_drama (+15) ---
    {
        "niche": "internet_drama",
        "title": "How the Honey Browser Extension Quietly Hijacked Creator Commissions",
        "summary": "Late-2024 investigations revealed PayPal's Honey extension allegedly overwrote YouTube creators' affiliate links at checkout—even when no coupon applied—redirecting commissions away from the creators who drove the sale.",
        "source_name": "Wikipedia - PayPal Honey",
        "source_url": "https://en.wikipedia.org/wiki/PayPal_Honey",
    },
    {
        "niche": "internet_drama",
        "title": "The $14 Million CryptoZoo Collapse That Haunted Logan Paul",
        "summary": "Promised as a play-to-earn blockchain game, CryptoZoo launched without functional gameplay after investors poured millions into NFT eggs, sparking investigative exposés, partial buybacks, and ongoing federal lawsuits.",
        "source_name": "Wikipedia - CryptoZoo",
        "source_url": "https://en.wikipedia.org/wiki/Logan_Paul#CryptoZoo",
    },
    {
        "niche": "internet_drama",
        "title": "How One Orange Square on Instagram Sold the Fyre Festival Scam",
        "summary": "In 2017, hundreds of top models and influencers posted a blank orange tile promoting a luxury Bahamas music festival. Guests arrived to FEMA tents and cheese sandwiches, landing organizer Billy McFarland in federal prison for six years.",
        "source_name": "Wikipedia - Fyre Festival",
        "source_url": "https://en.wikipedia.org/wiki/Fyre_Festival",
    },
    {
        "niche": "internet_drama",
        "title": "How Dream's 1-in-7.5-Trillion Minecraft Speedrun Math Unraveled",
        "summary": "Minecraft speedrun moderators rejected Dream's 2020 record after finding his pearl and blaze rod drop rates had roughly a 1-in-7.5-trillion chance. Six months later, Dream admitted an unauthorized mod had silently stayed enabled.",
        "source_name": "Wikipedia - Dream (YouTuber)",
        "source_url": "https://en.wikipedia.org/wiki/Dream_(YouTuber)",
    },
    {
        "niche": "internet_drama",
        "title": "The 2023 Unity Install Fee Backlash That Forced Out Its CEO",
        "summary": "When Unity announced a retroactive per-install runtime fee on game developers in September 2023, indie studios boycotted and threatened to abandon the engine. Within weeks, Unity walked back the policy and CEO John Riccitiello stepped down.",
        "source_name": "Wikipedia - Unity Software",
        "source_url": "https://en.wikipedia.org/wiki/Unity_(game_engine)",
    },
    {
        "niche": "internet_drama",
        "title": "How 4chan Used Flight Paths and Star Charts to Find a Single Flag",
        "summary": "During Shia LaBeouf's 2017 livestream pointing solely at the sky, internet sleuths triangulated contrails, bird sounds, star constellations, and a car honking down a rural road to locate the flag in Tennessee within 37 hours.",
        "source_name": "Wikipedia - He Will Not Divide Us",
        "source_url": "https://en.wikipedia.org/wiki/He_Will_Not_Divide_Us",
    },
    {
        "niche": "internet_drama",
        "title": "The One Gmail Mistake That Caught Silk Road's Dread Pirate Roberts",
        "summary": "Years before launching the dark-web marketplace Silk Road, Ross Ulbricht posted under the username 'altoid' on a public forum using his real Gmail address to recruit developers—leaving the exact breadcrumb FBI agents followed.",
        "source_name": "Wikipedia - Ross Ulbricht",
        "source_url": "https://en.wikipedia.org/wiki/Ross_Ulbricht",
    },
    {
        "niche": "internet_drama",
        "title": "How Tumblr's 2018 Content Ban Erased $1.1 Billion in Value",
        "summary": "Yahoo bought Tumblr for $1.1 billion in 2013, but after adult content restrictions in December 2018 triggered a massive user exodus, Verizon offloaded the platform to Automattic in 2019 for a reported $3 million.",
        "source_name": "Wikipedia - Tumblr",
        "source_url": "https://en.wikipedia.org/wiki/Tumblr",
    },
    {
        "niche": "internet_drama",
        "title": "The Charity Audit That Ended The Completionist's Decade-Long Reputation",
        "summary": "In November 2023, independent investigators revealed Jirard Khalil's family charity had held over $600,000 in viewer donations unspent for nearly a decade despite public claims the money was actively going to dementia research.",
        "source_name": "Wikipedia - The Completionist",
        "source_url": "https://en.wikipedia.org/wiki/The_Completionist",
    },
    {
        "niche": "internet_drama",
        "title": "How One CrowdStrike File Crashed 8.5 Million Windows Machines Worldwide",
        "summary": "In July 2024, a faulty security configuration update from CrowdStrike triggered blue-screen loops across airlines, banks, and hospitals globally, causing billions in disruption from a single unvalidated channel file.",
        "source_name": "Wikipedia - 2024 CrowdStrike outage",
        "source_url": "https://en.wikipedia.org/wiki/2024_CrowdStrike-related_IT_outages",
    },
    {
        "niche": "internet_drama",
        "title": "How No Man's Sky Pulled Off the Greatest Redemption Arc in Gaming",
        "summary": "After launching in 2016 without advertised multiplayer features and suffering brutal backlash, Hello Games went radio-silent and shipped dozens of massive free updates over eight years, turning reviews overwhelmingly positive.",
        "source_name": "Wikipedia - No Man's Sky",
        "source_url": "https://en.wikipedia.org/wiki/No_Man%27s_Sky",
    },
    {
        "niche": "internet_drama",
        "title": "How One Reddit User's Thesis Cost Wall Street Hedge Funds $6 Billion",
        "summary": "Keith Gill, known as Roaring Kitty, posted a calm long-term GameStop valuation thesis on Reddit in 2019. By January 2021, retail traders squeezed heavily shorted hedge funds, racking up over $6 billion in reported short losses.",
        "source_name": "Wikipedia - GameStop short squeeze",
        "source_url": "https://en.wikipedia.org/wiki/GameStop_short_squeeze",
    },
    {
        "niche": "internet_drama",
        "title": "How Rooster Teeth Went From Internet Pioneer to Complete Shutdown",
        "summary": "Founded in a spare bedroom in 2003 with Red vs. Blue, Rooster Teeth shaped early web video for two decades before Warner Bros. Discovery announced its permanent closure in March 2024 citing declining profitability.",
        "source_name": "Wikipedia - Rooster Teeth",
        "source_url": "https://en.wikipedia.org/wiki/Rooster_Teeth",
    },
    {
        "niche": "internet_drama",
        "title": "The Twitch Gambling Ban That Sparked the Kick Streaming War",
        "summary": "After Twitch banned unlicensed online crypto casinos in September 2022, rival platform Kick launched with Stake backing, offering a 95/5 revenue split and massive non-exclusive deals to pull top creators away.",
        "source_name": "Wikipedia - Kick (service)",
        "source_url": "https://en.wikipedia.org/wiki/Kick_(service)",
    },
    {
        "niche": "internet_drama",
        "title": "How One Fake 2010 Screenshot Created Minecraft's Herobrine Legend",
        "summary": "An anonymous 4chan poster edited a foggy Minecraft screenshot in 2010 claiming a white-eyed ghost named Herobrine haunted his world. The hoax became so iconic that Mojang kept adding 'Removed Herobrine' jokes to patch notes for years.",
        "source_name": "Wikipedia - Herobrine",
        "source_url": "https://en.wikipedia.org/wiki/Herobrine",
    },
]


PER_CHANNEL_TARGET = 14


def _assert_no_active_render_runs() -> None:
    proc = _run(
        ["gh", "run", "list", "--repo", REPO, "--limit", "10", "--json", "databaseId,status"],
        capture=True,
    )
    runs = json.loads(proc.stdout)
    active = [r for r in runs if r.get("status") in ("queued", "in_progress", "waiting")]
    if active:
        raise RuntimeError(f"Active workflow run(s) still running — refusing to overwrite DB: {active}")


def _run(cmd: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, text=True, capture_output=capture, check=False)
    if res.returncode != 0:
        err = res.stderr.strip() if capture else ""
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{err}")
    return res


def main() -> None:
    _assert_no_active_render_runs()
    backups_dir = ROOT / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    with tempfile.TemporaryDirectory(prefix="autoshorts_reset_", ignore_cleanup_errors=True) as tmp:
        tmp_dir = Path(tmp)
        db_path = tmp_dir / "autoshorts.db"

        print(f"[1/6] Downloading live autoshorts.db from {REPO}@{TAG}...")
        _run([
            "gh", "release", "download", TAG,
            "-p", "autoshorts.db",
            "-D", str(tmp_dir),
            "--repo", REPO,
            "--clobber",
        ])
        if not db_path.exists():
            raise FileNotFoundError("Downloaded autoshorts.db not found!")

        backup_path = backups_dir / f"autoshorts_pre_weekly_reset_{stamp}.db"
        shutil.copy2(db_path, backup_path)
        print(f"      Saved local backup -> {backup_path}")

        init_db(db_path)
        conn = get_connection(db_path)
        try:
            print("[2/6] Old video counts before purge:")
            old_rows = conn.execute(
                "SELECT niche, status, COUNT(*) AS cnt FROM videos GROUP BY niche, status ORDER BY niche, status"
            ).fetchall()
            total_old = 0
            for r in old_rows:
                print(f"      - {r['niche']:20s} {r['status']:15s}: {r['cnt']}")
                total_old += int(r["cnt"])
            print(f"      Total old videos: {total_old}")

            keep_ph = ",".join("?" for _ in KEEP_VIDEO_IDS)
            # 1) Mark facts linked to downloaded/approved/scheduled AND kept pending_review videos as 'used'
            marked_used = conn.execute(
                f"""
                UPDATE facts
                SET status = 'used'
                WHERE id IN (
                    SELECT fact_id FROM videos
                    WHERE status IN ('downloaded', 'approved', 'scheduled')
                       OR id IN ({keep_ph})
                )
                """,
                KEEP_VIDEO_IDS,
            ).rowcount

            # 2) Release facts that were ONLY reserved by deleted videos back to 'verified'
            released_reserved = conn.execute(
                f"""
                UPDATE facts
                SET status = 'verified'
                WHERE status = 'reserved'
                  AND id IN (
                      SELECT fact_id FROM videos
                      WHERE id NOT IN ({keep_ph})
                        AND status NOT IN ('downloaded', 'approved', 'scheduled')
                  )
                  AND id NOT IN (
                      SELECT fact_id FROM videos
                      WHERE status IN ('downloaded', 'approved', 'scheduled')
                         OR id IN ({keep_ph})
                  )
                """,
                KEEP_VIDEO_IDS + KEEP_VIDEO_IDS,
            ).rowcount

            # 3) Delete all old pre-upgrade videos EXCEPT today's 3 valid upgraded renders
            deleted = conn.execute(
                f"DELETE FROM videos WHERE id NOT IN ({keep_ph})",
                KEEP_VIDEO_IDS,
            ).rowcount

            # 4) Reject known duplicate/truncated fact IDs
            placeholders = ",".join("?" for _ in DUPLICATE_REJECT_IDS)
            rejected_dupes = conn.execute(
                f"UPDATE facts SET status = 'rejected' WHERE id IN ({placeholders})",
                DUPLICATE_REJECT_IDS,
            ).rowcount

            # 5) For sarcastic_cartoon, keep ONLY the 2 canonical Pepsi/DMZ entries and reject older dupes
            snark_rows = conn.execute(
                "SELECT id, title FROM facts WHERE niche = 'sarcastic_cartoon' AND status IN ('verified', 'reserved')"
            ).fetchall()
            rejected_snark = 0
            for sr in snark_rows:
                if sr["title"] not in KEEP_SNARK_TITLES:
                    conn.execute("UPDATE facts SET status = 'rejected' WHERE id = ?", (sr["id"],))
                    rejected_snark += 1
            conn.commit()
            print(
                f"[3/6] Marked {marked_used} posted/reviewed facts 'used', "
                f"released {released_reserved} unposted 'reserved' facts to 'verified', "
                f"deleted {deleted} old videos, rejected {rejected_dupes + rejected_snark} duplicate/truncated facts."
            )

            # 6) Seed curated distinct evergreen ideas (idempotent via import_discovered_facts)
            normalized_seeds = [
                {**s, "claim_text": s.get("claim_text") or s["summary"]}
                for s in CURATED_SEEDS
            ]
            seed_res = import_discovered_facts(conn, normalized_seeds, auto_verify=True)
            print(f"[4/6] Seeded curated evergreen ideas -> {seed_res}")

            print("      Verified unused idea counts per channel:")
            existing_counts: dict[str, int] = {}
            for niche in VALID_NICHES:
                kept_cnt = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM videos WHERE niche = ?",
                        (niche,),
                    ).fetchone()[0]
                )
                existing_counts[niche] = kept_cnt
                need_new = max(0, PER_CHANNEL_TARGET - kept_cnt)
                v_cnt = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM facts WHERE niche = ? AND status = 'verified'",
                        (niche,),
                    ).fetchone()[0]
                )
                print(f"      - {niche:20s}: {v_cnt} verified unused (keeping {kept_cnt}, need +{need_new} queued)")
                if v_cnt < need_new:
                    raise RuntimeError(
                        f"Channel '{niche}' only has {v_cnt} verified unused ideas (need {need_new})."
                    )

            # 7) Queue fresh videos in round-robin order up to PER_CHANNEL_TARGET active per channel
            total_needed = sum(max(0, PER_CHANNEL_TARGET - existing_counts[n]) for n in VALID_NICHES)
            print(f"[5/6] Queueing {total_needed} fresh videos in round-robin order (target {PER_CHANNEL_TARGET} active/channel)...")
            created_ids: list[int] = []
            for _round in range(PER_CHANNEL_TARGET):
                for niche in VALID_NICHES:
                    if existing_counts[niche] >= PER_CHANNEL_TARGET:
                        continue
                    fact = reserve_next_verified_fact(conn, niche)
                    if fact is None:
                        raise RuntimeError(f"Ran out of verified ideas for '{niche}' in round {_round + 1}")
                    vid_id = create_video_job(conn, fact["id"], niche)
                    created_ids.append(vid_id)
                    existing_counts[niche] += 1
            conn.commit()

            status_rows = conn.execute(
                "SELECT niche, status, COUNT(*) AS cnt FROM videos GROUP BY niche, status ORDER BY niche, status"
            ).fetchall()
            print(f"      Queued {len(created_ids)} new videos; final video breakdown:")
            for r in status_rows:
                print(f"      - {r['niche']:20s} {r['status']:15s}: {r['cnt']}")

            rem_rows = conn.execute(
                "SELECT niche, COUNT(*) AS cnt FROM facts WHERE status = 'verified' GROUP BY niche ORDER BY niche"
            ).fetchall()
            print("      Remaining verified reserve facts:")
            for r in rem_rows:
                print(f"      - {r['niche']:20s}: {r['cnt']}")
        finally:
            conn.close()

        # Copy atomically via sqlite3 backup() into a fresh single-file DB (zero WAL sidecar loss!)
        import sqlite3
        upload_dir = tmp_dir / "upload"
        upload_dir.mkdir(exist_ok=True)
        clean_db_path = upload_dir / "autoshorts.db"
        src = sqlite3.connect(str(db_path))
        dst = sqlite3.connect(str(clean_db_path))
        try:
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
            src.close()

        print(f"[6/6] Purging stale video_*.mp4 assets from {REPO}@{TAG} and uploading clean autoshorts.db...")
        assets_proc = _run(
            ["gh", "release", "view", TAG, "--repo", REPO, "--json", "assets"],
            capture=True,
        )
        assets = json.loads(assets_proc.stdout).get("assets", [])
        stale_mp4s = [
            a["name"] for a in assets
            if a["name"].startswith("video_") and a["name"].endswith(".mp4") and a["name"] not in KEEP_ASSET_NAMES
        ]
        print(f"      Found {len(stale_mp4s)} stale video_*.mp4 release asset(s) to delete (keeping {sorted(KEEP_ASSET_NAMES)}).")
        for asset_name in stale_mp4s:
            _run(["gh", "release", "delete-asset", TAG, asset_name, "--repo", REPO, "--yes"])
            print(f"      Deleted asset: {asset_name}")

        _run([
            "gh", "release", "upload", TAG,
            str(clean_db_path),
            "--repo", REPO,
            "--clobber",
        ])
        print("      Uploaded clean autoshorts.db to storage-v1 successfully!")

    print("DONE.")


if __name__ == "__main__":
    main()
