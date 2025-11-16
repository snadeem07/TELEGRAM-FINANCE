"""Web App API handlers for Telegram Web App"""
import logging
from flask import jsonify, request
from database.db import execute_query
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)


def init_webapp(req):
    """Initialize web app with basic data"""
    try:
        # Get current month
        current_month = datetime.now().replace(day=1)

        # Get total balance
        balances = execute_query("""
            SELECT DISTINCT ON (account_identifier)
                account_identifier, bank_name, balance_amount
            FROM balance_snapshots
            ORDER BY account_identifier, snapshot_date DESC
        """, fetch=True)

        total_balance = sum(float(b['balance_amount']) for b in balances) if balances else 0

        # Get current month spending
        month_spending = execute_query("""
            SELECT COALESCE(SUM(total_aed_amount), 0) as total
            FROM transactions
            WHERE transaction_type IN ('debit', 'transfer_out')
              AND transaction_status = 'success'
              AND transaction_date >= %s
        """, (current_month,), fetch_one=True)

        # Get budgets summary
        budgets = execute_query("""
            SELECT * FROM category_budgets
            WHERE budget_month = %s AND is_active = TRUE
        """, (current_month,), fetch=True)

        return jsonify({
            'total_balance': float(total_balance),
            'month_spending': float(month_spending['total']) if month_spending else 0,
            'budgets_count': len(budgets) if budgets else 0,
            'current_month': current_month.isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Error initializing webapp: {e}")
        return jsonify({'error': str(e)}), 500


def get_spending(req):
    """Get spending data"""
    try:
        # Get period parameter
        period = req.args.get('period', 'month')  # month, week, year
        category = req.args.get('category')

        # Calculate date range
        now = datetime.now()
        if period == 'week':
            start_date = now - timedelta(days=7)
        elif period == 'year':
            start_date = now.replace(month=1, day=1)
        else:  # month
            start_date = now.replace(day=1)

        # Base query
        query = """
            SELECT
                DATE(transaction_date) as date,
                COALESCE(SUM(total_aed_amount), 0) as amount
            FROM transactions
            WHERE transaction_type IN ('debit', 'transfer_out')
              AND transaction_status = 'success'
              AND transaction_date >= %s
        """
        params = [start_date]

        if category:
            query += " AND category = %s"
            params.append(category)

        query += " GROUP BY DATE(transaction_date) ORDER BY date DESC"

        daily_spending = execute_query(query, tuple(params), fetch=True)

        # Get category breakdown
        cat_query = """
            SELECT ri.item_category, COALESCE(SUM(ri.total_price), 0) as total
            FROM receipt_items ri
            JOIN receipts r ON r.id = ri.receipt_id
            WHERE r.receipt_date >= %s
              AND ri.item_category IS NOT NULL
            GROUP BY ri.item_category
            ORDER BY total DESC
        """

        category_breakdown = execute_query(cat_query, (start_date,), fetch=True)

        # Get top merchants
        merchant_query = """
            SELECT merchant_clean, COUNT(*) as count, COALESCE(SUM(total_aed_amount), 0) as total
            FROM transactions
            WHERE transaction_type IN ('debit', 'transfer_out')
              AND transaction_status = 'success'
              AND transaction_date >= %s
              AND merchant_clean IS NOT NULL
            GROUP BY merchant_clean
            ORDER BY total DESC
            LIMIT 10
        """

        top_merchants = execute_query(merchant_query, (start_date,), fetch=True)

        return jsonify({
            'period': period,
            'start_date': start_date.isoformat(),
            'daily_spending': [{'date': str(row['date']), 'amount': float(row['amount'])} for row in daily_spending] if daily_spending else [],
            'category_breakdown': [{'category': row['item_category'], 'amount': float(row['total'])} for row in category_breakdown] if category_breakdown else [],
            'top_merchants': [{'name': row['merchant_clean'], 'count': row['count'], 'amount': float(row['total'])} for row in top_merchants] if top_merchants else []
        }), 200

    except Exception as e:
        logger.error(f"Error getting spending: {e}")
        return jsonify({'error': str(e)}), 500


def get_budgets(req):
    """Get all budgets"""
    try:
        current_month = datetime.now().replace(day=1)

        budgets = execute_query("""
            SELECT * FROM category_budgets
            WHERE budget_month = %s AND is_active = TRUE
            ORDER BY category_name
        """, (current_month,), fetch=True)

        return jsonify({
            'budgets': [
                {
                    'id': b['id'],
                    'category': b['category_name'],
                    'budget': float(b['monthly_budget']),
                    'spent': float(b['current_month_spent']),
                    'percentage': (float(b['current_month_spent']) / float(b['monthly_budget']) * 100) if b['monthly_budget'] > 0 else 0,
                    'alert_threshold': float(b['alert_threshold'])
                }
                for b in budgets
            ] if budgets else []
        }), 200

    except Exception as e:
        logger.error(f"Error getting budgets: {e}")
        return jsonify({'error': str(e)}), 500


def create_budget(req):
    """Create new budget"""
    try:
        data = req.get_json()
        category = data.get('category')
        amount = data.get('amount')

        if not category or not amount:
            return jsonify({'error': 'Missing category or amount'}), 400

        current_month = datetime.now().replace(day=1)

        # Insert budget
        result = execute_query("""
            INSERT INTO category_budgets (category_name, monthly_budget, budget_month)
            VALUES (%s, %s, %s)
            ON CONFLICT (category_name, budget_month)
            DO UPDATE SET monthly_budget = EXCLUDED.monthly_budget
            RETURNING id
        """, (category, amount, current_month), fetch_one=True)

        return jsonify({'id': result['id'], 'message': 'Budget created'}), 200

    except Exception as e:
        logger.error(f"Error creating budget: {e}")
        return jsonify({'error': str(e)}), 500


def update_budget(req):
    """Update existing budget"""
    try:
        data = req.get_json()
        budget_id = data.get('id')
        amount = data.get('amount')

        if not budget_id or not amount:
            return jsonify({'error': 'Missing id or amount'}), 400

        execute_query("""
            UPDATE category_budgets
            SET monthly_budget = %s
            WHERE id = %s
        """, (amount, budget_id))

        return jsonify({'message': 'Budget updated'}), 200

    except Exception as e:
        logger.error(f"Error updating budget: {e}")
        return jsonify({'error': str(e)}), 500


def delete_budget(req):
    """Delete budget"""
    try:
        budget_id = req.args.get('id')

        if not budget_id:
            return jsonify({'error': 'Missing id'}), 400

        execute_query("""
            UPDATE category_budgets
            SET is_active = FALSE
            WHERE id = %s
        """, (budget_id,))

        return jsonify({'message': 'Budget deleted'}), 200

    except Exception as e:
        logger.error(f"Error deleting budget: {e}")
        return jsonify({'error': str(e)}), 500


def get_transactions(req):
    """Get recent transactions"""
    try:
        limit = int(req.args.get('limit', 50))
        offset = int(req.args.get('offset', 0))

        transactions = execute_query("""
            SELECT id, transaction_date, merchant_name, merchant_clean,
                   total_aed_amount, transaction_type, category, has_receipt
            FROM transactions
            WHERE transaction_status = 'success'
            ORDER BY transaction_date DESC
            LIMIT %s OFFSET %s
        """, (limit, offset), fetch=True)

        return jsonify({
            'transactions': [
                {
                    'id': t['id'],
                    'date': t['transaction_date'].isoformat(),
                    'merchant': t['merchant_clean'] or t['merchant_name'],
                    'amount': float(t['total_aed_amount']) if t['total_aed_amount'] else 0,
                    'type': t['transaction_type'],
                    'category': t['category'],
                    'has_receipt': t['has_receipt']
                }
                for t in transactions
            ] if transactions else []
        }), 200

    except Exception as e:
        logger.error(f"Error getting transactions: {e}")
        return jsonify({'error': str(e)}), 500


def get_receipts(req):
    """Get recent receipts"""
    try:
        limit = int(req.args.get('limit', 20))

        receipts = execute_query("""
            SELECT r.*, COUNT(ri.id) as item_count
            FROM receipts r
            LEFT JOIN receipt_items ri ON ri.receipt_id = r.id
            GROUP BY r.id
            ORDER BY r.receipt_date DESC
            LIMIT %s
        """, (limit,), fetch=True)

        return jsonify({
            'receipts': [
                {
                    'id': r['id'],
                    'date': str(r['receipt_date']),
                    'merchant': r['merchant_name'],
                    'total': float(r['total_amount']),
                    'item_count': r['item_count'],
                    'match_status': r['match_status']
                }
                for r in receipts
            ] if receipts else []
        }), 200

    except Exception as e:
        logger.error(f"Error getting receipts: {e}")
        return jsonify({'error': str(e)}), 500
