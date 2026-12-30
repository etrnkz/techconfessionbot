import { useState } from 'react'
import './CommentThread.css'

function CommentThread({ comment, onReply, depth = 0 }) {
  const [collapsed, setCollapsed] = useState(false)

  const formatDate = (dateString) => {
    const date = new Date(dateString)
    return date.toLocaleString()
  }

  const shortId = comment.anonymous_id.split('-')[0]

  return (
    <div className={`comment ${depth > 0 ? 'reply' : ''}`} style={{ marginLeft: `${Math.min(depth, 5) * 16}px` }}>
      <div className="comment-header">
        <span className="comment-author">@{shortId}</span>
        <span className="comment-date">{formatDate(comment.created_at)}</span>
        {comment.replies && comment.replies.length > 0 && (
          <button 
            className="collapse-btn"
            onClick={() => setCollapsed(!collapsed)}
          >
            {collapsed ? '▶' : '▼'} {comment.replies.length}
          </button>
        )}
      </div>

      <div className="comment-body">
        {comment.is_deleted ? (
          <span className="deleted-text">[deleted]</span>
        ) : (
          <p>{comment.text}</p>
        )}
      </div>

      {!comment.is_deleted && (
        <div className="comment-actions">
          <button onClick={() => onReply(comment.id)}>Reply</button>
        </div>
      )}

      {!collapsed && comment.replies && comment.replies.length > 0 && (
        <div className="replies">
          {comment.replies.map(reply => (
            <CommentThread
              key={reply.id}
              comment={reply}
              onReply={onReply}
              depth={depth + 1}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export default CommentThread
