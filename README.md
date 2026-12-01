# 🛡️ Telegram Scammer Blacklist & Alert Bot

A complete Telegram bot designed for Telegram groups and communities to protect members from scammers.

---

## 🌟 Key Features

1. **Member Scam Lookup (`/check <user>`):**
   - Any member can check if a `@username`, user ID, or crypto wallet address is on the blacklist.
2. **Scammer Directory (`/scammers` or `/list`):**
   - Displays the list of registered scammers and details.
3. **Community Reporting (`/report <user> <reason>`):**
   - Any group member can report a suspect.
   - Admins automatically receive a private notification with **[✅ Approve & Add]** and **[❌ Reject]** buttons.
4. **Admin Controls (`/add`, `/remove`, `/pending`):**
   - Group admins can directly add or remove scammers at any time.
5. **Group Protection & Auto-Alert:**
   - If a known scammer posts any message in your Telegram group, the bot immediately replies with a public scam alert warning all members not to trade with them!

---

## 🌐 Web Portal & Proof Upload System

You now have a complete web interface running at:
- **Web Portal:** `http://127.0.0.1:5050`
- **Report Scammer Form:** `http://127.0.0.1:5050/report`
- **Admin Review Panel:** `http://127.0.0.1:5050/admin`

### What People Can Submit on the Web:
- **Scammer Identifier:** Telegram username, User ID, or Phone.
- **Deal Item:** What was being purchased/traded (e.g., USDT, Telegram Channel, Account, Game Items).
- **Payment Method:** Binance Pay, Crypto (USDT/BTC/Tron), UPI (GPay/PhonePe), Bank Transfer, PayPal.
- **Payment Info:** Scammer's Binance Pay ID, Crypto Wallet, UPI ID, Bank Account Number & IFSC, PayPal email.
- **Amount Lost:** e.g., $300, ₹25,000, 500 USDT.
- **Detailed Story:** What deal was made and how the scam occurred.
- **Screenshots / Proofs:** Multiple chat logs, transaction receipts, payment screenshots.
- **Video Proof:** Video links (YouTube, Google Drive, Streamable).

### Instant Approval Flow:
1. When a user submits a report with screenshots on the website, a **Telegram Alert** is instantly sent to your Admin account with:
   - All details
   - Attached proof photos
   - **[✅ Approve & Blacklist]** and **[❌ Reject]** buttons.
2. Clicking **[Approve]** (in Telegram OR via the Web Admin panel at `/admin`):
   - Publishes the scammer record to the **Public Website Blacklist**.
   - Adds the scammer to the **Telegram Bot** so members can search (`/check`) and the bot will auto-warn the group!

---

## 🚀 Running Everything Together
```bash
./venv/bin/python3 run_all.py
```
This starts both the Flask Web Portal (`http://127.0.0.1:5050`) and your Telegram Bot (`@TheScammerListBot`) simultaneously.


### Step 1: Create Your Bot on Telegram
1. Open Telegram and search for **[@BotFather](https://t.me/BotFather)**.
2. Send `/newbot`.
3. Choose a name and a username for your bot (e.g. `MyGroupAntiScamBot`).
4. BotFather will provide an **HTTP API Token** (e.g., `7123456789:AAH...`). Copy this token.
5. **Important Group Setting:**
   - In @BotFather, send `/setprivacy` -> select your bot -> choose **Disable** (or give the bot Admin rights in your group) so the bot can read messages and detect scammers.

### Step 2: Get Your Telegram User ID
1. Search for **[@userinfobot](https://t.me/userinfobot)** on Telegram and send `/start`.
2. It will reply with your numerical ID (e.g., `123456789`).

### Step 3: Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Open `.env` and fill in your token and admin ID(s):
```env
BOT_TOKEN=7123456789:AAHxxxxxxxxxxxxxxxxxxxxxxxxx
ADMIN_IDS=123456789
```
*(If you have multiple admins, separate them with commas: `123456789,987654321`)*

### Step 4: Install Dependencies & Run
In your terminal:
```bash
# 1. Create a Python virtual environment
python3 -m venv venv

# 2. Activate the virtual environment
source venv/bin/activate

# 3. Install required packages
pip install -r requirements.txt

# 4. Start the bot
python3 bot.py
```

---

## 👥 How to Add to Your Telegram Group

1. Open your Telegram group settings -> **Add Members** -> search for your bot.
2. Promote the bot to an **Administrator** with permissions to:
   - *Delete messages* (optional)
   - *Pin messages* (optional)
   - *Invite users via link*

---

## 📖 Command Reference

| Command | Who Can Use | Description |
| :--- | :--- | :--- |
| `/check <username/id/wallet>` | Anyone | Checks if someone is registered in the scammer blacklist |
| `/scammers` or `/list` | Anyone | Shows the list of all registered scammers |
| `/report <user> <reason>` | Anyone | Submits a scam report for admin review with approval buttons |
| `/add <user> <reason>` | Admins | Directly adds or updates a scammer in the database |
| `/remove <user>` | Admins | Removes someone from the blacklist |
| `/pending` | Admins | Lists all pending scam reports submitted by members |
