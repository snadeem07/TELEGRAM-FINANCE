"""Gemini AI service for SMS parsing and receipt processing"""
import logging
import json
import google.generativeai as genai
from config import Config
from typing import Dict, List, Optional
import base64

logger = logging.getLogger(__name__)

# Configure Gemini
genai.configure(api_key=Config.GEMINI_API_KEY)

# Use Gemini 1.5 Flash for speed and cost efficiency
model_text = genai.GenerativeModel('gemini-1.5-flash')
model_vision = genai.GenerativeModel('gemini-1.5-flash')


def parse_sms(sms_text: str, sender: str = None) -> Dict:
    """
    Parse SMS text to extract transaction information

    Args:
        sms_text: The SMS text content
        sender: SMS sender name/number

    Returns:
        Dict with parsed information
    """
    prompt = f"""Analyze this banking SMS and extract information in JSON format.

SMS Text: {sms_text}
Sender: {sender or 'Unknown'}

Extract and return ONLY valid JSON with this structure:
{{
  "sms_category": "transaction|otp|promotional|notification|unknown",
  "bank_name": "bank name if identifiable",
  "transaction_type": "debit|credit|transfer_out|transfer_in|cheque|fee|reversal|failed",
  "transaction_status": "success|failed|processing|completed",
  "failure_reason": "reason if failed",
  "amount": 0.00,
  "currency": "AED|USD|INR|etc",
  "merchant_name": "merchant/recipient name",
  "merchant_location": "location if mentioned",
  "account_number": "masked account number",
  "card_number": "masked card number",
  "balance_after": 0.00,
  "transaction_date": "YYYY-MM-DD HH:MM:SS if extractable",
  "recipient_name": "name if transfer",
  "transaction_reference": "reference/cheque number",
  "foreign_fee_mentioned": false,
  "otp_code": "code if OTP SMS",
  "otp_purpose": "purpose if OTP",
  "confidence": 0.0-1.0
}}

Rules:
1. If field cannot be extracted, use null (not empty string)
2. Amount should be numeric only, no currency symbols
3. sms_category must be one of: transaction, otp, promotional, notification, unknown
4. For failed transactions, extract failure_reason
5. Extract balance_after if mentioned (like "Avl.Bal AED 123.45" or "Available balance is AED 123.45")
6. Detect bank name from sender or SMS content
7. Clean merchant names (remove extra symbols, locations in name)
8. For OTP SMS, category should be "otp" and extract OTP code
9. For promotional SMS (like "Win 5000 Dirhams"), category should be "promotional"

Return ONLY the JSON, no explanation."""

    try:
        response = model_text.generate_content(prompt)
        result_text = response.text.strip()

        # Remove markdown code blocks if present
        if result_text.startswith('```json'):
            result_text = result_text[7:]
        if result_text.startswith('```'):
            result_text = result_text[3:]
        if result_text.endswith('```'):
            result_text = result_text[:-3]

        result = json.loads(result_text.strip())
        logger.info(f"SMS parsed successfully: category={result.get('sms_category')}")
        return result

    except Exception as e:
        logger.error(f"Failed to parse SMS: {e}")
        return {
            'sms_category': 'unknown',
            'error': str(e),
            'confidence': 0.0
        }


def process_receipt_image(image_data: bytes) -> Dict:
    """
    Process receipt image to extract all information

    Args:
        image_data: Image bytes

    Returns:
        Dict with extracted receipt data
    """
    prompt = """Analyze this receipt image and extract ALL information in JSON format.

REQUIRED OUTPUT FORMAT (return ONLY valid JSON, no explanation):
{
  "merchant_name": "exact name from receipt",
  "receipt_date": "YYYY-MM-DD",
  "receipt_time": "HH:MM:SS",
  "receipt_number": "invoice/receipt number",
  "currency": "AED/USD/etc",
  "subtotal": 0.00,
  "tax_vat": 0.00,
  "total": 0.00,
  "payment_method": "card/cash/unknown",
  "items": [
    {
      "line_number": 1,
      "item_name": "full product name as on receipt",
      "item_name_cleaned": "simplified name",
      "brand": "brand name if identifiable or null",
      "quantity": 0.00,
      "unit": "kg/litre/pcs/etc or null",
      "unit_price": 0.00,
      "total_price": 0.00
    }
  ],
  "ocr_confidence": 0.0-1.0
}

CRITICAL RULES:
1. Extract EVERY item, even if 100+ items
2. item_name: Exact text from receipt
3. item_name_cleaned: Simplified (e.g., "Al Marai Fresh Milk Full Fat 1L" → "Fresh Milk")
4. If brand is in item name, extract it to brand field
5. quantity: Extract numeric value only
6. unit: kg, g, litre, ml, pcs, etc. (null if not specified)
7. Be precise with amounts and prices
8. If any field is unclear, use null
9. total should match sum of all item totals (approximately)
10. Return valid JSON only, no markdown, no explanation"""

    try:
        # Prepare image for Gemini
        response = model_vision.generate_content([prompt, {'mime_type': 'image/jpeg', 'data': image_data}])
        result_text = response.text.strip()

        # Remove markdown if present
        if result_text.startswith('```json'):
            result_text = result_text[7:]
        if result_text.startswith('```'):
            result_text = result_text[3:]
        if result_text.endswith('```'):
            result_text = result_text[:-3]

        result = json.loads(result_text.strip())
        logger.info(f"Receipt processed: merchant={result.get('merchant_name')}, items={len(result.get('items', []))}")
        return result

    except Exception as e:
        logger.error(f"Failed to process receipt image: {e}")
        return {
            'error': str(e),
            'ocr_confidence': 0.0
        }


def suggest_item_categories(item_name: str, item_description: str = None) -> Dict:
    """
    Suggest categories for an item

    Args:
        item_name: The item name
        item_description: Additional description

    Returns:
        Dict with suggested categories
    """
    prompt = f"""Suggest categories for this grocery/retail item.

Item: {item_name}
Description: {item_description or 'N/A'}

Available categories:
- Dairy (milk, cheese, yogurt, butter, etc.)
- Vegetables (all vegetables)
- Fruits (all fruits)
- Bakery (bread, cake, pastries)
- Grocery (rice, flour, sugar, salt, oil, spices)
- Meat (chicken, beef, lamb, fish, seafood)
- Beverages (juice, soda, water, tea, coffee)
- Snacks (chips, chocolate, cookies, candy)
- Frozen Foods (frozen vegetables, ice cream, frozen meals)
- Personal Care (soap, shampoo, toothpaste, cosmetics)
- Household (cleaning supplies, tissues, detergent)
- Health (vitamins, medicine, supplements)
- Other (if none fit)

Return ONLY valid JSON:
{{
  "suggested_categories": ["category1", "category2", "category3"],
  "confidence_scores": [0.95, 0.85, 0.70],
  "reasoning": "brief explanation"
}}

Suggest 3-5 most relevant categories, ordered by confidence."""

    try:
        response = model_text.generate_content(prompt)
        result_text = response.text.strip()

        # Remove markdown
        if result_text.startswith('```json'):
            result_text = result_text[7:]
        if result_text.startswith('```'):
            result_text = result_text[3:]
        if result_text.endswith('```'):
            result_text = result_text[:-3]

        result = json.loads(result_text.strip())
        return result

    except Exception as e:
        logger.error(f"Failed to suggest categories: {e}")
        return {
            'suggested_categories': ['Other'],
            'confidence_scores': [0.5],
            'reasoning': f'Error: {str(e)}'
        }
