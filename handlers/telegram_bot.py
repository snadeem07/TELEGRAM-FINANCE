"""Telegram bot message and command handlers"""
import logging
import json
from flask import jsonify
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from config import Config
from services import telegram_service, receipt_processor, categorization_service
from database.db import execute_query

logger = logging.getLogger(__name__)

# Initialize bot application
application = Application.builder().token(Config.TELEGRAM_BOT_TOKEN).build()


async def start_command(update: Update, context):
    """Handle /start command"""
    await update.message.reply_text(
        "👋 Welcome to Telegram Finance Tracker!\n\n"
        "I'll help you track your finances by:\n"
        "• Processing SMS transactions\n"
        "• Tracking receipts\n"
        "• Monitoring balances\n"
        "• Managing budgets\n\n"
        "Commands:\n"
        "/otp - Show latest OTP\n"
        "/balance - Show current balances\n"
        "/help - Show help"
    )


async def otp_command(update: Update, context):
    """Handle /otp command"""
    message = telegram_service.get_latest_otp()
    await update.message.reply_text(message, parse_mode='HTML')


async def balance_command(update: Update, context):
    """Handle /balance command"""
    try:
        # Get latest balances for all accounts
        balances = execute_query("""
            SELECT DISTINCT ON (account_identifier)
                account_identifier, bank_name, balance_amount, snapshot_date
            FROM balance_snapshots
            ORDER BY account_identifier, snapshot_date DESC
        """, fetch=True)

        if not balances:
            await update.message.reply_text("No balance information available yet.")
            return

        message = "💰 <b>Current Balances</b>\n\n"
        total = 0

        for bal in balances:
            message += f"🏦 <b>{bal['bank_name']}</b>\n"
            message += f"   {bal['account_identifier']}: AED {bal['balance_amount']:.2f}\n"
            message += f"   <i>Last updated: {bal['snapshot_date'].strftime('%b %d, %I:%M %p')}</i>\n\n"
            total += float(bal['balance_amount'])

        message += f"<b>Total: AED {total:.2f}</b>"

        await update.message.reply_text(message, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error in balance command: {e}")
        await update.message.reply_text("Error retrieving balances.")


async def help_command(update: Update, context):
    """Handle /help command"""
    help_text = """📚 <b>Telegram Finance Tracker Help</b>

<b>Commands:</b>
/otp - Show latest OTP code
/balance - Show current account balances
/help - Show this help message

<b>Features:</b>
• Upload receipt photos to link with transactions
• Automatic categorization of items
• Balance reconciliation and alerts
• Budget tracking

<b>How to use:</b>
1. Send SMS via iPhone Shortcut (automatic)
2. Upload receipt photo to group
3. Confirm or edit item categories
4. Track spending in Web App

Need help? Contact support.
"""
    await update.message.reply_text(help_text, parse_mode='HTML')


async def handle_photo(update: Update, context):
    """Handle receipt photo uploads"""
    try:
        # Get largest photo
        photo = update.message.photo[-1]
        file = await photo.get_file()

        # Download photo
        photo_bytes = await file.download_as_bytearray()

        # Process receipt
        await update.message.reply_text("📸 Processing receipt... This may take a moment.")

        # Process in background (in production, use task queue)
        receipt_id = await receipt_processor.process_receipt_upload(
            photo_bytes,
            update.message.message_id,
            update.message.chat_id
        )

        if receipt_id:
            logger.info(f"Receipt {receipt_id} processed from Telegram message {update.message.message_id}")
        else:
            await update.message.reply_text("❌ Failed to process receipt. Please try again.")

    except Exception as e:
        logger.error(f"Error handling photo: {e}")
        await update.message.reply_text("❌ Error processing receipt.")


async def handle_callback_query(update: Update, context):
    """Handle button callbacks (category selection, etc.)"""
    query = update.callback_query
    await query.answer()

    try:
        # Parse callback data
        data = json.loads(query.data)
        action = data.get('action')

        if action == 'select_category':
            await categorization_service.handle_category_selection(query, data)
        elif action == 'confirm_auto_categories':
            await categorization_service.confirm_auto_categories(query, data)
        elif action == 'review_categories':
            await categorization_service.review_categories(query, data)
        elif action == 'cash_payment':
            await receipt_processor.mark_as_cash_payment(query, data)
        elif action == 'wait_for_sms':
            await query.edit_message_text("⏳ Marked as waiting for SMS. I'll keep searching for a match.")
        else:
            await query.edit_message_text("Unknown action.")

    except Exception as e:
        logger.error(f"Error handling callback: {e}")
        await query.edit_message_text("Error processing your request.")


# Register handlers
application.add_handler(CommandHandler("start", start_command))
application.add_handler(CommandHandler("otp", otp_command))
application.add_handler(CommandHandler("balance", balance_command))
application.add_handler(CommandHandler("help", help_command))
application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
application.add_handler(CallbackQueryHandler(handle_callback_query))


def handle_update(request):
    """Handle incoming Telegram webhook update"""
    try:
        # Parse update
        update_data = request.get_json()

        # Process update asynchronously
        import asyncio
        asyncio.run(application.process_update(Update.de_json(update_data, application.bot)))

        return jsonify({'status': 'ok'}), 200

    except Exception as e:
        logger.error(f"Error handling Telegram update: {e}")
        return jsonify({'error': 'Internal error'}), 500
