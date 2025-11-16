"""Item categorization service with user interaction"""
import logging
import json
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from database.db import execute_query
from services.gemini_service import suggest_item_categories
from config import Config

logger = logging.getLogger(__name__)
bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)


async def start_item_categorization(receipt_id: int, chat_id: int):
    """
    Start the item categorization process for a receipt

    Args:
        receipt_id: Receipt ID
        chat_id: Telegram chat ID
    """
    try:
        # Get all items from receipt
        items = execute_query("""
            SELECT * FROM receipt_items WHERE receipt_id = %s ORDER BY line_number
        """, (receipt_id,), fetch=True)

        if not items:
            await bot.send_message(chat_id, "No items found in receipt.")
            return

        # Check each item against user's previous categorizations
        auto_categorized = []
        needs_user_input = []

        for item in items:
            # Try to find matching category from user's history
            match = find_user_category_match(item['item_name_cleaned'] or item['item_name'])

            if match and match.get('confidence', 0) >= Config.AUTO_CATEGORY_CONFIDENCE:
                # Auto-categorize
                execute_query("""
                    UPDATE receipt_items
                    SET item_category = %s,
                        category_source = 'auto_applied',
                        category_confidence = %s
                    WHERE id = %s
                """, (match['category'], match['confidence'], item['id']))

                auto_categorized.append({
                    'item_id': item['id'],
                    'name': item['item_name_cleaned'] or item['item_name'],
                    'category': match['category'],
                    'price': item['total_price']
                })
            else:
                # Needs user input
                needs_user_input.append(item)

        # Show results to user
        if auto_categorized and not needs_user_input:
            # All auto-categorized
            await show_all_auto_categorized(receipt_id, auto_categorized, chat_id)
        elif auto_categorized and needs_user_input:
            # Mixed
            await show_batch_review(receipt_id, auto_categorized, needs_user_input, chat_id)
        else:
            # All need user input
            await show_categorization_needed(receipt_id, needs_user_input, chat_id)

    except Exception as e:
        logger.error(f"Error starting item categorization: {e}")
        await bot.send_message(chat_id, "❌ Error starting categorization.")


async def show_batch_review(receipt_id, auto_categorized, needs_input, chat_id):
    """Show batch review interface"""
    try:
        message = f"""📦 <b>Receipt Items Processed</b>

✅ <b>{len(auto_categorized)} items auto-categorized</b>
❓ <b>{len(needs_input)} new items need your input</b>

━━━━━━━━━━━━━━━━
<b>AUTO-CATEGORIZED:</b>

"""

        # Show auto-categorized items
        for item in auto_categorized[:10]:  # Show first 10
            message += f"✓ {item['name']} → {item['category']}\n"

        if len(auto_categorized) > 10:
            message += f"... and {len(auto_categorized) - 10} more\n"

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✓ Looks good", callback_data=json.dumps({
                    'action': 'confirm_auto_categories',
                    'receipt_id': receipt_id
                })),
                InlineKeyboardButton("📝 Review all", callback_data=json.dumps({
                    'action': 'review_categories',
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
        logger.error(f"Error showing batch review: {e}")


async def show_all_auto_categorized(receipt_id, auto_categorized, chat_id):
    """All items auto-categorized - just confirm"""
    try:
        message = f"""✅ <b>All {len(auto_categorized)} items auto-categorized!</b>

"""

        # Group by category
        by_category = {}
        for item in auto_categorized:
            cat = item['category']
            if cat not in by_category:
                by_category[cat] = {'items': [], 'total': 0}
            by_category[cat]['items'].append(item['name'])
            by_category[cat]['total'] += item['price'] or 0

        for cat, data in by_category.items():
            message += f"\n<b>{cat}</b> ({len(data['items'])} items, AED {data['total']:.2f})\n"
            for item_name in data['items'][:5]:
                message += f"  • {item_name}\n"
            if len(data['items']) > 5:
                message += f"  ... and {len(data['items']) - 5} more\n"

        # Finalize
        await finalize_categorization(receipt_id)

        await bot.send_message(
            chat_id=chat_id,
            text=message + "\n\n✓ Categorization complete!",
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error showing auto-categorized: {e}")


async def show_categorization_needed(receipt_id, items, chat_id):
    """Show categorization interface for items that need user input"""
    try:
        # Start with first item
        await categorize_next_item(receipt_id, 0, chat_id)

    except Exception as e:
        logger.error(f"Error showing categorization needed: {e}")


async def categorize_next_item(receipt_id, item_index, chat_id):
    """Show categorization options for next item"""
    try:
        # Get uncategorized items
        items = execute_query("""
            SELECT * FROM receipt_items
            WHERE receipt_id = %s AND item_category IS NULL
            ORDER BY line_number
        """, (receipt_id,), fetch=True)

        if not items or item_index >= len(items):
            # All done!
            await finalize_categorization(receipt_id)
            await bot.send_message(chat_id, "✅ All items categorized!")
            return

        item = items[item_index]

        # Get Gemini suggestions
        suggestions = suggest_item_categories(
            item['item_name_cleaned'] or item['item_name'],
            item['item_description']
        )

        suggested_cats = suggestions.get('suggested_categories', [])[:5]

        message = f"""<b>Item {item_index + 1}/{len(items)}</b>

📦 <b>{item['item_name_cleaned'] or item['item_name']}</b>
💰 AED {item['total_price']:.2f}

Select category:
"""

        # Create keyboard with suggestions
        keyboard_buttons = []
        for cat in suggested_cats:
            keyboard_buttons.append([
                InlineKeyboardButton(cat, callback_data=json.dumps({
                    'action': 'select_category',
                    'receipt_id': receipt_id,
                    'item_id': item['id'],
                    'category': cat,
                    'next_index': item_index + 1
                }))
            ])

        keyboard = InlineKeyboardMarkup(keyboard_buttons)

        await bot.send_message(
            chat_id=chat_id,
            text=message,
            parse_mode='HTML',
            reply_markup=keyboard
        )

    except Exception as e:
        logger.error(f"Error categorizing next item: {e}")


async def handle_category_selection(query, data):
    """Handle user selecting a category"""
    try:
        item_id = data.get('item_id')
        category = data.get('category')
        receipt_id = data.get('receipt_id')
        next_index = data.get('next_index', 0)

        # Get item
        item = execute_query("""
            SELECT * FROM receipt_items WHERE id = %s
        """, (item_id,), fetch_one=True)

        # Update item category
        execute_query("""
            UPDATE receipt_items
            SET item_category = %s,
                category_source = 'user_selected',
                category_confidence = 1.0
            WHERE id = %s
        """, (category, item_id))

        # Save to user's category learning
        save_user_category_preference(
            item['item_name_cleaned'] or item['item_name'],
            category,
            item.get('brand_name')
        )

        # Update budget
        update_category_budget(category, item['total_price'], item.get('receipt_id'))

        # Track price
        track_item_price(item)

        await query.edit_message_text(f"✓ {item['item_name_cleaned']} → {category}")

        # Next item
        await categorize_next_item(receipt_id, next_index, query.message.chat_id)

    except Exception as e:
        logger.error(f"Error handling category selection: {e}")
        await query.edit_message_text("❌ Error saving category.")


async def confirm_auto_categories(query, data):
    """User confirmed auto-categorized items"""
    try:
        receipt_id = data.get('receipt_id')

        # Get items that still need categorization
        uncategorized = execute_query("""
            SELECT * FROM receipt_items
            WHERE receipt_id = %s AND item_category IS NULL
            ORDER BY line_number
        """, (receipt_id,), fetch=True)

        await query.edit_message_text("✓ Auto-categorized items confirmed!")

        if uncategorized:
            await categorize_next_item(receipt_id, 0, query.message.chat_id)
        else:
            await finalize_categorization(receipt_id)
            await bot.send_message(query.message.chat_id, "✅ All items categorized!")

    except Exception as e:
        logger.error(f"Error confirming auto categories: {e}")


async def review_categories(query, data):
    """User wants to review all categories"""
    # For now, just start from beginning
    await query.edit_message_text("📝 Let's review all items...")
    await categorize_next_item(data.get('receipt_id'), 0, query.message.chat_id)


def find_user_category_match(item_name: str):
    """Find matching category from user's history"""
    try:
        # Exact match
        match = execute_query("""
            SELECT user_selected_category as category, 1.0 as confidence
            FROM user_item_categories
            WHERE LOWER(item_name_pattern) = LOWER(%s) AND is_active = TRUE
            ORDER BY times_seen DESC
            LIMIT 1
        """, (item_name,), fetch_one=True)

        if match:
            return match

        # Contains match
        match = execute_query("""
            SELECT user_selected_category as category, 0.85 as confidence
            FROM user_item_categories
            WHERE LOWER(%s) LIKE '%' || LOWER(item_name_pattern) || '%' AND is_active = TRUE
            ORDER BY times_seen DESC
            LIMIT 1
        """, (item_name,), fetch_one=True)

        return match

    except Exception as e:
        logger.error(f"Error finding user category match: {e}")
        return None


def save_user_category_preference(item_name: str, category: str, brand: str = None):
    """Save user's category selection for learning"""
    try:
        # Check if exists
        existing = execute_query("""
            SELECT id, times_seen FROM user_item_categories
            WHERE LOWER(item_name_pattern) = LOWER(%s)
        """, (item_name,), fetch_one=True)

        if existing:
            # Update
            execute_query("""
                UPDATE user_item_categories
                SET user_selected_category = %s,
                    times_seen = times_seen + 1,
                    last_used = CURRENT_DATE,
                    typical_brand = %s
                WHERE id = %s
            """, (category, brand, existing['id']))
        else:
            # Insert
            execute_query("""
                INSERT INTO user_item_categories (
                    item_name_pattern, user_selected_category, typical_brand,
                    first_categorized, last_used, match_type
                ) VALUES (%s, %s, %s, CURRENT_DATE, CURRENT_DATE, 'exact')
            """, (item_name, category, brand))

    except Exception as e:
        logger.error(f"Error saving user category preference: {e}")


def update_category_budget(category: str, amount: float, receipt_id: int):
    """Update category budget spending"""
    try:
        from datetime import datetime
        current_month = datetime.now().replace(day=1)

        execute_query("""
            UPDATE category_budgets
            SET current_month_spent = current_month_spent + %s
            WHERE category_name = %s AND budget_month = %s
        """, (amount, category, current_month))

    except Exception as e:
        logger.error(f"Error updating category budget: {e}")


def track_item_price(item: dict):
    """Track item price for comparison"""
    try:
        # Get receipt to find merchant
        receipt = execute_query("""
            SELECT merchant_name, receipt_date FROM receipts WHERE id = %s
        """, (item['receipt_id'],), fetch_one=True)

        if receipt:
            execute_query("""
                INSERT INTO item_price_tracking (
                    item_name_cleaned, brand_name, quantity_size,
                    merchant_name, price, purchase_date, receipt_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                item['item_name_cleaned'],
                item['brand_name'],
                item['product_size'],
                receipt['merchant_name'],
                item['total_price'],
                receipt['receipt_date'],
                item['receipt_id']
            ))

    except Exception as e:
        logger.error(f"Error tracking item price: {e}")


async def finalize_categorization(receipt_id: int):
    """Finalize categorization and update related records"""
    try:
        # Mark receipt as verified
        execute_query("""
            UPDATE receipts SET is_verified = TRUE WHERE id = %s
        """, (receipt_id,))

        logger.info(f"Receipt {receipt_id} categorization finalized")

    except Exception as e:
        logger.error(f"Error finalizing categorization: {e}")
