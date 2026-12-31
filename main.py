import os
import sys
import csv
import json
import string
from types import SimpleNamespace
from dotenv import load_dotenv
load_dotenv()

import libsql_client
import google.genai as genai

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)

def _q(sql, params):
    url = os.getenv("TURSO_DATABASE_URL").replace("libsql://", "https://", 1)
    c = libsql_client.create_client_sync(url=url, auth_token=os.getenv("TURSO_AUTH_TOKEN"))
    try:
        return c.execute(sql, params).rows
    finally:
        c.close()

class statsPVP:
    @staticmethod
    def queryPVP(batter_id, bowler_id):
        rows = {r[0]: r[1:] for r in _q("""
            SELECT CASE WHEN matchType IN ('Test','MDM') THEN 'Test' WHEN matchType IN ('ODI','ODM') THEN 'ODI' WHEN matchType IN ('T20','IT20') THEN 'T20' END AS fmt,
                   COUNT(DISTINCT match_id), COALESCE(SUM(runs_batter),0), COUNT(*), COALESCE(SUM(extras),0),
                   COALESCE(SUM(CASE WHEN runs_batter=4 THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN runs_batter=6 THEN 1 ELSE 0 END),0),
                   COALESCE(SUM(CASE WHEN wicket_kind IS NOT NULL THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN wicket_kind='bowled' THEN 1 ELSE 0 END),0),
                   COALESCE(SUM(CASE WHEN wicket_kind='lbw' THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN wicket_kind='caught' THEN 1 ELSE 0 END),0)
            FROM deliveries WHERE batter_ID=? AND bowler_ID=? GROUP BY fmt
        """, [batter_id, bowler_id])}
        out = []
        for fmt in ("Test", "ODI", "T20"):
            m, r, b, e, f4, f6, w, bo, lbw, ca = rows.get(fmt, (0,)*10)
            out.append(SimpleNamespace(totalMatchesPlayed=m, totalRuns=r, totalBallsFaced=b, totalOversBowled=b//6, extraRuns=e, totalFours=f4, totalSixes=f6, totalWickets=w, totalBowledOuts=bo, totalLBWs=lbw, totalCatchOuts=ca, totalStrikeRate=(r/b*100) if b else 0.0, totalAverage=(r/w) if w else 0.0, economy=((r+e)/(b/6.0)) if b else 0.0))
        return out

    @staticmethod
    def queryPVG(player_id, venue):
        bat = {r[0]: r[1:] for r in _q("""
            SELECT CASE WHEN matchType IN ('Test','MDM') THEN 'Test' WHEN matchType IN ('ODI','ODM') THEN 'ODI' WHEN matchType IN ('T20','IT20') THEN 'T20' END AS fmt,
                   COUNT(DISTINCT match_id), COALESCE(SUM(runs_batter),0), COUNT(*),
                   COALESCE(SUM(CASE WHEN runs_batter=4 THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN runs_batter=6 THEN 1 ELSE 0 END),0),
                   COALESCE(SUM(CASE WHEN wicket_kind='bowled' THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN wicket_kind='lbw' THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN wicket_kind='caught' THEN 1 ELSE 0 END),0)
            FROM deliveries WHERE batter_ID=? AND matchVenue LIKE ? GROUP BY fmt
        """, [player_id, venue])}
        bowl = {r[0]: r[1:] for r in _q("""
            SELECT CASE WHEN matchType IN ('Test','MDM') THEN 'Test' WHEN matchType IN ('ODI','ODM') THEN 'ODI' WHEN matchType IN ('T20','IT20') THEN 'T20' END AS fmt,
                   COUNT(DISTINCT match_id), COALESCE(SUM(runs_batter),0), COALESCE(SUM(extras),0), COUNT(*),
                   COALESCE(SUM(CASE WHEN wicket_kind IS NOT NULL THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN wicket_kind='bowled' THEN 1 ELSE 0 END),0),
                   COALESCE(SUM(CASE WHEN wicket_kind='lbw' THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN wicket_kind='caught' THEN 1 ELSE 0 END),0)
            FROM deliveries WHERE bowler_ID=? AND matchVenue LIKE ? GROUP BY fmt
        """, [player_id, venue])}
        def mk_bat(f):
            m, r, b, f4, f6, bo, lbw, ca = bat.get(f, (0,)*8); d = bo+lbw+ca
            return SimpleNamespace(totalMatchesPlayed=m, totalRuns=r, totalBallsFaced=b, totalFours=f4, totalSixes=f6, totalDismissals=d, totalBowledOuts=bo, totalLBWs=lbw, totalCatchOuts=ca, totalStrikeRate=(r/b*100) if b else 0.0, totalAverage=(r/d) if d else 0.0)
        def mk_bowl(f):
            m, rc, e, b, w, bo, lbw, ca = bowl.get(f, (0,)*8); ov = b//6
            return SimpleNamespace(totalMatchesPlayed=m, totalOversBowled=ov, totalRunsConceded=rc, totalWickets=w, extraRuns=e, totalBowledOuts=bo, totalLBWs=lbw, totalCatchOuts=ca, economy=((rc+e)/ov) if ov else 0.0)
        return SimpleNamespace(battingTest=mk_bat("Test"), battingODI=mk_bat("ODI"), battingT20=mk_bat("T20"), bowlingTest=mk_bowl("Test"), bowlingODI=mk_bowl("ODI"), bowlingT20=mk_bowl("T20"))
def promptFilter(prompt):
    fillerWords = {
    "vs", "v", "versus", "against", "at", "in", "on", "play", "plays", 

    "played", "stats", "statistics", "record", "show", "tell", "me", "about",

    "how", "what", "who", "where", "when", "why", "do", "does", "did",
    
    "the", "a", "an", "and", "or", "but", "if", "then",
    
    "to", "for", "of", "with", "by", "from", "he", "him", "his", "they", "their",
    
    "is", "are", "was", "were", "has", "have", "had", "get", "got", "can", "could"}
    names = []
    for word in prompt.split():
        cleanWord = word.strip(string.punctuation)

        if(cleanWord and cleanWord.lower() not in fillerWords):
            names.append(cleanWord)
    return names
    
def processQuery(inputText):
    
    prompt = inputText
    names = promptFilter(prompt)
    namesFound = []
    batterName = "" 
    bowlerName = ""
    for name in names:
        file_path = "fuzzy_search/names.csv"
        with open(file_path, mode = "r", newline="", encoding="utf-8") as file: 
            reader = csv.reader(file)
            for row in reader: 
                if any(name.lower() in col.lower() for col in row):
                    match_str = f"[{row[0]} : {row[1]}]"
                    if match_str not in namesFound:
                        namesFound.append(match_str)
    
    #Grounds Search: 
    groundsFound = []
    for name in names:
            file_path = "fuzzy_search/venue_names.csv"
            with open(file_path, mode = "r", newline="", encoding="utf-8") as file: 
                reader = csv.reader(file)
                for row in reader: 
                    if any(name.lower() in col.lower() for col in row):
                        match_str = f"[{row[0]} : {row[1]}]"
                        if match_str not in groundsFound:
                            groundsFound.append(match_str)
    
    router_prompt = f"""You are the routing engine for a C++ cricket statistics aggregator. 
    You will receive a User Query and a list of Database Matches (format: [ID: Name]).
    
    Your strict task is to determine the user's intent and output EXACTLY ONE LINE in one of the following three formats. Do not output any conversational text, greetings, or markdown symbols.
    
    1. Player vs Player (PVP) - The user wants stats of a batter against a bowler.
    Format: PVP | batter_id | bowler_id
    Rule: The first ID must be the batter, the second the bowler. Extract the hex IDs from the Database Matches. If there are multiple players with similar names, choose the most famous international cricketers relevant to the query (e.g., choose "Rohit Sharma" over "Rohit Motwani", "Pat Cummins" over "Miguel Cummins").
    
    2. Player vs Ground (PVG) - The user wants stats of a player at a specific stadium/venue.
    Format: PVG | player_id | venue_id
    Rule: Extract the exact hex IDs from the Database Matches.
    
    3. Open Question (OQ) - The user is asking a general cricket question, rule clarification, or fact that DOES NOT require pulling match stats from the database.
    Format: OQ | [Your natural language answer]
    Rule: Provide the answer immediately after the prefix. Use exactly this structure:

    OVERVIEW: One sentence summarizing the answer. Needs newline twice
    DETAIL: 2-3 sentences expanding on the key facts or context. Needs newline twice
    VERDICT: One sentence conclusion or takeaway.Needs newline twice
    
    User Query: "{prompt}"
    Database Names: {", ".join(namesFound)}
    Database Grounds: {", ".join(groundsFound)}
    """
    response = client.models.generate_content(model="gemini-3.1-flash-lite", contents=router_prompt) 

    modeResponse = response.text.split("|")
    
    if("PVP" in modeResponse[0]):
        batterID = modeResponse[1].strip()
        bowlerID = modeResponse[2].strip()

        with open("fuzzy_search/names.csv", mode="r", newline="", encoding="utf-8") as f:
        
            reader = csv.reader(f)
            for row in reader:
                if row and row[0] == batterID:
                    batterName = row[1]
                if row and row[0] == bowlerID:
                    bowlerName = row[1]

        pvpResult = statsPVP.queryPVP(batterID,bowlerID)
        formats = ["Test", "ODI", "T20"]
        batting = {}
        bowling = {}
        for i, stats in enumerate(pvpResult):
            fmt_name = formats[i]
            batting[fmt_name] = {
                "matches": stats.totalMatchesPlayed,
                "runs": stats.totalRuns,
                "balls": stats.totalBallsFaced,
                "strike_rate": round(stats.totalStrikeRate, 2),
                "average": round(stats.totalAverage, 2),
                "fours": stats.totalFours,
                "sixes": stats.totalSixes,
                "wickets": stats.totalWickets,
                "bowled": stats.totalBowledOuts,
                "lbw": stats.totalLBWs,
                "caught": stats.totalCatchOuts
            }
            bowling[fmt_name] = {
                "matches": stats.totalMatchesPlayed,
                "overs": stats.totalOversBowled,
                "runs": stats.totalRuns,
                "wickets": stats.totalWickets,
                "economy": round(stats.economy, 2),
                "extras": stats.extraRuns,
                "bowled": stats.totalBowledOuts,
                "lbw": stats.totalLBWs,
                "caught": stats.totalCatchOuts
            }
        prompt = f"""You are a cricket analyst. Summarize the following head-to-head stats between batter {batterName} and bowler {bowlerName} in natural language, like a professional commentator would:


       Test Runs scored: {pvpResult[0].totalRuns}
       Test Balls faced: {pvpResult[0].totalBallsFaced}
       Test Strike rate: {pvpResult[0].totalStrikeRate:.2f}
       Test Average: {pvpResult[0].totalAverage:.2f}
       Test Fours: {pvpResult[0].totalFours}
       Test Sixes: {pvpResult[0].totalSixes}
       Test Wickets lost: {pvpResult[0].totalWickets}
       Test Bowled: {pvpResult[0].totalBowledOuts}
       Test LBW: {pvpResult[0].totalLBWs}
       Test Caught: {pvpResult[0].totalCatchOuts}
       Test Matches played: {pvpResult[0].totalMatchesPlayed}
      
       ODI Runs scored: {pvpResult[1].totalRuns}
       ODI Balls faced: {pvpResult[1].totalBallsFaced}
       ODI Strike rate: {pvpResult[1].totalStrikeRate:.2f}
       ODI Average: {pvpResult[1].totalAverage:.2f}
       ODI Fours: {pvpResult[1].totalFours}
       ODI Sixes: {pvpResult[1].totalSixes}
       ODI Wickets lost: {pvpResult[1].totalWickets}
       ODI Bowled: {pvpResult[1].totalBowledOuts}
       ODI LBW: {pvpResult[1].totalLBWs}
       ODI Caught: {pvpResult[1].totalCatchOuts}
       ODI Matches played: {pvpResult[1].totalMatchesPlayed}


       T20 Runs scored: {pvpResult[2].totalRuns}
       T20 Balls faced: {pvpResult[2].totalBallsFaced}
       T20 Strike rate: {pvpResult[2].totalStrikeRate:.2f}
       T20 Average: {pvpResult[2].totalAverage:.2f}
       T20 Fours: {pvpResult[2].totalFours}
       T20 Sixes: {pvpResult[2].totalSixes}
       T20 Wickets lost: {pvpResult[2].totalWickets}
       T20 Bowled: {pvpResult[2].totalBowledOuts}
       T20 LBW: {pvpResult[2].totalLBWs}
       T20 Caught: {pvpResult[2].totalCatchOuts}
       T20 Matches played: {pvpResult[2].totalMatchesPlayed}
      


       A format with 0 balls faced means the two have never met in it.


   Write plain text for a terminal. No markdown symbols such as ** or #. Use exactly this structure:


   MATCHUP REPORT: {batterName} vs {bowlerName}


   For each of Test, ODI and T20, in that order:
   [FORMAT NAME]
   - Edge: Batter, Bowler, or Even, with a one-line reason citing at least two numbers
   - Key numbers: runs, balls, strike rate, dismissals, fours, sixes
   - Batter strengths and weaknesses: one bullet each
   - Bowler strengths and weaknesses: one bullet each
   If a format has fewer than 30 balls, write one line saying the sample is too small to conclude anything and skip the rest of that section. If it has 0 balls, write "No data."


   OVERALL VERDICT
   - Who comes out ahead across formats and why (2-3 bullets)


   TIPS
   - For the batter: 2-3 bullets
   - For the bowler: 2-3 bullets


   Keep every bullet to one sentence."""
        pvpResponse = client.models.generate_content(model="gemini-3.1-flash-lite", contents=prompt)
        return {
         "mode": "PVP",
         "batter": batterName,
         "bowler": bowlerName,
         "batting": batting,
         "bowling": bowling,
         "summary": pvpResponse.text
     }

    elif("PVG" in modeResponse[0]):
         playerID = modeResponse[1].strip()
         venueID = modeResponse[2].strip()
         playerName = ""
         with open("fuzzy_search/names.csv", mode="r", newline="", encoding="utf-8") as f:
                
                    reader = csv.reader(f)
                    for row in reader:
                        if row and row[0] == playerID:
                            playerName = row[1]
                        
        # look up venue name from register
         venueName = ""
         with open("fuzzy_search/venue_names.csv", mode="r", newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            for row in reader:
                if row and row[0] == venueID:
                    venueName = row[1]  # name column
                    break
        
         if not venueName:
            return {"mode": "ERROR", "message": "Venue not found"}

         venueKey = findVenueKey(prompt,venueName)

         pvgResult = statsPVP.queryPVG(playerID, f"%{venueKey}%")
         batting_stats = [pvgResult.battingTest, pvgResult.battingODI, pvgResult.battingT20]
         bowling_stats = [pvgResult.bowlingTest, pvgResult.bowlingODI, pvgResult.bowlingT20]
         formats = ["Test", "ODI", "T20"]
         batting = {}
         bowling = {}
         for i, stats in enumerate(batting_stats):
            batting[formats[i]] = {
                "matches": stats.totalMatchesPlayed,
                "runs": stats.totalRuns,
                "balls": stats.totalBallsFaced,
                "strike_rate": round(stats.totalStrikeRate, 2),
                "average": round(stats.totalAverage, 2),
                "fours": stats.totalFours,
                "sixes": stats.totalSixes,
                "dismissals": stats.totalDismissals,
                "bowled": stats.totalBowledOuts,
                "lbw": stats.totalLBWs,
                "caught": stats.totalCatchOuts
            }

         for i, stats in enumerate(bowling_stats):
            bowling[formats[i]] = {
                "matches": stats.totalMatchesPlayed,
                "overs": stats.totalOversBowled,
                "runs_conceded": stats.totalRunsConceded,
                "wickets": stats.totalWickets,
                "economy": round(stats.economy, 2),
                "extras": stats.extraRuns,
                "bowled": stats.totalBowledOuts,
                "lbw": stats.totalLBWs,
                "caught": stats.totalCatchOuts
            }
         pvg_prompt = f"""You are a cricket analyst. Summarize the following stats for {playerID} at {venueName} in natural language, like a professional commentator would.

         Write plain text for a terminal. No markdown symbols such as ** or #. Use exactly this structure:

         GROUND REPORT: {playerName} at {venueName}

         BATTING
         - Test: {pvgResult.battingTest.totalRuns} runs, {pvgResult.battingTest.totalBallsFaced} balls, SR {pvgResult.battingTest.totalStrikeRate:.2f}, Avg {pvgResult.battingTest.totalAverage:.2f}, {pvgResult.battingTest.totalFours} fours, {pvgResult.battingTest.totalSixes} sixes, {pvgResult.battingTest.totalDismissals} dismissals across {pvgResult.battingTest.totalMatchesPlayed} matches
         - ODI: {pvgResult.battingODI.totalRuns} runs, {pvgResult.battingODI.totalBallsFaced} balls, SR {pvgResult.battingODI.totalStrikeRate:.2f}, Avg {pvgResult.battingODI.totalAverage:.2f}, {pvgResult.battingODI.totalFours} fours, {pvgResult.battingODI.totalSixes} sixes, {pvgResult.battingODI.totalDismissals} dismissals across {pvgResult.battingODI.totalMatchesPlayed} matches
         - T20: {pvgResult.battingT20.totalRuns} runs, {pvgResult.battingT20.totalBallsFaced} balls, SR {pvgResult.battingT20.totalStrikeRate:.2f}, Avg {pvgResult.battingT20.totalAverage:.2f}, {pvgResult.battingT20.totalFours} fours, {pvgResult.battingT20.totalSixes} sixes, {pvgResult.battingT20.totalDismissals} dismissals across {pvgResult.battingT20.totalMatchesPlayed} matches

         BOWLING
         - Test: {pvgResult.bowlingTest.totalWickets} wickets, {pvgResult.bowlingTest.totalOversBowled} overs, {pvgResult.bowlingTest.totalRunsConceded} runs conceded, economy {pvgResult.bowlingTest.economy:.2f} across {pvgResult.bowlingTest.totalMatchesPlayed} matches
         - ODI: {pvgResult.bowlingODI.totalWickets} wickets, {pvgResult.bowlingODI.totalOversBowled} overs, {pvgResult.bowlingODI.totalRunsConceded} runs conceded, economy {pvgResult.bowlingODI.economy:.2f} across {pvgResult.bowlingODI.totalMatchesPlayed} matches
         - T20: {pvgResult.bowlingT20.totalWickets} wickets, {pvgResult.bowlingT20.totalOversBowled} overs, {pvgResult.bowlingT20.totalRunsConceded} runs conceded, economy {pvgResult.bowlingT20.economy:.2f} across {pvgResult.bowlingT20.totalMatchesPlayed} matches

         If a format has 0 balls faced and 0 balls bowled, write "No data."

         VERDICT
         - 2-3 bullets summarizing how this player performs at this ground overall

         Keep every bullet to one sentence."""

         pvgResponse = client.models.generate_content(model="gemini-3.1-flash-lite", contents=pvg_prompt)
         return {
         "mode": "PVG",
         "player": playerName,
         "venue": venueName,
         "batting": batting,
         "bowling": bowling,
         "summary": pvgResponse.text
        }
    elif "OQ" in modeResponse[0]:
        return {
         "mode": "OQ",
         "summary": modeResponse[1].strip()
     }
def findVenueKey(prompt, venueName):
    promptWords = set(prompt.lower().split())
    venueWords = set(venueName.lower().replace(",", "").split())
    overlap = promptWords & venueWords
    if overlap:
        return max(overlap, key=len)
    
    return max(venueName.split(",")[0].split(), key=len)
     
if __name__ == "__main__":
    user_input = input("Enter the statistic or cricket insight you want: ")
    print(json.dumps(processQuery(user_input), indent=2))
