"""
================================================================================
TELEGRAM FOOTBALL PREDICTION BOT
================================================================================
A Telegram bot wrapper for the Advanced Football Prediction Engine.

Commands:
  /start          - Welcome message & league list
  /predict        - Predict a match: /predict <home> vs <away> [in <league>]
  /upcoming       - Predict all upcoming matches in a league
  /leagues        - List available leagues
  /stats          - Show team stats & form
  /live           - Show live matches today
  /help           - Show all commands

Setup:
  1. Create a bot with @BotFather on Telegram, get your BOT_TOKEN
  2. Set BOT_TOKEN below (or use environment variable)
  3. Run: python telegram_bot.py
  4. Message your bot on Telegram!

Deployment (24/7):
  - VPS: screen / tmux / systemd
  - Free cloud: Railway.app, Render.com, Fly.io
  - Raspberry Pi: systemd service
"""

import os
import sys
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

# Try to import python-telegram-bot, provide helpful error if missing
try:
    from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
    from telegram.ext import (
        Application, CommandHandler, MessageHandler, 
        CallbackQueryHandler, ContextTypes, filters
    )
except ImportError:
    print("""
❌ ERROR: python-telegram-bot is not installed!

Install it with:
    pip install python-telegram-bot

Or update requirements.txt and run:
    pip install -r requirements.txt
""")
    sys.exit(1)

# Import our prediction engine
from football_prediction_bot import (
    APIFootballClient, DataFetcher, FootballPredictor, 
    PredictionBot, LEAGUES, SEASON
)

# ============================================================================
# CONFIGURATION
# ============================================================================

# Get token from environment variable or set directly here
# Create your bot: Message @BotFather on Telegram, type /newbot
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# Admin user IDs (for restricted commands)
ADMIN_IDS = []

# Logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ============================================================================
# GLOBAL INSTANCES (shared across handlers)
# ============================================================================

client = APIFootballClient()
fetcher = DataFetcher(client)
predictor = FootballPredictor(fetcher)

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def escape_markdown(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    if not text:
        return ""
    chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for char in chars:
        text = text.replace(char, f"\\{char}")
    return text

def format_prediction(result: dict) -> str:
    """Format prediction result for Telegram message."""
    if not result:
        return "❌ Could not generate prediction. Check team names and try again."

    home = result["home_team"]
    away = result["away_team"]
    probs = result["probabilities"]
    score = result["predicted_scoreline"]
    ou = result["over_under"]
    conf = result["confidence_score"]
    label = result["confidence_label"]

    # Confidence emoji
    conf_emoji = "🟢" if conf >= 65 else "🟡" if conf >= 50 else "🟠" if conf >= 35 else "🔴"

    # Determine favorite
    max_prob = max(probs["home_win"], probs["draw"], probs["away_win"])
    if probs["home_win"] == max_prob:
        favorite = f"🏠 {home}"
    elif probs["away_win"] == max_prob:
        favorite = f"✈️ {away}"
    else:
        favorite = "➖ Draw"

    msg = f"""
⚽ *{home} vs {away}*

📊 *OUTCOME PROBABILITIES*
🏠 Home Win: `{probs["home_win"]}%`
➖ Draw: `{probs["draw"]}%`
✈️ Away Win: `{probs["away_win"]}%`

🎯 *PREDICTED SCORELINE*
`{score["score"]}` *(Confidence: {score["confidence"]})*
Expected Goals: `{score["home_expected_goals"]} - {score["away_expected_goals"]}`

📈 *TOP 5 SCORELINES*
"""
    for i, sc in enumerate(result["top_5_scorelines"], 1):
        msg += f"`{i}. {sc["score"]}` — {sc["probability"]}\n"

    msg += f"""
📊 *OVER/UNDER GOALS*
Over 2\.5: `{ou["over_2.5"]}%` | Under 2\.5: `{ou["under_2.5"]}%`
Over 1\.5: `{ou["over_1.5"]}%` | Over 3\.5: `{ou["over_3.5"]}%`
Expected Total: `{ou["expected_total_goals"]} goals`

🎚️ *CONFIDENCE: {conf}/100* {conf_emoji}
Level: *{label}*
Favorite: *{favorite}*
"""

    # Add brief analysis
    analysis = result["analysis"]
    msg += f"""
📋 *QUICK ANALYSIS*
📝 Form: `{home}` `{analysis["home_form"]["form_string"]}` | `{away}` `{analysis["away_form"]["form_string"]}`
🏆 Positions: `{home}` #{analysis["standings"]["home"]["position"]} | `{away}` #{analysis["standings"]["away"]["position"]}
⚔️ H2H: `{home}` {analysis["head_to_head"]["team1_wins"]}W {analysis["head_to_head"]["draws"]}D {analysis["head_to_head"]["team2_wins"]}L `{away}`
🚑 Injuries: `{home}` {analysis["injuries"]["home"]["count"]} | `{away}` {analysis["injuries"]["away"]["count"]}
"""

    return msg

def format_upcoming_summary(result: dict, index: int, total: int) -> str:
    """Format a single upcoming match for batch display."""
    home = result["home_team"]
    away = result["away_team"]
    probs = result["probabilities"]
    score = result["predicted_scoreline"]
    ou = result["over_under"]
    conf = result["confidence_score"]

    conf_emoji = "🟢" if conf >= 65 else "🟡" if conf >= 50 else "🟠"

    return f"""
📌 *Match {index}/{total}*
⚽ `{home}` vs `{away}`
🎯 `{score["score"]}` | 🏠 `{probs["home_win"]}%` ➖ `{probs["draw"]}%` ✈️ `{probs["away_win"]}%`
📊 Over 2\.5: `{ou["over_2.5"]}%` | Confidence: `{conf}/100` {conf_emoji}
"""

# ============================================================================
# COMMAND HANDLERS
# ============================================================================

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    user = update.effective_user

    welcome_text = f"""
👋 Welcome, {user.first_name}!

⚽ *I'm your Advanced Football Prediction Bot*

I analyze team form, head-to-head history, Elo ratings, injuries, and more to predict match outcomes with statistical precision.

📋 *QUICK START*
• `/predict Liverpool vs Man City in Premier League`
• `/upcoming Premier League`
• `/stats Arsenal in Premier League`
• `/leagues` — See all leagues

📊 *WHAT I PREDICT*
✅ Win/Draw/Lose probabilities
✅ Exact scorelines (top 5)
✅ Over/Under 1.5, 2.5, 3.5 goals
✅ Confidence scores
✅ Detailed stats breakdown

Type `/help` for all commands.
    """

    await update.message.reply_text(welcome_text, parse_mode="Markdown")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    help_text = """
📖 *COMMAND REFERENCE*

🔮 *PREDICTIONS*
`/predict <home> vs <away> [in <league>]`
  Predict a specific match
  Example: `/predict Liverpool vs Man City in Premier League`

`/upcoming <league> [days]`
  Predict all upcoming matches in a league
  Example: `/upcoming Premier League 7`

📊 *STATS*
`/stats <team> [in <league>]`
  Show team form, position, and stats
  Example: `/stats Arsenal in Premier League`

`/live [league]`
  Show live matches happening now

📋 *INFO*
`/leagues` — List all available leagues
`/help` — Show this message

💡 *TIPS*
• League name is optional — I'll try to auto-detect
• Use full team names for best results
• Confidence scores below 50% mean the match is very close
    """

    await update.message.reply_text(help_text, parse_mode="Markdown")

async def leagues_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /leagues command."""
    text = "🏆 *AVAILABLE LEAGUES*\n\n"
    for name, info in LEAGUES.items():
        text += f"• *{name}* (ID: `{info["id"]}`)\n"

    text += "\n💡 Use the league name in commands, e.g., `in Premier League`"
    await update.message.reply_text(text, parse_mode="Markdown")

async def predict_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /predict command."""
    args = context.args

    if not args:
        await update.message.reply_text(
            "❌ Usage: `/predict <home_team> vs <away_team> [in <league>]`\n"
            "Example: `/predict Liverpool vs Man City in Premier League`",
            parse_mode="Markdown"
        )
        return

    # Parse command: predict Liverpool vs Man City in Premier League
    full_text = " ".join(args)

    # Split by " vs "
    if " vs " not in full_text.lower():
        await update.message.reply_text(
            "❌ Please use `vs` to separate teams.\n"
            "Example: `/predict Liverpool vs Man City`",
            parse_mode="Markdown"
        )
        return

    parts = full_text.lower().split(" vs ")
    home_query = parts[0].strip()

    # Check for "in <league>" in the away team part
    away_part = parts[1].strip()
    league_name = None

    if " in " in away_part.lower():
        away_league = away_part.lower().split(" in ")
        away_query = away_league[0].strip()
        league_name = away_league[1].strip().title()
    else:
        away_query = away_part

    # Send "typing" indicator
    await update.message.chat.send_action(action="typing")

    # Run prediction
    try:
        bot_core = PredictionBot()
        result = bot_core.predict_by_teams(home_query, away_query, league_name)

        if not result:
            await update.message.reply_text(
                "❌ Could not find match or teams. Try:\n"
                "• Check spelling of team names\n"
                "• Specify the league: `in Premier League`\n"
                "• Use `/leagues` to see available leagues",
                parse_mode="Markdown"
            )
            return

        formatted = format_prediction(result)
        await update.message.reply_text(formatted, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Prediction error: {e}")
        await update.message.reply_text(
            f"❌ Error generating prediction: `{str(e)}`\nPlease try again.",
            parse_mode="Markdown"
        )

async def upcoming_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /upcoming command."""
    args = context.args

    if not args:
        await update.message.reply_text(
            "❌ Usage: `/upcoming <league> [days]`\n"
            "Example: `/upcoming Premier League 7`",
            parse_mode="Markdown"
        )
        return

    league_name = args[0].title()
    days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 7

    # Validate league
    league_map = {k.lower(): v for k, v in LEAGUES.items()}
    if league_name.lower() not in league_map:
        await update.message.reply_text(
            f"❌ League `{league_name}` not found. Use `/leagues` to see available leagues.",
            parse_mode="Markdown"
        )
        return

    await update.message.chat.send_action(action="typing")

    try:
        bot_core = PredictionBot()
        results = bot_core.predict_upcoming(league_name, days)

        if not results:
            await update.message.reply_text(
                f"📅 No upcoming matches found for `{league_name}` in the next {days} days.",
                parse_mode="Markdown"
            )
            return

        # Send summary header
        header = f"📅 *UPCOMING MATCHES: {league_name}*\n*Next {days} days | {len(results)} matches*\n"
        await update.message.reply_text(header, parse_mode="Markdown")

        # Send each match as a separate message (Telegram has 4096 char limit)
        for i, result in enumerate(results, 1):
            if not result:
                continue
            summary = format_upcoming_summary(result, i, len(results))
            await update.message.reply_text(summary, parse_mode="Markdown")
            await asyncio.sleep(0.5)  # Avoid rate limits

    except Exception as e:
        logger.error(f"Upcoming error: {e}")
        await update.message.reply_text(
            f"❌ Error fetching upcoming matches: `{str(e)}`",
            parse_mode="Markdown"
        )

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stats command."""
    args = context.args

    if not args:
        await update.message.reply_text(
            "❌ Usage: `/stats <team> [in <league>]`\n"
            "Example: `/stats Arsenal in Premier League`",
            parse_mode="Markdown"
        )
        return

    full_text = " ".join(args)

    # Parse team and league
    team_query = full_text
    league_name = None

    if " in " in full_text.lower():
        parts = full_text.lower().split(" in ")
        team_query = parts[0].strip()
        league_name = parts[1].strip().title()

    await update.message.chat.send_action(action="typing")

    try:
        bot_core = PredictionBot()

        # Find team
        league_id = None
        if league_name:
            league_map = {k.lower(): v for k, v in LEAGUES.items()}
            if league_name.lower() in league_map:
                league_id = league_map[league_name.lower()]["id"]

        team = bot_core.search_team(team_query, league_id)

        if not team:
            await update.message.reply_text(
                f"❌ Team `{team_query}` not found. Try a different name or specify the league.",
                parse_mode="Markdown"
            )
            return

        # Get all leagues this team might be in
        team_leagues = []
        for name, info in LEAGUES.items():
            teams = fetcher.get_teams(info["id"])
            if any(t["team"]["id"] == team["id"] for t in teams):
                team_leagues.append((name, info["id"]))

        if not team_leagues:
            await update.message.reply_text(
                f"❌ Could not find `{team['name']}` in any tracked league.",
                parse_mode="Markdown"
            )
            return

        # Use first found league
        league_name, league_id = team_leagues[0]

        # Gather stats
        form = predictor.analyze_form(team["id"], league_id, 10)
        standings = predictor.get_league_position(team["id"], league_id)
        injuries = predictor.analyze_injuries(team["id"], league_id)
        home_perf = predictor.analyze_home_away(team["id"], league_id, "home", 10)
        away_perf = predictor.analyze_home_away(team["id"], league_id, "away", 10)

        msg = f"""
📊 *{team["name"]} — STATS*
🏆 League: {league_name}

📝 *RECENT FORM (Last {form["matches_played"]} matches)*
Form: `{form["form_string"]}`
Points: `{form["points"]}/{form["matches_played"]*3}`
Goals: `{form["goals_for"]}` scored, `{form["goals_against"]}` conceded
Clean Sheets: `{form["clean_sheets"]}`
Weighted Score: `{form["weighted_score"]}`

🏆 *LEAGUE POSITION*
Position: `#{standings["position"]}`
Points: `{standings["points"]}` (Played: `{standings["played"]}`)
Record: `{standings["won"]}`W `{standings["drawn"]}`D `{standings["lost"]}`L
GD: `{standings["gd"]}` (GF: `{standings["gf"]}` GA: `{standings["ga"]}`)

🏟️ *HOME RECORD*
Win Rate: `{home_perf["win_rate"]*100:.0f}%`
Goals: `{home_perf["avg_goals_for"]}` scored, `{home_perf["avg_goals_against"]}` conceded per game

✈️ *AWAY RECORD*
Win Rate: `{away_perf["win_rate"]*100:.0f}%`
Goals: `{away_perf["avg_goals_for"]}` scored, `{away_perf["avg_goals_against"]}` conceded per game

🚑 *INJURIES*
Players Out: `{injuries["count"]}`
Key Players: `{injuries["key_players_out"]}`
Impact: `{injuries["severity"].upper()}`
"""

        await update.message.reply_text(msg, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Stats error: {e}")
        await update.message.reply_text(
            f"❌ Error fetching stats: `{str(e)}`",
            parse_mode="Markdown"
        )

async def live_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /live command."""
    await update.message.chat.send_action(action="typing")

    try:
        # Get live fixtures across all leagues
        today = datetime.now().strftime("%Y-%m-%d")
        live_matches = []

        for name, info in LEAGUES.items():
            data = client.request("fixtures", {
                "league": info["id"],
                "season": SEASON,
                "date": today,
                "status": "LIVE"
            }, use_cache=False)

            for match in data.get("response", []):
                live_matches.append((name, match))

        if not live_matches:
            await update.message.reply_text(
                "📺 No live matches found right now. Try again later!",
                parse_mode="Markdown"
            )
            return

        msg = f"⚽ *LIVE MATCHES* ({len(live_matches)} found)\n\n"

        for league_name, match in live_matches:
            home = match["teams"]["home"]["name"]
            away = match["teams"]["away"]["name"]
            home_goals = match["goals"]["home"] or 0
            away_goals = match["goals"]["away"] or 0
            minute = match["fixture"]["status"]["elapsed"] or "?"

            msg += f"🏆 *{league_name}*\n"
            msg += f"`{home}` `{home_goals}` - `{away_goals}` `{away}`\n"
            msg += f"⏱️ Minute: `{minute}'`\n\n"

        await update.message.reply_text(msg, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Live error: {e}")
        await update.message.reply_text(
            f"❌ Error fetching live matches: `{str(e)}`",
            parse_mode="Markdown"
        )

async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle unknown commands."""
    await update.message.reply_text(
        "❓ Unknown command. Type `/help` to see available commands.",
        parse_mode="Markdown"
    )

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors."""
    logger.error(f"Update {update} caused error {context.error}")

    if update and update.effective_message:
        await update.effective_message.reply_text(
            "❌ An error occurred. Please try again later.",
            parse_mode="Markdown"
        )

# ============================================================================
# MAIN
# ============================================================================

def main():
    """Start the bot."""
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("""
╔══════════════════════════════════════════════════════════════════╗
║  ❌ ERROR: BOT TOKEN NOT SET                                    ║
╠══════════════════════════════════════════════════════════════════╣
║  1. Message @BotFather on Telegram                             ║
║  2. Type /newbot and follow instructions                         ║
║  3. Copy the token you receive                                  ║
║  4. Set it in one of these ways:                               ║
║                                                                  ║
║     Option A: Environment variable                               ║
║     export TELEGRAM_BOT_TOKEN="your_token_here"                  ║
║                                                                  ║
║     Option B: Edit the file directly                             ║
║     Change line 63 in telegram_bot.py:                          ║
║     BOT_TOKEN = "your_token_here"                                ║
╚══════════════════════════════════════════════════════════════════╝
        """)
        sys.exit(1)

    print("""
╔══════════════════════════════════════════════════════════════════╗
║  ⚽ TELEGRAM FOOTBALL PREDICTION BOT                            ║
║                                                                  ║
║  Starting up...                                                   ║
╚══════════════════════════════════════════════════════════════════╝
    """)

    # Build application
    application = Application.builder().token(BOT_TOKEN).build()

    # Add handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("leagues", leagues_command))
    application.add_handler(CommandHandler("predict", predict_command))
    application.add_handler(CommandHandler("upcoming", upcoming_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CommandHandler("live", live_command))

    # Unknown commands
    application.add_handler(MessageHandler(filters.COMMAND, unknown_command))

    # Error handler
    application.add_error_handler(error_handler)

    # Start polling
    print("✅ Bot is running! Press Ctrl+C to stop.")
    print("📱 Message your bot on Telegram to start predicting!\n")

    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
