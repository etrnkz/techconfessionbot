import { useState } from 'react'
import './ReactionPicker.css'

const REACTIONS = [
  { type: 'deploy', emoji: '🚀' },
  { type: 'code', emoji: '💻' },
  { type: 'bug', emoji: '🐛' },
  { type: 'fire', emoji: '🔥' },
  { type: 'facepalm', emoji: '🤦‍♂️' },
  { type: 'performance', emoji: '⚡' }
]

function ReactionPicker({ reactions = {}, onReact, compact = false }) {
  const [showPicker, setShowPicker] = useState(false)

  const handleReact = (reactionType) => {
    onReact(reactionType)
    setShowPicker(false)
  }

  if (compact) {
    return (
      <div className="reactions-compact">
        {REACTIONS.map(({ type, emoji }) => {
          const count = reactions[type] || 0
          if (count === 0) return null
          return (
            <button
              key={type}
              className="reaction-badge"
              onClick={() => handleReact(type)}
            >
              {emoji} {count}
            </button>
          )
        })}
        <button 
          className="add-reaction-btn"
          onClick={() => setShowPicker(!showPicker)}
        >
          +
        </button>
        {showPicker && (
          <div className="reaction-picker-popup">
            {REACTIONS.map(({ type, emoji }) => (
              <button
                key={type}
                className="reaction-option"
                onClick={() => handleReact(type)}
              >
                {emoji}
              </button>
            ))}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="reactions-full">
      {REACTIONS.map(({ type, emoji }) => {
        const count = reactions[type] || 0
        return (
          <button
            key={type}
            className={`reaction-btn ${count > 0 ? 'active' : ''}`}
            onClick={() => handleReact(type)}
          >
            <span className="emoji">{emoji}</span>
            {count > 0 && <span className="count">{count}</span>}
          </button>
        )
      })}
    </div>
  )
}

export default ReactionPicker
