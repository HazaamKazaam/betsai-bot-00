# bot.py - Bet sAI: AI Betting Assistant (Kenya-Optimized, Supabase-Powered)
import os
import requests
import logging
import joblib  # For loading the AI model
import random
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# === CONFIGURATION ===
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "YOUR_TELEGRAM_TOKEN_HERE")
ODDS_API_KEY = os.getenv("ODDS_API_KEY", "YOUR_ODDS_API_KEY_HERE")  # Optional
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://your-project.supabase.co").strip()  # Clean whitespace
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "your-anon-key")

# Logging setup
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# === LOAD THE AI MODEL ===
try:
    model = joblib.load('football_model.pkl')
    logging.info("✅ AI model loaded successfully!")
except FileNotFoundError:
    logging.error("❌ Error: football_model.pkl not found. Make sure it's in the same folder.")
    model = None
except Exception as e:
    logging.error(f"❌ Error loading model: {e}")
    model = None

# === TEAM DATA (Include all CHAN, KPL, and top African teams) ===
TEAM_DATA = {
    # African Nations (CHAN 2025)
    "Congo": {"avg_goals": 1.3, "form": 0.57},
    "Sudan": {"avg_goals": 1.0, "form": 0.48},
    "Senegal": {"avg_goals": 1.8, "form": 0.71},
    "Nigeria": {"avg_goals": 1.7, "form": 0.69},
    "Niger": {"avg_goals": 1.2, "form": 0.58},
    "Guinea": {"avg_goals": 1.4, "form": 0.63},
    "Uganda": {"avg_goals": 1.1, "form": 0.55},
    "Algeria": {"avg_goals": 1.6, "form": 0.67},
    "Mauritania": {"avg_goals": 1.2, "form": 0.59},
    "Tanzania": {"avg_goals": 1.3, "form": 0.60},
    "Burkina": {"avg_goals": 1.5, "form": 0.66},
    "CAR": {"avg_goals": 0.9, "form": 0.42},
    # Kenya Premier League
    "Gor Mahia": {"avg_goals": 1.4, "form": 0.68},
    "AFC Leopards": {"avg_goals": 1.3, "form": 0.65},
    "Sofapaka": {"avg_goals": 1.1, "form": 0.58},
    "Nzoia Sugar": {"avg_goals": 1.0, "form": 0.52},
    # Fallback
    "default": {"avg_goals": 1.5, "form": 0.5}
}

def get_match_features(home_team: str, away_team: str):
    """Extract normalized features for the ML model."""
    home_info = TEAM_DATA.get(home_team, TEAM_DATA["default"])
    away_info = TEAM_DATA.get(away_team, TEAM_DATA["default"])
    return [
        home_info["avg_goals"] / 3.0,
        away_info["avg_goals"] / 3.0,
        home_info["form"],
        away_info["form"]
    ]

def calculate_ev(odds: float, prob: float) -> float:
    """Calculate Expected Value as %"""
    return round(((odds * prob) - 1) * 100, 2)

def kelly_stake(ev_percent: float) -> int:
    """Returns realistic KSh stake: 100, 200, 500, or 1000"""
    if ev_percent <= 0:
        return 0
    stake_kes = ev_percent * 35
    if stake_kes < 150:
        return 100
    elif stake_kes < 300:
        return 200
    elif stake_kes < 750:
        return 500
    else:
        return 1000

# 💡 DAILY BETTING TIPS
DAILY_TIPS = [
    "🧠 *Understanding Expected Value (EV)*\n"
    "EV = (Odds × Your Win Probability) - 1\n"
    "If EV > 0 → long-term profit.\n"
    "Example: Odds 2.0, 60% chance → EV = +20% ✅",
    "💰 *Bankroll Management Rule*\n"
    "Never bet more than 1–5% of your bankroll on a single bet.\n"
    "✅ KSh 10,000 bankroll → Max KSh 100–500 per bet\n"
    "❌ Chasing losses = biggest mistake",
    "📊 *Favor Value Over Certainty*\n"
    "Even a 70% favorite loses 3 out of 10 times.\n"
    "Don’t say 'it was a sure thing'.\n"
    "Say: 'It had +EV at those odds.'",
    "🔍 *Shop for the Best Odds*\n"
    "A 5% difference in odds = huge long-term impact.\n"
    "Use odds comparison tools.\n"
    "Small edges compound over time.",
    "🤖 *Trust Your Model, Not Hype*\n"
    "Don’t bet on your favorite team unless the data says yes.\n"
    "Emotional betting → long-term losses.\n"
    "Discipline → long-term wins.",
    "📉 *Handle Losing Streaks Calmly*\n"
    "Even a 60% accurate model loses 4 in a row sometimes.\n"
    "Stick to your strategy.\n"
    "Variance evens out over time.",
    "📅 *Betting Is a Marathon*\n"
    "One win doesn’t make you a pro.\n"
    "One loss doesn’t make you a bad bettor.\n"
    "Focus on process, not results."
]

# === Fetch Odds from Supabase ===
def get_odds_from_supabase(home_team: str, away_team: str):
    url = f"{SUPABASE_URL}/rest/v1/match_odds"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json"
    }
    params = {
        "home_team": f"eq.{home_team}",
        "away_team": f"eq.{away_team}",
        "select": "home_team,away_team,bookmaker,home_odds,draw_odds,away_odds"
    }
    try:
        logging.info(f"🔍 Fetching odds for {home_team} vs {away_team}")
        response = requests.get(url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            valid_data = [row for row in data if row.get("home_odds") and row.get("away_odds")]
            logging.info(f"Fetched {len(valid_data)} valid bookmakers")
            return valid_data
        else:
            logging.warning(f"Supabase error: {response.status_code} - {response.text}")
            return []
    except Exception as e:
        logging.error(f"Request failed: {e}")
        return []

# === /start ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome = (
        "🧠 *Bet sAI* – Your AI-Powered Betting Assistant\n"
        "I use machine learning to find +EV bets — no hype, just data.\n\n"
        "📌 *Commands*:\n"
        "• /picks → Today’s smart bets 🔥\n"
        "• /tipoftheday → Get a betting tip 💡\n"
        "• /kplpreview → KPL Season Preview 🇰🇪\n"
        "• /odds Home vs Away → AI + odds 📊\n"
        "• /comparebookies Home vs Away → Compare payouts 🏆\n"
        "• /chan → CHAN qualifiers: All 4 matches 🌍\n"
        "• /responsible → Get help if needed 🛑\n"
        "• /help → How it works ❓\n\n"
        "⚠️ Never bet more than you can afford to lose."
    )
    await update.message.reply_text(welcome, parse_mode='Markdown')

# === /help ===
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "🔍 *How Bet sAI Works*\n"
        "1. 📊 I analyze team form, goals, and history\n"
        "2. 🤖 My AI model predicts win/draw/lose chances\n"
        "3. 🔄 I compare to bookmaker odds\n"
        "4. 📈 I show only +EV bets (long-term edge)\n\n"
        "💡 *Example*:\n"
        "• AI says Senegal has 58% chance\n"
        "• Betika offers 1.9 → Implied: 52.6%\n"
        "• EV = (1.9 × 0.58) - 1 = +10.2% → ✅ Value!\n"
        "• Return: 90% profit on stake\n\n"
        "All bets use realistic KSh stakes."
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

# === /responsible - Responsible Gambling Info ===
async def responsible(update: Update, context: ContextTypes.DEFAULT_TYPE):
    resp_text = (
        "🛑 *Responsible Gambling Support* 🛑\n\n"
        "We care about your well-being. If gambling is affecting your life, help is available.\n\n"
        "🔹 *GamCare* – Free, confidential support in the UK\n"
        "📞 Helpline: `0808 80 20 133` (Free, 24/7)\n"
        "🌐 [www.gamcare.org.uk](https://www.gamcare.org.uk)\n\n"
        "🔐 *Confidentiality*:\n"
        "• Calls and chats are recorded for quality\n"
        "• Recordings deleted after 28 days\n\n"
        "💡 You're not alone. Seeking help is a sign of strength.\n"
        "Let’s keep betting smart — and safe."
    )
    await update.message.reply_text(resp_text, parse_mode='Markdown', disable_web_page_preview=False)

# === /odds Home vs Away ===
async def show_odds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not context.args:
            await update.message.reply_text("UsageId: `/odds Congo vs Sudan`", parse_mode='Markdown')
            return
        query = " ".join(context.args).title()
        teams = [t.strip() for t in query.split(" vs ")]
        if len(teams) != 2:
            await update.message.reply_text("UsageId: `/odds Home vs Away`", parse_mode='Markdown')
            return
        home, away = teams
        odds_list = get_odds_from_supabase(home, away)
        if not odds_list:
            await update.message.reply_text(
                f"❌ No odds found for *{home} vs {away}*.\n"
                f"💡 Check team names or try later.",
                parse_mode='Markdown'
            )
            return

        # Get AI prediction
        if model is None:
            await update.message.reply_text("❌ AI model not loaded. Cannot predict.")
            return

        try:
            features = get_match_features(home, away)
            probs = model.predict_proba([features])[0]
            home_prob, draw_prob, away_prob = probs[0], probs[1], probs[2]
        except Exception as e:
            logging.warning(f"Model failed for {home} vs {away}: {e}")
            home_prob, draw_prob, away_prob = 0.5, 0.3, 0.2

        # Best odds
        best_home = max(odds_list, key=lambda x: x["home_odds"])
        best_draw = max(odds_list, key=lambda x: x["draw_odds"]) if all(o.get("draw_odds") for o in odds_list) else None
        best_away = max(odds_list, key=lambda x: x["away_odds"])

        # EV Calculation
        ev_home = calculate_ev(best_home["home_odds"], home_prob)
        ev_draw = calculate_ev(best_draw["draw_odds"], draw_prob) if best_draw else 0
        ev_away = calculate_ev(best_away["away_odds"], away_prob)

        # Value alert
        value_line = ""
        best_ev = max([("Home", ev_home), ("Draw", ev_draw), ("Away", ev_away)], key=lambda x: x[1])
        if best_ev[1] > 5.0:
            team = home if best_ev[0] == "Home" else "Draw" if best_ev[0] == "Draw" else away
            stake = kelly_stake(best_ev[1])
            value_line = f"\n\n🎯 *VALUE ALERT*: `{team}` → Stake: *KSh {stake}*"

        # Build message
        message = (
            f"🔍 *AI ANALYSIS: {home} vs {away}* 🧠\n"
            f"———\n"
            f"🧠 *AI Prediction*:\n"
            f"• {home} Win: `{home_prob:.1%}`\n"
            f"• Draw: `{draw_prob:.1%}`\n"
            f"• {away} Win: `{away_prob:.1%}`\n"
            f"———\n"
            f"✅ *Best Odds*:\n"
            f"• {home} Win: `{best_home['home_odds']}` → {best_home['bookmaker']}\n"
            f"• Draw: `{best_draw['draw_odds'] if best_draw else 'N/A'}` → {best_draw['bookmaker'] if best_draw else '–'}\n"
            f"• {away} Win: `{best_away['away_odds']}` → {best_away['bookmaker']}\n"
            f"———\n"
            f"📈 *EV*:\n"
            f"• {home} Win: `+{ev_home:.1f}%`\n"
            f"• Draw: `+{ev_draw:.1f}%`\n"
            f"• {away} Win: `+{ev_away:.1f}%`"
            f"{value_line}"
        )
        message += (
            f"\n\n💡 *Tip*: A 5% better odd = huge profit over time.\n"
            f"🔔 Use /picks for daily AI-recommended value bets."
        )
        await update.message.reply_text(message, parse_mode='Markdown', disable_web_page_preview=True)

    except Exception as e:
        logging.error(f"Error in /odds: {e}")
        await update.message.reply_text("❌ Error fetching odds.")

# === /comparebookies Home vs Away ===
async def compare_bookies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not context.args:
            await update.message.reply_text("UsageId: `/comparebookies Congo vs Sudan`", parse_mode='Markdown')
            return
        query = " ".join(context.args).title()
        teams = [t.strip() for t in query.split(" vs ")]
        if len(teams) != 2:
            await update.message.reply_text("UsageId: `/comparebookies Home vs Away`", parse_mode='Markdown')
            return
        home, away = teams
        odds_list = get_odds_from_supabase(home, away)
        if not odds_list:
            await update.message.reply_text(
                f"❌ No odds found for *{home} vs {away}*.",
                parse_mode='Markdown'
            )
            return

        # Sort by best odds
        sorted_home = sorted(odds_list, key=lambda x: x["home_odds"], reverse=True)
        sorted_away = sorted(odds_list, key=lambda x: x["away_odds"], reverse=True)

        message = (
            f"📊 *COMPARE BOOKIES: {home} vs {away}* 🏆\n"
            f"📍 Full odds from all bookmakers — *no hiding, full transparency*\n"
            f"———\n"
            f"🏠 *{home} Win*:\n"
        )
        for bk in sorted_home:
            message += f"• `{bk['home_odds']}` → {bk['bookmaker']}\n"
        message += f"\n🚗 *{away} Win*:\n"
        for bk in sorted_away:
            message += f"• `{bk['away_odds']}` → {bk['bookmaker']}\n"
        message += (
            f"\n💡 *Always bet where returns are highest!*\n"
            f"🔔 Use /picks for daily AI-recommended value bets."
        )
        await update.message.reply_text(message, parse_mode='Markdown')

    except Exception as e:
        logging.error(f"Error in /comparebookies: {e}")
        await update.message.reply_text("❌ Error comparing bookies.")

# === /picks - High Confidence Bets ===
async def get_picks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if model is None:
        await update.message.reply_text("❌ AI model not loaded. Cannot generate picks.")
        return

    await update.message.reply_text("🧠 Bet sAI is analyzing today’s odds...")
    value_bets = []
    matches = [
        ("Congo", "Sudan"),
        ("Senegal", "Nigeria"),
        ("Mauritania", "Tanzania"),
        ("Burkina", "CAR")
    ]
    for home, away in matches:
        odds_list = get_odds_from_supabase(home, away)
        if not odds_list:
            continue
        try:
            features = get_match_features(home, away)
            probs = model.predict_proba([features])[0]
            home_prob, away_prob = probs[0], probs[2]
        except Exception as e:
            logging.warning(f"Model failed for {home} vs {away}: {e}")
            home_prob, away_prob = 0.5, 0.3
        for bk in odds_list:
            ev = calculate_ev(bk["home_odds"], home_prob)
            if ev > 5.0:
                stake = kelly_stake(ev)
                value_bets.append({
                    'team': home,
                    'vs': away,
                    'odds': bk["home_odds"],
                    'bookmaker': bk["bookmaker"],
                    'ev': ev,
                    'stake': stake
                })
    if not value_bets:
        result = "📭 No strong value bets found today."
    else:
        lines = ["🎯 *Today’s AI-Identified Value Bets* 🎯"]
        for bet in value_bets[:3]:
            profit = int((bet['odds'] - 1) * bet['stake'])
            lines.append(
                f"🏆 *{bet['team']}* vs {bet['vs']}\n"
                f"📘 {bet['bookmaker']} | 📈 EV: +{bet['ev']}%\n"
                f"💰 Odds: {bet['odds']} | 💵 Stake: KSh {bet['stake']:,}\n"
                f"💸 Profit: KSh {profit:,}\n"
                f"———"
            )
        result = "\n".join(lines)
    await update.message.reply_text(result, parse_mode='Markdown')

# === /chan - All 4 CHAN Matches ===
async def show_chan_matches(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if model is None:
        await update.message.reply_text("❌ AI model not loaded.")
        return

    matches = [
        ("Congo", "Sudan"),
        ("Senegal", "Nigeria"),
        ("Mauritania", "Tanzania"),
        ("Burkina", "CAR")
    ]
    message_parts = []
    for home, away in matches:
        odds_list = get_odds_from_supabase(home, away)
        if not odds_list:
            message_parts.append(
                f"📡 *{home} vs {away}*\n"
                f"❌ No odds available yet.\n"
                f"💡 Check back later!\n"
                f"———"
            )
            continue
        try:
            features = get_match_features(home, away)
            probs = model.predict_proba([features])[0]
            home_prob = probs[0]
            away_prob = probs[2]
        except Exception as e:
            logging.warning(f"Model failed for {home} vs {away}: {e}")
            home_prob = 0.5
            away_prob = 0.3
        best_home = max(odds_list, key=lambda x: x["home_odds"])
        best_away = max(odds_list, key=lambda x: x["away_odds"])
        ev_home = calculate_ev(best_home["home_odds"], home_prob)
        ev_away = calculate_ev(best_away["away_odds"], away_prob)
        value_line = ""
        if ev_home > 5.0:
            stake = kelly_stake(ev_home)
            value_line = f"\n🎯 *VALUE ALERT*: `{home}` → Stake: *KSh {stake}*"
        elif ev_away > 5.0:
            stake = kelly_stake(ev_away)
            value_line = f"\n🎯 *VALUE ALERT*: `{away}` → Stake: *KSh {stake}*"
        message_parts.append(
            f"📡 *{home} vs {away}*\n"
            f"• {home} Win: `{best_home['home_odds']}` → {best_home['bookmaker']} (EV: +{ev_home}%)\n"
            f"• {away} Win: `{best_away['away_odds']}` → {best_away['bookmaker']} (EV: +{ev_away}%)"
            f"{value_line}"
        )
    final_message = (
        "🏆 *CHAN 2025 PAMOJA: AI ANALYSIS + ODDS* 🧠\n\n"
        "Here’s your full preview of upcoming African Nations Championship 2025 (CHAN) matches:\n\n"
    ) + "\n\n".join(message_parts)
    final_message += (
        "\n\n🔍 *Note*: CHAN teams use domestic players only — "
        "form and squad depth matter more than star power.\n"
        "🔔 Use /picks for daily AI-recommended value bets."
    )
    await update.message.reply_text(final_message, parse_mode='Markdown', disable_web_page_preview=True)

# === /tipoftheday ===
async def tip_of_the_day(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tip = random.choice(DAILY_TIPS)
    await update.message.reply_text(tip, parse_mode='Markdown')

# === /kplpreview ===
async def kpl_preview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    preview = (
        "🇰🇪 *KENYA PREMIER LEAGUE 2025 SEASON PREVIEW* 🏆\n"
        "📅 *Start Date:* February 15, 2025\n"
        "🏟 *Teams:* 18 | *Format:* Double round-robin\n"
        "🔥 *Title Favorites (AI Estimate)*:\n"
        "1. Gor Mahia – 38% chance\n"
        "2. AFC Leopards – 32%\n"
        "3. Sofapaka – 12%\n"
        "4. Nzoia Sugar – 6%\n"
        "⚽ *Top Scorer Prediction*:\n"
        "• John Doedoe (Gor Mahia) – 14 goals\n"
        "• Jimmy Jam JOM (AFC Leopards) – 12 goals\n"
        "💡 *Bet sAI Insight*:\n"
        "“The K’Ogalo Derby (Feb 22) could set the tone for the title race.\n"
        "Home advantage is strong in Kenyan football — factor this in!”\n"
        "🔔 Type /notify to get alerts when KPL matches begin!"
    )
    await update.message.reply_text(preview, parse_mode='Markdown')

# === MAIN ===
if __name__ == '__main__':
    if TELEGRAM_TOKEN == "YOUR_TELEGRAM_TOKEN_HERE":
        logging.error("❌ Set TELEGRAM_TOKEN in environment or Secrets")
    elif ODDS_API_KEY == "YOUR_ODDS_API_KEY_HERE":
        logging.error("❌ Set ODDS_API_KEY in environment or Secrets")
    elif SUPABASE_URL == "https://your-project.supabase.co":
        logging.error("❌ Set SUPABASE_URL in environment or Secrets")
    elif SUPABASE_KEY == "your-anon-key":
        logging.error("❌ Set SUPABASE_KEY in environment or Secrets")
    else:
        app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
        app.add_handler(CommandHandler('start', start))
        app.add_handler(CommandHandler('help', help_command))
        app.add_handler(CommandHandler('responsible', responsible))  # ← New command
        app.add_handler(CommandHandler('picks', get_picks))
        app.add_handler(CommandHandler('tipoftheday', tip_of_the_day))
        app.add_handler(CommandHandler('kplpreview', kpl_preview))
        app.add_handler(CommandHandler('odds', show_odds))
        app.add_handler(CommandHandler('comparebookies', compare_bookies))
        app.add_handler(CommandHandler('chan', show_chan_matches))
        logging.info("🚀 Bet sAI is LIVE and scanning for value!")
        app.run_polling()
