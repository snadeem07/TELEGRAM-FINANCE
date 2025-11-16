# 💰 Telegram Finance Tracker

A comprehensive finance tracking system that integrates with Telegram, processes SMS transactions from iPhone Shortcuts, and provides receipt OCR with AI-powered categorization.

## ✨ Features

### Core Features
- 📱 **SMS Transaction Processing**: Automatically receive and parse banking SMS via iPhone Shortcuts
- 🧾 **Receipt OCR**: Upload receipt photos and extract all items with Gemini Vision AI
- 🤖 **AI-Powered Categorization**: Intelligent item categorization using Google Gemini
- 💰 **Balance Reconciliation**: Automatic detection of missing transactions
- 🎯 **Budget Tracking**: Set and monitor category-based budgets
- 📊 **Web Dashboard**: Beautiful Telegram Web App for spending insights

### Transaction Management
- Real-time SMS processing and notification
- Support for multiple banks and currencies
- Foreign transaction fee tracking
- Failed transaction monitoring
- OTP code storage and retrieval (`/otp` command)

### Receipt Features
- Exact amount matching with transactions (30-day window)
- Cash payment handling
- Item-level categorization with user learning
- Price tracking across merchants
- Automatic duplicate detection

### Smart Features
- Auto-categorization based on user history (>90% confidence)
- Merchant-specific price comparison
- Budget alerts and overspend notifications
- Balance mismatch detection
- Category spending insights

## 🏗️ Architecture

```
iPhone SMS → Webhook → App Engine → Gemini API → PostgreSQL
                          ↓
                    Telegram Bot → User
                          ↓
                    Web App Dashboard
```

### Tech Stack
- **Backend**: Python 3.11 + Flask
- **Database**: PostgreSQL (Google Cloud SQL)
- **Hosting**: Google App Engine
- **AI**: Google Gemini 1.5 Flash
- **Bot**: python-telegram-bot
- **Frontend**: Vanilla JS + Telegram Web App

## 📋 Prerequisites

1. **Google Cloud Account**
   - App Engine enabled
   - Cloud SQL PostgreSQL instance (db-f1-micro recommended)
   - Gemini API access

2. **Telegram**
   - Bot Token (from @BotFather)
   - Group Chat ID

3. **iPhone** with Shortcuts app

4. **Python 3.11+** (for local development)

## 🚀 Setup Instructions

### 1. Database Setup

Create a PostgreSQL database on Google Cloud SQL:

```bash
# Create Cloud SQL instance (db-f1-micro)
gcloud sql instances create finance-tracker-db \
  --database-version=POSTGRES_15 \
  --tier=db-f1-micro \
  --region=us-central1

# Create database
gcloud sql databases create finance_tracker \
  --instance=finance-tracker-db

# Create user
gcloud sql users create finance_user \
  --instance=finance-tracker-db \
  --password=YOUR_SECURE_PASSWORD
```

### 2. Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

Configure in Google Cloud Console (App Engine > Settings > Environment Variables):
- `DATABASE_URL`: PostgreSQL connection string
- `TELEGRAM_BOT_TOKEN`: Your bot token
- `TELEGRAM_GROUP_CHAT_ID`: Your group chat ID
- `GEMINI_API_KEY`: Google Gemini API key
- `WEBHOOK_SECRET`: Random secure string
- `SECRET_KEY`: Flask secret key

### 3. Deploy to App Engine

```bash
# Install gcloud CLI if not already installed

# Login and set project
gcloud auth login
gcloud config set project YOUR_PROJECT_ID

# Deploy
gcloud app deploy
```

### 4. Initialize Database Schema

After deployment, initialize the database:

```bash
curl -X POST https://YOUR_APP_URL/admin/init-schema \
  -H "X-Admin-Secret: YOUR_WEBHOOK_SECRET"
```

### 5. Set Up Telegram Bot

1. Create bot with @BotFather
2. Get bot token
3. Create a group and add the bot
4. Get group chat ID:
   ```bash
   # Send a message in the group, then:
   curl https://api.telegram.org/bot<TOKEN>/getUpdates
   ```

5. Set webhook for bot:
   ```bash
   curl -X POST https://api.telegram.org/bot<TOKEN>/setWebhook \
     -d url=https://YOUR_APP_URL/telegram/webhook
   ```

### 6. iPhone Shortcut Setup

Create an automation in iPhone Shortcuts:

```
When: SMS received containing "AED"
Do:
  - Get Text from SMS
  - Get Current Date
  - Create Dictionary:
      raw_sms: (SMS text)
      sender: (Sender)
      received_at: (Current Date)
      secret: (WEBHOOK_SECRET)
  - Get Contents of URL:
      URL: https://YOUR_APP_URL/webhook/sms
      Method: POST
      Headers: Content-Type: application/json
      Body: (Dictionary)
```

## 📱 Usage

### Automatic SMS Processing
1. Receive banking SMS on iPhone
2. Shortcut automatically sends to webhook
3. Gemini AI parses the SMS
4. Transaction posted to Telegram group
5. Balance reconciliation runs
6. Alerts sent if balance mismatch detected

### Receipt Upload
1. Take photo of receipt
2. Send to Telegram group
3. Gemini Vision extracts all items
4. System matches with transaction (exact amount, 30 days)
5. If not found, asks: "Cash payment?"
6. Categorize items (auto-applied if learned, else user selects)
7. Updates budgets and price tracking

### Telegram Commands
- `/otp` - Show latest OTP code
- `/balance` - Show current account balances
- `/help` - Show help information

### Web App
Open Telegram Web App from group menu:
- **Overview**: Total balance, monthly spending, top categories
- **Spending**: Period-based analysis, category breakdown, top merchants
- **Budgets**: Create and track category budgets, visual progress
- **Receipts**: View all uploaded receipts

## 🗄️ Database Schema

14 tables total:
- `raw_sms` - All incoming SMS
- `transactions` - Parsed transactions
- `receipts` - Receipt data
- `receipt_items` - Individual items
- `user_item_categories` - Learning system
- `item_price_tracking` - Price history
- `category_budgets` - Budget tracking
- `balance_snapshots` - Balance history
- `balance_mismatches` - Missing transaction alerts
- `non_transaction_sms` - OTPs, promos, notifications
- `otp_messages` - OTP codes
- `merchant_mapping` - Merchant name cleaning
- `foreign_transaction_fees` - Foreign fee tracking
- `bank_fee_settings` - Bank-specific fee config

## 🎯 Categorization Flow

1. **Receipt uploaded** → Gemini Vision extracts items
2. **For each item**:
   - Check user's category history
   - If confidence >90% → Auto-apply
   - Else → Ask Gemini for suggestions
   - User selects category
   - System learns preference
3. **Update budgets** → Check thresholds → Send alerts if needed
4. **Track prices** → Compare with previous purchases → Alert if price increased

## ⚙️ Configuration

### Auto-Categorization Threshold
```python
# config.py
AUTO_CATEGORY_CONFIDENCE = 0.90  # 90% confidence required
```

### Receipt Search Window
```python
RECEIPT_SEARCH_DAYS = 30  # Search 30 days back
```

### Duplicate Detection
```python
DUPLICATE_DETECTION_MINUTES = 10  # 10-minute window
```

### Balance Tolerance
```python
BALANCE_TOLERANCE = 0.50  # ±0.50 AED tolerance
```

## 🔒 Security

- Webhook protected with secret token
- HTTPS enforced by App Engine
- SQL injection prevention via parameterized queries
- Environment variables for sensitive data
- No image storage (uses Telegram file_id)

## 💰 Cost Optimization

**Google Cloud (Monthly)**:
- App Engine: ~$0 (F1 instance, scales to zero)
- Cloud SQL: ~$7-10 (db-f1-micro)
- **Total: ~$7-10/month**

**Gemini API**:
- Flash model: Very low cost
- ~$0.01-0.05 per 100 SMS/receipts
- **Estimated: <$5/month for typical usage**

**Telegram**: Free

**Total Estimated Cost: ~$12-15/month**

## 📊 Features by Priority

### ✅ Implemented (Phase 1)
- SMS webhook + parsing
- Telegram bot + commands
- Receipt OCR + matching
- Item categorization
- Balance reconciliation
- Budget tracking
- Web App dashboard

### 🔜 Future Enhancements
- Cash transaction manual entry
- Export to CSV/PDF
- Recurring transaction detection
- Multi-user support
- Spending trends & predictions
- Warranty tracking from receipts

## 🐛 Troubleshooting

### SMS not being received
- Check iPhone Shortcut automation is enabled
- Verify webhook URL is correct
- Check webhook secret matches
- View App Engine logs: `gcloud app logs tail -s default`

### Receipt matching fails
- Ensure receipt date is within 30 days
- Check amount matches exactly
- Use "Cash payment" option if SMS not received

### Gemini API errors
- Verify API key is correct
- Check quota limits
- Review error logs

## 📝 Development

### Local Development
```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
export DATABASE_URL="postgresql://..."
export TELEGRAM_BOT_TOKEN="..."
# ... etc

# Run locally
python main.py
```

### Database Migrations
```bash
# Connect to Cloud SQL
gcloud sql connect finance-tracker-db --user=finance_user

# Run SQL files
\i database/schema.sql
```

## 📄 License

MIT License

## 🤝 Contributing

Contributions welcome! Please open an issue or PR.

---

Built with ❤️ using Google Gemini AI & Telegram
