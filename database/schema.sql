-- Telegram Finance Tracker Database Schema

-- Table 1: raw_sms - Store all incoming SMS
CREATE TABLE IF NOT EXISTS raw_sms (
    id SERIAL PRIMARY KEY,
    raw_text TEXT NOT NULL,
    sms_hash VARCHAR(64) UNIQUE,
    sender_name VARCHAR(100),
    received_at TIMESTAMP WITH TIME ZONE,
    webhook_received_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    sms_category VARCHAR(50),
    should_show_telegram BOOLEAN DEFAULT TRUE,
    telegram_sent BOOLEAN DEFAULT FALSE,
    telegram_message_id BIGINT,
    parsing_status VARCHAR(20) DEFAULT 'pending',
    parsed_at TIMESTAMP WITH TIME ZONE,
    gemini_response JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_raw_sms_hash ON raw_sms(sms_hash);
CREATE INDEX idx_raw_sms_category ON raw_sms(sms_category);
CREATE INDEX idx_raw_sms_received_at ON raw_sms(received_at DESC);

-- Table 2: transactions - Parsed financial transactions
CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    raw_sms_id INTEGER REFERENCES raw_sms(id),

    -- Identification
    bank_name VARCHAR(100),
    account_number VARCHAR(20),
    card_number VARCHAR(20),
    account_or_card VARCHAR(10),

    -- Transaction Core
    transaction_type VARCHAR(30),
    transaction_status VARCHAR(20),
    failure_reason TEXT,

    -- Money
    original_amount NUMERIC(12, 2),
    original_currency VARCHAR(3),
    aed_amount NUMERIC(12, 2),
    foreign_fee NUMERIC(10, 2),
    total_aed_amount NUMERIC(12, 2),

    -- Balance Tracking
    balance_after NUMERIC(12, 2),
    balance_source VARCHAR(20),
    balance_verified BOOLEAN DEFAULT FALSE,

    -- Merchant & Details
    merchant_name VARCHAR(200),
    merchant_location VARCHAR(100),
    merchant_clean VARCHAR(200),
    transaction_reference VARCHAR(100),
    recipient_name VARCHAR(200),

    -- Timing
    transaction_date TIMESTAMP WITH TIME ZONE,
    transaction_date_source VARCHAR(20),

    -- Categorization
    category VARCHAR(50),
    notes TEXT,

    -- Linking
    related_transaction_id INTEGER REFERENCES transactions(id),
    relationship_type VARCHAR(30),

    -- Receipt
    has_receipt BOOLEAN DEFAULT FALSE,
    receipt_id INTEGER,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_transactions_bank ON transactions(bank_name);
CREATE INDEX idx_transactions_date ON transactions(transaction_date DESC);
CREATE INDEX idx_transactions_merchant ON transactions(merchant_clean);
CREATE INDEX idx_transactions_amount ON transactions(total_aed_amount);
CREATE INDEX idx_transactions_status ON transactions(transaction_status);

-- Table 3: receipts - Receipt data
CREATE TABLE IF NOT EXISTS receipts (
    id SERIAL PRIMARY KEY,
    transaction_id INTEGER REFERENCES transactions(id),
    telegram_message_id BIGINT,

    -- Receipt Data
    merchant_name VARCHAR(200),
    merchant_from_receipt VARCHAR(200),
    receipt_date DATE,
    receipt_time TIME,
    receipt_number VARCHAR(100),
    total_amount NUMERIC(12, 2),
    currency VARCHAR(3) DEFAULT 'AED',
    tax_amount NUMERIC(10, 2),
    subtotal NUMERIC(12, 2),
    payment_method VARCHAR(20),

    -- Matching
    match_status VARCHAR(30),
    matched_at TIMESTAMP WITH TIME ZONE,
    match_confidence NUMERIC(3, 2),

    -- Parsing
    gemini_vision_response JSONB,
    ocr_confidence NUMERIC(3, 2),
    is_verified BOOLEAN DEFAULT FALSE,

    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_receipts_transaction ON receipts(transaction_id);
CREATE INDEX idx_receipts_date ON receipts(receipt_date DESC);
CREATE INDEX idx_receipts_amount ON receipts(total_amount);
CREATE INDEX idx_receipts_match_status ON receipts(match_status);

-- Table 4: receipt_items - Individual items from receipts
CREATE TABLE IF NOT EXISTS receipt_items (
    id SERIAL PRIMARY KEY,
    receipt_id INTEGER REFERENCES receipts(id) NOT NULL,
    transaction_id INTEGER REFERENCES transactions(id),

    -- Item Info
    item_name VARCHAR(300),
    item_name_cleaned VARCHAR(300),
    item_description TEXT,
    quantity NUMERIC(10, 3),
    unit VARCHAR(20),
    unit_price NUMERIC(10, 2),
    total_price NUMERIC(10, 2),

    -- Single Category
    item_category VARCHAR(100),

    -- Product Details
    brand_name VARCHAR(100),
    product_size VARCHAR(50),

    -- Categorization
    category_source VARCHAR(50),
    category_confidence NUMERIC(3, 2),

    line_number INTEGER,
    barcode VARCHAR(50),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_receipt_items_receipt ON receipt_items(receipt_id);
CREATE INDEX idx_receipt_items_category ON receipt_items(item_category);
CREATE INDEX idx_receipt_items_name ON receipt_items(item_name_cleaned);

-- Table 5: user_item_categories - Learning system for item categorization
CREATE TABLE IF NOT EXISTS user_item_categories (
    id SERIAL PRIMARY KEY,
    item_name_pattern VARCHAR(300),
    item_keywords TEXT[],
    user_selected_category VARCHAR(100),

    -- Learning
    times_seen INTEGER DEFAULT 1,
    last_used DATE,
    first_categorized DATE,

    -- Context
    typical_brand VARCHAR(100),
    typical_stores TEXT[],

    -- Matching
    match_type VARCHAR(30),
    is_active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 0,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_user_item_categories_pattern ON user_item_categories(item_name_pattern);
CREATE INDEX idx_user_item_categories_category ON user_item_categories(user_selected_category);

-- Table 6: item_price_tracking - Track item prices across merchants
CREATE TABLE IF NOT EXISTS item_price_tracking (
    id SERIAL PRIMARY KEY,
    item_name_cleaned VARCHAR(300),
    brand_name VARCHAR(100),
    quantity_size VARCHAR(50),

    merchant_name VARCHAR(200),
    price NUMERIC(10, 2),
    purchase_date DATE,
    receipt_id INTEGER REFERENCES receipts(id),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_item_price_tracking_item ON item_price_tracking(item_name_cleaned);
CREATE INDEX idx_item_price_tracking_merchant ON item_price_tracking(merchant_name);
CREATE INDEX idx_item_price_tracking_date ON item_price_tracking(purchase_date DESC);

-- Table 7: category_budgets - Monthly budgets per category
CREATE TABLE IF NOT EXISTS category_budgets (
    id SERIAL PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL,
    monthly_budget NUMERIC(10, 2),
    current_month_spent NUMERIC(10, 2) DEFAULT 0,
    budget_month DATE,
    alert_threshold NUMERIC(3, 2) DEFAULT 0.80,
    is_active BOOLEAN DEFAULT TRUE,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_category_budgets_month ON category_budgets(budget_month DESC);
CREATE UNIQUE INDEX idx_category_budgets_unique ON category_budgets(category_name, budget_month);

-- Table 8: balance_snapshots - Balance tracking for reconciliation
CREATE TABLE IF NOT EXISTS balance_snapshots (
    id SERIAL PRIMARY KEY,
    account_identifier VARCHAR(50) NOT NULL,
    bank_name VARCHAR(100),
    account_or_card VARCHAR(20),

    balance_amount NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'AED',

    snapshot_date TIMESTAMP WITH TIME ZONE NOT NULL,
    source VARCHAR(30),
    transaction_id INTEGER REFERENCES transactions(id),

    is_verified BOOLEAN DEFAULT FALSE,
    verified_at TIMESTAMP WITH TIME ZONE,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_balance_snapshots_account ON balance_snapshots(account_identifier, snapshot_date DESC);

-- Table 9: balance_mismatches - Alert tracking for missing transactions
CREATE TABLE IF NOT EXISTS balance_mismatches (
    id SERIAL PRIMARY KEY,
    account_identifier VARCHAR(50) NOT NULL,
    bank_name VARCHAR(100),

    transaction_id INTEGER REFERENCES transactions(id),
    previous_balance NUMERIC(12, 2),
    expected_balance NUMERIC(12, 2),
    actual_balance NUMERIC(12, 2),
    difference_amount NUMERIC(12, 2),

    previous_transaction_id INTEGER REFERENCES transactions(id),
    time_gap_hours NUMERIC(6, 2),

    alert_sent BOOLEAN DEFAULT FALSE,
    alert_sent_at TIMESTAMP WITH TIME ZONE,
    telegram_alert_msg_id BIGINT,

    is_resolved BOOLEAN DEFAULT FALSE,
    resolved_at TIMESTAMP WITH TIME ZONE,
    resolution_type VARCHAR(50),
    resolution_notes TEXT,
    missing_transaction_id INTEGER REFERENCES transactions(id),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_balance_mismatches_account ON balance_mismatches(account_identifier);
CREATE INDEX idx_balance_mismatches_resolved ON balance_mismatches(is_resolved);

-- Table 10: non_transaction_sms - OTPs, Promos, Notifications
CREATE TABLE IF NOT EXISTS non_transaction_sms (
    id SERIAL PRIMARY KEY,
    raw_sms_id INTEGER REFERENCES raw_sms(id),
    sms_type VARCHAR(50),
    extracted_data JSONB,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_non_transaction_sms_type ON non_transaction_sms(sms_type);

-- Table 11: otp_messages - OTP tracking
CREATE TABLE IF NOT EXISTS otp_messages (
    id SERIAL PRIMARY KEY,
    raw_sms_id INTEGER REFERENCES raw_sms(id),
    otp_code VARCHAR(20),
    purpose VARCHAR(100),
    amount NUMERIC(12, 2),
    recipient VARCHAR(200),
    expires_at TIMESTAMP WITH TIME ZONE,
    received_at TIMESTAMP WITH TIME ZONE,
    is_used BOOLEAN DEFAULT FALSE,
    marked_used_at TIMESTAMP WITH TIME ZONE,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_otp_messages_received ON otp_messages(received_at DESC);

-- Table 12: merchant_mapping - Clean merchant names
CREATE TABLE IF NOT EXISTS merchant_mapping (
    id SERIAL PRIMARY KEY,
    raw_merchant_name VARCHAR(200) UNIQUE,
    clean_merchant_name VARCHAR(200),
    suggested_category VARCHAR(50),
    merchant_type VARCHAR(50),
    is_verified BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_merchant_mapping_raw ON merchant_mapping(raw_merchant_name);

-- Table 13: foreign_transaction_fees - Track foreign transaction fees
CREATE TABLE IF NOT EXISTS foreign_transaction_fees (
    id SERIAL PRIMARY KEY,
    transaction_id INTEGER REFERENCES transactions(id),
    original_currency VARCHAR(3),
    original_amount NUMERIC(12, 2),
    exchange_rate_used NUMERIC(10, 4),
    aed_base_amount NUMERIC(12, 2),
    fee_percentage NUMERIC(5, 2),
    fee_amount NUMERIC(10, 2),
    total_aed_charged NUMERIC(12, 2),
    is_estimated BOOLEAN DEFAULT TRUE,
    confirmed_by_user BOOLEAN DEFAULT FALSE,
    confirmed_by_balance BOOLEAN DEFAULT FALSE,
    confirmation_method VARCHAR(30),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_foreign_fees_transaction ON foreign_transaction_fees(transaction_id);

-- Table 14: bank_fee_settings - Bank-specific fee configuration
CREATE TABLE IF NOT EXISTS bank_fee_settings (
    id SERIAL PRIMARY KEY,
    bank_name VARCHAR(100),
    card_type VARCHAR(50),
    fee_type VARCHAR(50),
    fee_percentage NUMERIC(5, 2),
    fee_fixed_amount NUMERIC(10, 2),
    currency VARCHAR(3),
    is_active BOOLEAN DEFAULT TRUE,
    effective_from DATE,
    notes TEXT,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_bank_fee_settings_bank ON bank_fee_settings(bank_name, card_type);
