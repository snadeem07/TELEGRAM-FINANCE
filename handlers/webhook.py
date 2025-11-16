"""Webhook handler for iPhone Shortcuts"""
import logging
import hashlib
from datetime import datetime, timedelta
from flask import jsonify
from database.db import execute_query
from services.gemini_service import parse_sms
from services import sms_parser
from config import Config

logger = logging.getLogger(__name__)


def handle_sms(request):
    """
    Handle incoming SMS from iPhone Shortcuts

    Expected payload:
    {
        "raw_sms": "SMS text content",
        "sender": "ADCB / sender name",
        "received_at": "ISO timestamp",
        "secret": "webhook secret"
    }
    """
    try:
        # Verify webhook secret
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Invalid request'}), 400

        secret = data.get('secret') or request.headers.get('X-Webhook-Secret')
        if secret != Config.WEBHOOK_SECRET:
            logger.warning("Unauthorized webhook attempt")
            return jsonify({'error': 'Unauthorized'}), 401

        raw_sms = data.get('raw_sms')
        sender = data.get('sender', 'Unknown')
        received_at_str = data.get('received_at')

        if not raw_sms:
            return jsonify({'error': 'Missing raw_sms field'}), 400

        # Parse received_at timestamp
        if received_at_str:
            try:
                received_at = datetime.fromisoformat(received_at_str.replace('Z', '+00:00'))
            except:
                received_at = datetime.now()
        else:
            received_at = datetime.now()

        logger.info(f"Received SMS from {sender}: {raw_sms[:50]}...")

        # Check for duplicates using hash
        sms_hash = hashlib.sha256(raw_sms.encode()).hexdigest()

        # Check if this SMS was received in last 10 minutes
        check_duplicate_query = """
            SELECT id FROM raw_sms
            WHERE sms_hash = %s
              AND webhook_received_at > NOW() - INTERVAL '%s minutes'
            LIMIT 1
        """
        existing = execute_query(
            check_duplicate_query,
            (sms_hash, Config.DUPLICATE_DETECTION_MINUTES),
            fetch_one=True
        )

        if existing:
            logger.info(f"Duplicate SMS detected (hash: {sms_hash[:8]}...)")
            return jsonify({
                'status': 'duplicate',
                'message': 'SMS already received',
                'sms_id': existing['id']
            }), 200

        # Store raw SMS
        insert_query = """
            INSERT INTO raw_sms (raw_text, sms_hash, sender_name, received_at)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """
        result = execute_query(
            insert_query,
            (raw_sms, sms_hash, sender, received_at),
            fetch_one=True
        )
        sms_id = result['id']

        logger.info(f"SMS stored with ID: {sms_id}")

        # Parse SMS asynchronously (don't block webhook response)
        # In production, this should be a background task
        try:
            sms_parser.process_sms(sms_id)
        except Exception as e:
            logger.error(f"Error processing SMS: {e}")
            # Don't fail the webhook - we have the SMS stored

        return jsonify({
            'status': 'success',
            'message': 'SMS received and processing',
            'sms_id': sms_id
        }), 200

    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return jsonify({'error': 'Internal server error'}), 500
