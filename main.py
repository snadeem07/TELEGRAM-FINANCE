"""Main Flask application for Telegram Finance Tracker"""
import logging
from flask import Flask, request, jsonify, send_from_directory
from config import Config
from database.db import init_db_pool, init_schema
from handlers import webhook, telegram_bot, web_app_api

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__, static_folder='webapp')
app.config.from_object(Config)

# Initialize database
try:
    Config.validate()
    init_db_pool()
    logger.info("Application initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize application: {e}")
    raise

# Routes
@app.route('/')
def index():
    """Health check endpoint"""
    return jsonify({
        'status': 'running',
        'app': 'Telegram Finance Tracker',
        'version': '1.0.0'
    })

@app.route('/webhook/sms', methods=['POST'])
def handle_sms_webhook():
    """Handle incoming SMS from iPhone Shortcuts"""
    return webhook.handle_sms(request)

@app.route('/telegram/webhook', methods=['POST'])
def handle_telegram_webhook():
    """Handle incoming Telegram updates"""
    return telegram_bot.handle_update(request)

# Web App API endpoints
@app.route('/api/webapp/init', methods=['GET'])
def webapp_init():
    """Initialize web app data"""
    return web_app_api.init_webapp(request)

@app.route('/api/webapp/spending', methods=['GET'])
def webapp_spending():
    """Get spending data"""
    return web_app_api.get_spending(request)

@app.route('/api/webapp/budgets', methods=['GET', 'POST', 'PUT', 'DELETE'])
def webapp_budgets():
    """Budget management"""
    if request.method == 'GET':
        return web_app_api.get_budgets(request)
    elif request.method == 'POST':
        return web_app_api.create_budget(request)
    elif request.method == 'PUT':
        return web_app_api.update_budget(request)
    elif request.method == 'DELETE':
        return web_app_api.delete_budget(request)

@app.route('/api/webapp/transactions', methods=['GET'])
def webapp_transactions():
    """Get transactions"""
    return web_app_api.get_transactions(request)

@app.route('/api/webapp/receipts', methods=['GET'])
def webapp_receipts():
    """Get receipts"""
    return web_app_api.get_receipts(request)

# Serve web app static files
@app.route('/webapp/<path:path>')
def serve_webapp(path):
    """Serve Telegram Web App files"""
    return send_from_directory('webapp', path)

# Admin endpoint to initialize schema
@app.route('/admin/init-schema', methods=['POST'])
def admin_init_schema():
    """Initialize database schema (protected endpoint)"""
    secret = request.headers.get('X-Admin-Secret')
    if secret != Config.WEBHOOK_SECRET:
        return jsonify({'error': 'Unauthorized'}), 401

    if init_schema():
        return jsonify({'status': 'success', 'message': 'Schema initialized'})
    else:
        return jsonify({'status': 'error', 'message': 'Failed to initialize schema'}), 500

# Error handlers
@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def server_error(e):
    logger.error(f"Server error: {e}")
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=Config.PORT, debug=Config.DEBUG)
