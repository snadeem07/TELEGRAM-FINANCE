"""Telegram bot service for sending messages"""
import logging
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from config import Config
from database.db import execute_query

logger = logging.getLogger(__name__)

# Initialize bot
bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)


def send_transaction_message(transaction_id: int):
    """Send transaction notification to Telegram group"""
    try:
        # Get transaction details
        trans = execute_query("""
            SELECT t.*, r.raw_text
            FROM transactions t
            LEFT JOIN raw_sms r ON r.id = t.raw_sms_id
            WHERE t.id = %s
        """, (transaction_id,), fetch_one=True)

        if not trans:
            return False

        # Format message
        message = _format_transaction_message(trans)

        # Send to group
        sent_msg = bot.send_message(
            chat_id=Config.TELEGRAM_GROUP_CHAT_ID,
            text=message,
            parse_mode=ParseMode.HTML
        )

        # Update raw_sms with telegram message ID
        if trans.get('raw_sms_id'):
            execute_query("""
                UPDATE raw_sms
                SET telegram_message_id = %s, telegram_sent = TRUE
                WHERE id = %s
            """, (sent_msg.message_id, trans['raw_sms_id']))

        logger.info(f"Transaction {transaction_id} sent to Telegram")
        return True

    except Exception as e:
        logger.error(f"Error sending transaction message: {e}")
        return False


def send_failed_transaction_message(transaction_id: int):
    """Send failed transaction notification"""
    try:
        trans = execute_query("""
            SELECT * FROM transactions WHERE id = %s
        """, (transaction_id,), fetch_one=True)

        if not trans:
            return False

        message = f"""❌ <b>Transaction Failed</b>

💳 {trans.get('merchant_name', 'Unknown')}
💰 {trans.get('original_currency', 'AED')} {trans.get('original_amount', 0):.2f}
📅 {trans['transaction_date'].strftime('%b %d, %Y %I:%M %p')}

🚫 <b>Reason:</b> {trans.get('failure_reason', 'Unknown reason')}

🏦 {trans.get('bank_name', 'Bank')}: {trans.get('card_number', trans.get('account_number', 'Unknown'))}
"""

        bot.send_message(
            chat_id=Config.TELEGRAM_GROUP_CHAT_ID,
            text=message,
            parse_mode=ParseMode.HTML
        )

        return True

    except Exception as e:
        logger.error(f"Error sending failed transaction message: {e}")
        return False


def send_balance_mismatch_alert(mismatch_id: int):
    """Send balance mismatch alert"""
    try:
        mismatch = execute_query("""
            SELECT * FROM balance_mismatches WHERE id = %s
        """, (mismatch_id,), fetch_one=True)

        if not mismatch:
            return False

        message = f"""⚠️ <b>Balance Mismatch Detected!</b>

🏦 Account: {mismatch['account_identifier']}
🏦 Bank: {mismatch.get('bank_name', 'Unknown')}

💰 Previous Balance: {mismatch['previous_balance']:.2f} AED
📊 Expected Balance: {mismatch['expected_balance']:.2f} AED
💵 Actual Balance: {mismatch['actual_balance']:.2f} AED

❗️ <b>Missing Amount: {mismatch['difference_amount']:.2f} AED</b>

⏱ Time Gap: {mismatch.get('time_gap_hours', 0):.1f} hours

This suggests a transaction may be missing. Please check your SMS or bank statement.
"""

        sent_msg = bot.send_message(
            chat_id=Config.TELEGRAM_GROUP_CHAT_ID,
            text=message,
            parse_mode=ParseMode.HTML
        )

        # Update mismatch alert
        execute_query("""
            UPDATE balance_mismatches
            SET alert_sent = TRUE, alert_sent_at = NOW(), telegram_alert_msg_id = %s
            WHERE id = %s
        """, (sent_msg.message_id, mismatch_id))

        return True

    except Exception as e:
        logger.error(f"Error sending balance mismatch alert: {e}")
        return False


def _format_transaction_message(trans: dict) -> str:
    """Format transaction for Telegram message"""

    # Emoji based on type
    if trans['transaction_type'] == 'credit':
        emoji = '💚'
    elif trans['transaction_type'] in ['debit', 'transfer_out']:
        emoji = '💳'
    elif trans['transaction_type'] == 'transfer_in':
        emoji = '💰'
    else:
        emoji = '💵'

    # Format amount
    amount = trans.get('total_aed_amount') or trans.get('aed_amount', 0)
    currency = trans.get('original_currency', 'AED')
    original_amount = trans.get('original_amount', amount)

    # Build message
    message = f"""{emoji} <b>Transaction Alert</b>

🏪 <b>{trans.get('merchant_name', trans.get('recipient_name', 'Unknown'))}</b>
"""

    # Show original currency if different from AED
    if currency != 'AED' and original_amount:
        message += f"💵 {currency} {original_amount:.2f}"
        if amount:
            message += f" (≈ AED {amount:.2f})"
        message += "\n"
    else:
        message += f"💵 AED {amount:.2f}\n"

    # Date
    if trans.get('transaction_date'):
        message += f"📅 {trans['transaction_date'].strftime('%b %d, %Y %I:%M %p')}\n"

    # Balance if available
    if trans.get('balance_after'):
        verified = "✅" if trans.get('balance_verified') else "⏳"
        message += f"💰 Balance: AED {trans['balance_after']:.2f} {verified}\n"

    # Account/Card
    if trans.get('card_number'):
        message += f"💳 Card: {trans['card_number']}\n"
    elif trans.get('account_number'):
        message += f"🏦 Account: {trans['account_number']}\n"

    # Bank
    if trans.get('bank_name'):
        message += f"🏦 {trans['bank_name']}\n"

    # Category if set
    if trans.get('category'):
        message += f"📂 {trans['category']}\n"

    return message


def get_latest_otp():
    """Get latest OTP for /otp command"""
    try:
        otp = execute_query("""
            SELECT o.*, r.raw_text
            FROM otp_messages o
            LEFT JOIN raw_sms r ON r.id = o.raw_sms_id
            ORDER BY o.received_at DESC
            LIMIT 1
        """, fetch_one=True)

        if not otp:
            return "No OTP messages found."

        # Calculate time ago
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        received = otp['received_at']
        time_diff = now - received
        minutes_ago = int(time_diff.total_seconds() / 60)

        message = f"""🔐 <b>Latest OTP</b>

<b>Code: {otp.get('otp_code', 'N/A')}</b>

Purpose: {otp.get('purpose', 'N/A')}
"""

        if otp.get('amount'):
            message += f"Amount: AED {otp['amount']:.2f}\n"

        if otp.get('recipient'):
            message += f"To: {otp['recipient']}\n"

        message += f"\n⏱ Received: {minutes_ago} minute{'s' if minutes_ago != 1 else ''} ago"

        if otp.get('expires_at'):
            message += f"\n⚠️ Expires in: 10 minutes"

        message += "\n\n<b>⚠️ Never share OTPs with anyone!</b>"

        return message

    except Exception as e:
        logger.error(f"Error getting latest OTP: {e}")
        return "Error retrieving OTP."
