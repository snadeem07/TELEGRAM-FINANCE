"""Receipt processing service"""
import logging
from datetime import datetime, timedelta
from database.db import execute_query
from services.gemini_service import process_receipt_image
from services import categorization_service
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from config import Config
import json

logger = logging.getLogger(__name__)


async def process_receipt_upload(photo_bytes: bytes, telegram_msg_id: int, chat_id: int):
    """
    Process uploaded receipt image

    Args:
        photo_bytes: Image data
        telegram_msg_id: Telegram message ID
        chat_id: Telegram chat ID

    Returns:
        receipt_id if successful
    """
    try:
        # Extract data from receipt using Gemini Vision
        receipt_data = process_receipt_image(photo_bytes)

        if receipt_data.get('error'):
            logger.error(f"Receipt OCR error: {receipt_data['error']}")
            return None

        # Store receipt
        receipt_query = """
            INSERT INTO receipts (
                telegram_message_id, merchant_name, merchant_from_receipt,
                receipt_date, receipt_time, receipt_number,
                total_amount, currency, tax_amount, subtotal,
                match_status, gemini_vision_response, ocr_confidence
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s
            ) RETURNING id
        """

        result = execute_query(receipt_query, (
            telegram_msg_id,
            receipt_data.get('merchant_name'),
            receipt_data.get('merchant_name'),  # Same for now
            receipt_data.get('receipt_date'),
            receipt_data.get('receipt_time'),
            receipt_data.get('receipt_number'),
            receipt_data.get('total'),
            receipt_data.get('currency', 'AED'),
            receipt_data.get('tax_vat'),
            receipt_data.get('subtotal'),
            json.dumps(receipt_data),
            receipt_data.get('ocr_confidence', 0.8)
        ), fetch_one=True)

        receipt_id = result['id']
        logger.info(f"Receipt {receipt_id} created with {len(receipt_data.get('items', []))} items")

        # Store receipt items
        items = receipt_data.get('items', [])
        for item in items:
            execute_query("""
                INSERT INTO receipt_items (
                    receipt_id, item_name, item_name_cleaned, item_description,
                    quantity, unit, unit_price, total_price,
                    brand_name, product_size, line_number,
                    category_source, category_confidence
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', 0.0
                )
            """, (
                receipt_id,
                item.get('item_name'),
                item.get('item_name_cleaned'),
                item.get('item_description'),
                item.get('quantity'),
                item.get('unit'),
                item.get('unit_price'),
                item.get('total_price'),
                item.get('brand'),
                f"{item.get('quantity')} {item.get('unit')}" if item.get('unit') else None,
                item.get('line_number')
            ))

        # Try to match with transaction
        matched_transaction = await find_matching_transaction(receipt_id, receipt_data)

        if matched_transaction:
            # Link receipt to transaction
            execute_query("""
                UPDATE receipts SET transaction_id = %s, match_status = 'matched', matched_at = NOW()
                WHERE id = %s
            """, (matched_transaction['id'], receipt_id))

            execute_query("""
                UPDATE transactions SET has_receipt = TRUE, receipt_id = %s
                WHERE id = %s
            """, (receipt_id, matched_transaction['id']))

            execute_query("""
                UPDATE receipt_items SET transaction_id = %s WHERE receipt_id = %s
            """, (matched_transaction['id'], receipt_id))

            # Start categorization process
            await categorization_service.start_item_categorization(receipt_id, chat_id)

        else:
            # No match found - ask user
            await ask_user_payment_method(receipt_id, receipt_data, chat_id)

        return receipt_id

    except Exception as e:
        logger.error(f"Error processing receipt upload: {e}")
        return None


async def find_matching_transaction(receipt_id: int, receipt_data: dict):
    """
    Find matching transaction for receipt

    Args:
        receipt_id: Receipt ID
        receipt_data: Extracted receipt data

    Returns:
        Transaction dict if found, None otherwise
    """
    try:
        total_amount = receipt_data.get('total')
        receipt_date = receipt_data.get('receipt_date')

        if not total_amount or not receipt_date:
            return None

        # Search for exact amount match within 30 days before receipt date
        search_query = """
            SELECT * FROM transactions
            WHERE total_aed_amount = %s
              AND transaction_status = 'success'
              AND has_receipt = FALSE
              AND transaction_date >= %s::date - INTERVAL '30 days'
              AND transaction_date <= %s::date + INTERVAL '1 day'
            ORDER BY ABS(EXTRACT(EPOCH FROM (transaction_date - %s::timestamp)))
            LIMIT 1
        """

        match = execute_query(
            search_query,
            (total_amount, receipt_date, receipt_date, receipt_date),
            fetch_one=True
        )

        if match:
            logger.info(f"Found matching transaction {match['id']} for receipt {receipt_id}")
            return match

        return None

    except Exception as e:
        logger.error(f"Error finding matching transaction: {e}")
        return None


async def ask_user_payment_method(receipt_id: int, receipt_data: dict, chat_id: int):
    """Ask user if this was a cash payment"""
    from telegram import Bot
    bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)

    try:
        message = f"""💰 <b>Receipt Processed</b>

🏪 {receipt_data.get('merchant_name', 'Unknown')}
💵 {receipt_data.get('currency', 'AED')} {receipt_data.get('total', 0):.2f}
📅 {receipt_data.get('receipt_date', 'Unknown date')}
📦 {len(receipt_data.get('items', []))} items

❓ No matching SMS transaction found.

Was this paid in cash?
"""

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("💵 Yes, Cash", callback_data=json.dumps({
                    'action': 'cash_payment',
                    'receipt_id': receipt_id
                })),
                InlineKeyboardButton("⏳ Wait for SMS", callback_data=json.dumps({
                    'action': 'wait_for_sms',
                    'receipt_id': receipt_id
                }))
            ]
        ])

        await bot.send_message(
            chat_id=chat_id,
            text=message,
            parse_mode='HTML',
            reply_markup=keyboard
        )

    except Exception as e:
        logger.error(f"Error asking user about payment method: {e}")


async def mark_as_cash_payment(query, data):
    """Mark receipt as cash payment and create manual transaction"""
    try:
        receipt_id = data.get('receipt_id')

        # Get receipt
        receipt = execute_query("""
            SELECT * FROM receipts WHERE id = %s
        """, (receipt_id,), fetch_one=True)

        if not receipt:
            await query.edit_message_text("❌ Receipt not found.")
            return

        # Create manual transaction for cash payment
        trans_query = """
            INSERT INTO transactions (
                bank_name, transaction_type, transaction_status,
                original_amount, original_currency, aed_amount, total_aed_amount,
                merchant_name, transaction_date,
                has_receipt, receipt_id, category
            ) VALUES (
                'CASH', 'debit', 'success',
                %s, %s, %s, %s,
                %s, %s,
                TRUE, %s, 'Cash Payment'
            ) RETURNING id
        """

        result = execute_query(trans_query, (
            receipt['total_amount'],
            receipt['currency'],
            receipt['total_amount'],
            receipt['total_amount'],
            receipt['merchant_name'],
            receipt['receipt_date'],
            receipt_id
        ), fetch_one=True)

        transaction_id = result['id']

        # Update receipt
        execute_query("""
            UPDATE receipts
            SET transaction_id = %s, match_status = 'cash_payment',
                matched_at = NOW(), payment_method = 'cash'
            WHERE id = %s
        """, (transaction_id, receipt_id))

        # Update receipt items
        execute_query("""
            UPDATE receipt_items SET transaction_id = %s WHERE receipt_id = %s
        """, (transaction_id, receipt_id))

        await query.edit_message_text(
            f"✅ Marked as cash payment.\n\n"
            f"💵 {receipt['currency']} {receipt['total_amount']:.2f} - {receipt['merchant_name']}\n\n"
            "Now let's categorize the items..."
        )

        # Start categorization
        await categorization_service.start_item_categorization(receipt_id, query.message.chat_id)

    except Exception as e:
        logger.error(f"Error marking as cash payment: {e}")
        await query.edit_message_text("❌ Error processing cash payment.")
