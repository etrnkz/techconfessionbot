-- Database Schema for Anonymous Confession System

-- Users table: Maps Telegram ID to anonymous ID
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    anonymous_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    is_banned BOOLEAN DEFAULT FALSE,
    is_admin BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Confessions table
CREATE TABLE confessions (
    id SERIAL PRIMARY KEY,
    confession_number INTEGER UNIQUE, -- Only set when approved
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    tags TEXT[], -- Array of tags like ['love', 'career']
    status VARCHAR(20) DEFAULT 'pending', -- pending, approved, declined
    channel_message_id BIGINT, -- Telegram message ID in channel
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    approved_at TIMESTAMP,
    approved_by INTEGER REFERENCES users(id)
);

-- Sequence for confession numbers
CREATE SEQUENCE confession_number_seq START 1;

-- Comments table: Infinite nested threading
CREATE TABLE comments (
    id SERIAL PRIMARY KEY,
    confession_id INTEGER REFERENCES confessions(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES comments(id) ON DELETE CASCADE, -- NULL for top-level
    text TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT FALSE
);

-- Notifications table
CREATE TABLE notifications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    type VARCHAR(50) NOT NULL, -- 'reply', 'mention', 'confession_comment'
    confession_id INTEGER REFERENCES confessions(id) ON DELETE CASCADE,
    comment_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
    triggered_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_read BOOLEAN DEFAULT FALSE,
    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Admin actions log
CREATE TABLE admin_actions (
    id SERIAL PRIMARY KEY,
    admin_id INTEGER REFERENCES users(id),
    action_type VARCHAR(50) NOT NULL, -- 'approve', 'decline', 'delete_confession', 'delete_comment', 'ban_user'
    target_type VARCHAR(50), -- 'confession', 'comment', 'user'
    target_id INTEGER,
    reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_confessions_user ON confessions(user_id);
CREATE INDEX idx_confessions_status ON confessions(status);
CREATE INDEX idx_confessions_number ON confessions(confession_number);
CREATE INDEX idx_comments_confession ON comments(confession_id);
CREATE INDEX idx_comments_parent ON comments(parent_id);
CREATE INDEX idx_comments_user ON comments(user_id);
CREATE INDEX idx_notifications_user ON notifications(user_id);
CREATE INDEX idx_notifications_unread ON notifications(user_id, is_read);
CREATE INDEX idx_users_telegram ON users(telegram_id);
CREATE INDEX idx_users_anonymous ON users(anonymous_id);

-- Function to get or create anonymous user
CREATE OR REPLACE FUNCTION get_or_create_user(tg_id BIGINT)
RETURNS TABLE(user_id INTEGER, anon_id UUID) AS $$
BEGIN
    RETURN QUERY
    INSERT INTO users (telegram_id)
    VALUES (tg_id)
    ON CONFLICT (telegram_id) DO UPDATE SET last_active = CURRENT_TIMESTAMP
    RETURNING id, anonymous_id;
END;
$$ LANGUAGE plpgsql;

-- Function to get comment tree (recursive)
CREATE OR REPLACE FUNCTION get_comment_tree(conf_id INTEGER)
RETURNS TABLE(
    id INTEGER,
    confession_id INTEGER,
    user_anonymous_id UUID,
    parent_id INTEGER,
    text TEXT,
    created_at TIMESTAMP,
    is_deleted BOOLEAN,
    depth INTEGER
) AS $$
BEGIN
    RETURN QUERY
    WITH RECURSIVE comment_tree AS (
        -- Base case: top-level comments
        SELECT 
            c.id,
            c.confession_id,
            u.anonymous_id,
            c.parent_id,
            c.text,
            c.created_at,
            c.is_deleted,
            0 as depth
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.confession_id = conf_id AND c.parent_id IS NULL
        
        UNION ALL
        
        -- Recursive case: child comments
        SELECT 
            c.id,
            c.confession_id,
            u.anonymous_id,
            c.parent_id,
            c.text,
            c.created_at,
            c.is_deleted,
            ct.depth + 1
        FROM comments c
        JOIN users u ON c.user_id = u.id
        JOIN comment_tree ct ON c.parent_id = ct.id
        WHERE c.confession_id = conf_id
    )
    SELECT * FROM comment_tree ORDER BY created_at ASC;
END;
$$ LANGUAGE plpgsql;
