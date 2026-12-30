import { useState, useRef, useEffect } from 'react'
import './CommentForm.css'

function CommentForm({ onSubmit, replyTo, onCancelReply }) {
  const [text, setText] = useState('')
  const textareaRef = useRef(null)

  useEffect(() => {
    // Auto-resize textarea
    if (textareaRef.current) {
      textareaRef.current.style.height = '38px'
      textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px'
    }
  }, [text])

  const handleSubmit = (e) => {
    e.preventDefault()
    if (text.trim()) {
      onSubmit(text)
      setText('')
    }
  }

  const handleKeyDown = (e) => {
    // Submit on Enter (without Shift)
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      if (text.trim()) {
        onSubmit(text)
        setText('')
      }
    }
  }

  return (
    <div className="comment-form">
      {replyTo && (
        <div className="reply-indicator">
          Replying to comment
          <button type="button" onClick={onCancelReply}>✕</button>
        </div>
      )}
      <form onSubmit={handleSubmit}>
        <textarea
          ref={textareaRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Share your thoughts on this tech confession..."
          rows={1}
        />
        <button type="submit" disabled={!text.trim()}>
          💬 Post
        </button>
      </form>
    </div>
  )
}

export default CommentForm
