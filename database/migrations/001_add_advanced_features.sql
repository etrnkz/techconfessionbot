-- Migration 001: Add Advanced Features
-- Run this after the initial schema

-- 1. Add media support to confessions
ALTER TABLE confessions ADD COLUMN IF NOT EXISTS media_type VARCHAR(20);
ALTER TABLE confessions ADD COLUMN IF NOT EXISTS media_url TEXT;
ALTER TABLE confessions ADD COLUMN IF NOT EXISTS media_file_id TEXT; -- Telegram file_id for free storage

-- 2. Add confession locking (prevent duplicate approval)
ALTER TABLE confessions ADD COLUMN IF NOT EXISTS locked_by INTEGER REFERENCES users(id);
ALTER TABLE confessions ADD COLUMN IF NOT EXISTS locked_at TIMESTAMP;

-- 3. Add notification preferences
CREATE TABLE IF NOT EXISTS notification_settings (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    comment_notifications BOOLEAN DEFAULT TRUE,
    reply_notifications BOOLEAN DEFAULT TRUE,
    mention_notifications BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Add reactions system
CREATE TABLE IF NOT EXISTS reactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    confession_id INTEGER REFERENCES confessions(id) ON DELETE CASCADE,
    comment_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
    reaction_type VARCHAR(20) NOT NULL, -- 'love', 'laugh', 'wow', 'sad', 'angry', 'like'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, confession_id, reaction_type),
    UNIQUE(user_id, comment_id, reaction_type),
    CHECK (
        (confession_id IS NOT NULL AND comment_id IS NULL) OR
        (confession_id IS NULL AND comment_id IS NOT NULL)
    )
);

-- 5. Add user statistics cache
CREATE TABLE IF NOT EXISTS user_stats (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    total_confessions INTEGER DEFAULT 0,
    approved_confessions INTEGER DEFAULT 0,
    total_comments INTEGER DEFAULT 0,
    total_reactions_received INTEGER DEFAULT 0,
    last_confession_at TIMESTAMP,
    last_comment_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. Add broadcast messages
CREATE TABLE IF NOT EXISTS broadcasts (
    id SERIAL PRIMARY KEY,
    admin_id INTEGER REFERENCES users(id),
    message TEXT NOT NULL,
    total_users INTEGER DEFAULT 0,
    sent_count INTEGER DEFAULT 0,
    failed_count INTEGER DEFAULT 0,
    status VARCHAR(20) DEFAULT 'pending', -- pending, sending, completed, failed
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);

-- 7. Indexes for performance
CREATE INDEX IF NOT EXISTS idx_confessions_media ON confessions(media_type) WHERE media_type IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_confessions_locked ON confessions(locked_by, locked_at) WHERE locked_by IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_reactions_confession ON reactions(confession_id, reaction_type);
CREATE INDEX IF NOT EXISTS idx_reactions_comment ON reactions(comment_id, reaction_type);
CREATE INDEX IF NOT EXISTS idx_reactions_user ON reactions(user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_unread_partial ON notifications(user_id, is_read) WHERE is_read = FALSE;
CREATE INDEX IF NOT EXISTS idx_user_stats_active ON user_stats(last_confession_at DESC, last_comment_at DESC);

-- 8. Function to update user stats
CREATE OR REPLACE FUNCTION update_user_stats()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_TABLE_NAME = 'confessions' THEN
        INSERT INTO user_stats (user_id, total_confessions, approved_confessions, last_confession_at)
        VALUES (NEW.user_id, 1, CASE WHEN NEW.status = 'approved' THEN 1 ELSE 0 END, NEW.created_at)
        ON CONFLICT (user_id) DO UPDATE SET
            total_confessions = user_stats.total_confessions + 1,
            approved_confessions = user_stats.approved_confessions + CASE WHEN NEW.status = 'approved' THEN 1 ELSE 0 END,
            last_confession_at = NEW.created_at,
            updated_at = CURRENT_TIMESTAMP;
    ELSIF TG_TABLE_NAME = 'comments' THEN
        INSERT INTO user_stats (user_id, total_comments, last_comment_at)
        VALUES (NEW.user_id, 1, NEW.created_at)
        ON CONFLICT (user_id) DO UPDATE SET
            total_comments = user_stats.total_comments + 1,
            last_comment_at = NEW.created_at,
            updated_at = CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 9. Triggers for auto-updating stats
DROP TRIGGER IF EXISTS trigger_update_confession_stats ON confessions;
CREATE TRIGGER trigger_update_confession_stats
    AFTER INSERT ON confessions
    FOR EACH ROW
    EXECUTE FUNCTION update_user_stats();

CREATE OR REPLACE FUNCTION update_approved_confession_stats()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.status IS DISTINCT FROM 'approved' AND NEW.status = 'approved' THEN
        INSERT INTO user_stats (user_id, approved_confessions, updated_at)
        VALUES (NEW.user_id, 1, CURRENT_TIMESTAMP)
        ON CONFLICT (user_id) DO UPDATE SET
            approved_confessions = user_stats.approved_confessions + 1,
            updated_at = CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trigger_update_approved_confession_stats ON confessions;
CREATE TRIGGER trigger_update_approved_confession_stats
    AFTER UPDATE OF status ON confessions
    FOR EACH ROW
    EXECUTE FUNCTION update_approved_confession_stats();

DROP TRIGGER IF EXISTS trigger_update_comment_stats ON comments;
CREATE TRIGGER trigger_update_comment_stats
    AFTER INSERT ON comments
    FOR EACH ROW
    EXECUTE FUNCTION update_user_stats();

-- 10. Function to clean up old locks (older than 5 minutes)
CREATE OR REPLACE FUNCTION cleanup_old_locks()
RETURNS void AS $$
BEGIN
    UPDATE confessions
    SET locked_by = NULL, locked_at = NULL
    WHERE locked_at < NOW() - INTERVAL '5 minutes'
    AND locked_by IS NOT NULL;
END;
$$ LANGUAGE plpgsql;

-- 11. Function to get reaction counts
CREATE OR REPLACE FUNCTION get_reaction_counts(target_type VARCHAR, target_id INTEGER)
RETURNS TABLE(reaction_type VARCHAR, count BIGINT) AS $$
BEGIN
    IF target_type = 'confession' THEN
        RETURN QUERY
        SELECT r.reaction_type, COUNT(*)::BIGINT
        FROM reactions r
        WHERE r.confession_id = target_id
        GROUP BY r.reaction_type;
    ELSIF target_type = 'comment' THEN
        RETURN QUERY
        SELECT r.reaction_type, COUNT(*)::BIGINT
        FROM reactions r
        WHERE r.comment_id = target_id
        GROUP BY r.reaction_type;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- 12. Add indexes for mention detection (UUID format in text)
CREATE INDEX IF NOT EXISTS idx_comments_text_gin ON comments USING gin(to_tsvector('english', text));

COMMENT ON TABLE notification_settings IS 'User notification preferences';
COMMENT ON TABLE reactions IS 'Emoji reactions on confessions and comments';
COMMENT ON TABLE user_stats IS 'Cached user statistics for performance';
COMMENT ON TABLE broadcasts IS 'Admin broadcast messages';
