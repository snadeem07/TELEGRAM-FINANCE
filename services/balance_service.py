"""Balance reconciliation service"""
import logging
from database.db import execute_query
from datetime import datetime
from config import Config

logger = logging.getLogger(__name__)


def check_balance_reconciliation(transaction_id: int):
    """
    Check if transaction balance matches expected balance

    Args:
        transaction_id: ID of the transaction to check
    """
    try:
        # Get transaction details
        trans = execute_query("""
            SELECT * FROM transactions WHERE id = %s
        """, (transaction_id,), fetch_one=True)

        if not trans or not trans.get('balance_after'):
            return True  # Can't check without balance

        # Get account identifier
        account_id = _get_account_identifier(trans)

        # Get last known balance for this account (before this transaction)
        last_snapshot = execute_query("""
            SELECT * FROM balance_snapshots
            WHERE account_identifier = %s
              AND snapshot_date < %s
            ORDER BY snapshot_date DESC
            LIMIT 1
        """, (account_id, trans['transaction_date']), fetch_one=True)

        if not last_snapshot:
            # This is first transaction for this account - set as initial balance
            _create_balance_snapshot(
                account_id,
                trans['bank_name'],
                trans['account_or_card'],
                trans['balance_after'],
                trans['transaction_date'],
                transaction_id,
                'transaction_sms'
            )
            logger.info(f"Initial balance set for {account_id}: {trans['balance_after']} AED")
            return True

        # Calculate expected balance
        last_balance = float(last_snapshot['balance_amount'])
        current_amount = float(trans['total_aed_amount'] or trans['aed_amount'] or 0)

        if trans['transaction_type'] in ['credit', 'transfer_in']:
            expected_balance = last_balance + current_amount
        elif trans['transaction_type'] in ['debit', 'transfer_out', 'cheque', 'fee']:
            expected_balance = last_balance - current_amount
        else:
            expected_balance = last_balance  # Unknown type

        actual_balance = float(trans['balance_after'])
        difference = abs(expected_balance - actual_balance)

        # Check if within tolerance
        if difference <= Config.BALANCE_TOLERANCE:
            # Balance matches!
            execute_query("""
                UPDATE transactions SET balance_verified = TRUE WHERE id = %s
            """, (transaction_id,))

            _create_balance_snapshot(
                account_id,
                trans['bank_name'],
                trans['account_or_card'],
                actual_balance,
                trans['transaction_date'],
                transaction_id,
                'transaction_sms'
            )

            logger.info(f"Balance verified for transaction {transaction_id}")
            return True
        else:
            # Balance mismatch - possible missing transaction!
            logger.warning(f"Balance mismatch detected for transaction {transaction_id}: expected={expected_balance}, actual={actual_balance}, diff={difference}")

            # Calculate time gap from last transaction
            time_gap = None
            if last_snapshot.get('snapshot_date'):
                time_diff = trans['transaction_date'] - last_snapshot['snapshot_date']
                time_gap = time_diff.total_seconds() / 3600  # hours

            # Create mismatch alert
            mismatch_id = _create_mismatch_alert(
                account_id,
                trans['bank_name'],
                transaction_id,
                last_balance,
                expected_balance,
                actual_balance,
                difference,
                last_snapshot.get('transaction_id'),
                time_gap
            )

            # Still create snapshot with actual balance
            _create_balance_snapshot(
                account_id,
                trans['bank_name'],
                trans['account_or_card'],
                actual_balance,
                trans['transaction_date'],
                transaction_id,
                'transaction_sms'
            )

            # Send alert to Telegram
            from services import telegram_service
            telegram_service.send_balance_mismatch_alert(mismatch_id)

            return False

    except Exception as e:
        logger.error(f"Error checking balance reconciliation: {e}")
        return False


def _get_account_identifier(trans: dict) -> str:
    """Generate account identifier for balance tracking"""
    bank = trans.get('bank_name', 'UNKNOWN')
    if trans.get('account_number'):
        return f"{bank}_{trans['account_number']}"
    elif trans.get('card_number'):
        return f"{bank}_CARD_{trans['card_number']}"
    else:
        return f"{bank}_UNKNOWN"


def _create_balance_snapshot(account_id, bank_name, account_or_card, balance, date, transaction_id, source):
    """Create a balance snapshot"""
    try:
        execute_query("""
            INSERT INTO balance_snapshots (
                account_identifier, bank_name, account_or_card,
                balance_amount, snapshot_date, transaction_id, source, is_verified
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
        """, (account_id, bank_name, account_or_card, balance, date, transaction_id, source))
        return True
    except Exception as e:
        logger.error(f"Error creating balance snapshot: {e}")
        return False


def _create_mismatch_alert(account_id, bank_name, transaction_id, prev_balance, expected, actual, diff, prev_trans_id, time_gap):
    """Create balance mismatch alert"""
    try:
        result = execute_query("""
            INSERT INTO balance_mismatches (
                account_identifier, bank_name, transaction_id,
                previous_balance, expected_balance, actual_balance, difference_amount,
                previous_transaction_id, time_gap_hours
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            account_id, bank_name, transaction_id,
            prev_balance, expected, actual, diff,
            prev_trans_id, time_gap
        ), fetch_one=True)

        return result['id']
    except Exception as e:
        logger.error(f"Error creating mismatch alert: {e}")
        return None
