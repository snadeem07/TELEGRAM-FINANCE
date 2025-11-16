"""SMS parsing and transaction creation service"""
import logging
from datetime import datetime
from dateutil import parser as date_parser
from database.db import execute_query
from services.gemini_service import parse_sms
from services import telegram_service, balance_service
from config import Config

logger = logging.getLogger(__name__)


def process_sms(sms_id: int):
    """
    Process a raw SMS: parse it, classify it, and store/send appropriately

    Args:
        sms_id: ID of the raw_sms record
    """
    try:
        # Get raw SMS
        sms_data = execute_query(
            "SELECT * FROM raw_sms WHERE id = %s",
            (sms_id,),
            fetch_one=True
        )

        if not sms_data:
            logger.error(f"SMS {sms_id} not found")
            return False

        # Parse with Gemini
        parsed = parse_sms(sms_data['raw_text'], sms_data['sender_name'])

        # Update raw_sms with parsing results
        execute_query("""
            UPDATE raw_sms
            SET sms_category = %s,
                parsing_status = %s,
                parsed_at = NOW(),
                gemini_response = %s
            WHERE id = %s
        """, (
            parsed.get('sms_category', 'unknown'),
            'success' if parsed.get('confidence', 0) > 0.5 else 'failed',
            json.dumps(parsed),
            sms_id
        ))

        category = parsed.get('sms_category')

        # Route based on category
        if category == 'transaction':
            return _process_transaction(sms_id, sms_data, parsed)
        elif category == 'otp':
            return _process_otp(sms_id, sms_data, parsed)
        elif category == 'promotional':
            return _process_promotional(sms_id, sms_data, parsed)
        else:
            return _process_notification(sms_id, sms_data, parsed)

    except Exception as e:
        logger.error(f"Error processing SMS {sms_id}: {e}")
        execute_query(
            "UPDATE raw_sms SET parsing_status = 'failed' WHERE id = %s",
            (sms_id,)
        )
        return False


def _process_transaction(sms_id: int, sms_data: dict, parsed: dict):
    """Process transaction SMS"""
    try:
        # Parse transaction date
        trans_date = None
        if parsed.get('transaction_date'):
            try:
                trans_date = date_parser.parse(parsed['transaction_date'])
            except:
                pass

        if not trans_date:
            trans_date = sms_data['received_at']

        # Determine account identifier
        account_or_card = 'unknown'
        if parsed.get('account_number'):
            account_or_card = 'account'
        elif parsed.get('card_number'):
            account_or_card = 'card'

        # Insert transaction
        trans_query = """
            INSERT INTO transactions (
                raw_sms_id, bank_name, account_number, card_number, account_or_card,
                transaction_type, transaction_status, failure_reason,
                original_amount, original_currency, aed_amount, total_aed_amount,
                balance_after, balance_source,
                merchant_name, merchant_location, merchant_clean,
                transaction_reference, recipient_name,
                transaction_date, transaction_date_source
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s
            ) RETURNING id
        """

        # Calculate AED amount
        aed_amount = parsed.get('amount', 0)
        currency = parsed.get('currency', 'AED')

        # For non-AED, we'll need to handle conversion (later with balance confirmation)
        if currency != 'AED':
            # Store original amount, AED will be calculated from balance
            aed_amount = None

        result = execute_query(trans_query, (
            sms_id,
            parsed.get('bank_name'),
            parsed.get('account_number'),
            parsed.get('card_number'),
            account_or_card,
            parsed.get('transaction_type'),
            parsed.get('transaction_status', 'success'),
            parsed.get('failure_reason'),
            parsed.get('amount'),
            currency,
            aed_amount,
            aed_amount,  # total_aed_amount (will update with fees later)
            parsed.get('balance_after'),
            'sms' if parsed.get('balance_after') else None,
            parsed.get('merchant_name'),
            parsed.get('merchant_location'),
            _clean_merchant_name(parsed.get('merchant_name')),
            parsed.get('transaction_reference'),
            parsed.get('recipient_name'),
            trans_date,
            'sms_parsed' if parsed.get('transaction_date') else 'sms_received'
        ), fetch_one=True)

        transaction_id = result['id']
        logger.info(f"Transaction {transaction_id} created for SMS {sms_id}")

        # If balance is present and transaction successful, do reconciliation
        if parsed.get('balance_after') and parsed.get('transaction_status') == 'success':
            balance_service.check_balance_reconciliation(transaction_id)

        # Send to Telegram (unless it's a failed transaction - we might not want to spam)
        if parsed.get('transaction_status') in ['success', 'processing', 'completed']:
            telegram_service.send_transaction_message(transaction_id)
            execute_query(
                "UPDATE raw_sms SET should_show_telegram = TRUE, telegram_sent = TRUE WHERE id = %s",
                (sms_id,)
            )
        elif parsed.get('transaction_status') == 'failed':
            # Optionally send failed transactions too
            telegram_service.send_failed_transaction_message(transaction_id)
            execute_query(
                "UPDATE raw_sms SET should_show_telegram = TRUE, telegram_sent = TRUE WHERE id = %s",
                (sms_id,)
            )

        return True

    except Exception as e:
        logger.error(f"Error processing transaction SMS: {e}")
        return False


def _process_otp(sms_id: int, sms_data: dict, parsed: dict):
    """Process OTP SMS"""
    try:
        # Store in non_transaction_sms
        execute_query("""
            INSERT INTO non_transaction_sms (raw_sms_id, sms_type, extracted_data)
            VALUES (%s, 'otp', %s)
        """, (sms_id, json.dumps(parsed)))

        # Store in otp_messages
        otp_query = """
            INSERT INTO otp_messages (
                raw_sms_id, otp_code, purpose, amount, recipient, received_at
            ) VALUES (%s, %s, %s, %s, %s, %s)
        """
        execute_query(otp_query, (
            sms_id,
            parsed.get('otp_code'),
            parsed.get('otp_purpose'),
            parsed.get('amount'),
            parsed.get('recipient_name'),
            sms_data['received_at']
        ))

        # Don't send to Telegram
        execute_query(
            "UPDATE raw_sms SET should_show_telegram = FALSE WHERE id = %s",
            (sms_id,)
        )

        logger.info(f"OTP message stored for SMS {sms_id}")
        return True

    except Exception as e:
        logger.error(f"Error processing OTP SMS: {e}")
        return False


def _process_promotional(sms_id: int, sms_data: dict, parsed: dict):
    """Process promotional SMS"""
    try:
        # Store in non_transaction_sms
        execute_query("""
            INSERT INTO non_transaction_sms (raw_sms_id, sms_type, extracted_data)
            VALUES (%s, 'promotional', %s)
        """, (sms_id, json.dumps(parsed)))

        # Don't send to Telegram
        execute_query(
            "UPDATE raw_sms SET should_show_telegram = FALSE WHERE id = %s",
            (sms_id,)
        )

        logger.info(f"Promotional message stored for SMS {sms_id}")
        return True

    except Exception as e:
        logger.error(f"Error processing promotional SMS: {e}")
        return False


def _process_notification(sms_id: int, sms_data: dict, parsed: dict):
    """Process notification/unknown SMS"""
    try:
        # Store in non_transaction_sms
        execute_query("""
            INSERT INTO non_transaction_sms (raw_sms_id, sms_type, extracted_data)
            VALUES (%s, 'notification', %s)
        """, (sms_id, json.dumps(parsed)))

        # Don't send to Telegram by default
        execute_query(
            "UPDATE raw_sms SET should_show_telegram = FALSE WHERE id = %s",
            (sms_id,)
        )

        logger.info(f"Notification message stored for SMS {sms_id}")
        return True

    except Exception as e:
        logger.error(f"Error processing notification SMS: {e}")
        return False


def _clean_merchant_name(merchant: str) -> str:
    """Clean merchant name for matching"""
    if not merchant:
        return None

    # Remove common patterns
    cleaned = merchant.upper()
    cleaned = cleaned.replace('*', ' ')
    cleaned = cleaned.replace('  ', ' ')
    cleaned = ' '.join(cleaned.split())  # Normalize whitespace

    return cleaned[:200]  # Limit length


# Import json here to avoid circular imports
import json
